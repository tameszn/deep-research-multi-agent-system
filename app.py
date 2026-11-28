import asyncio
import html
import logging

import gradio as gr
from dotenv import load_dotenv

from email_agent import USE_EMAIL
from messenger import EMAIL_ADDRESS
from research_manager import ResearchManager, Update
from styles import CSS, EXAMPLES, HEAD, HEADER_HTML, REMINDER_HTML
from writer_agent import ReportData

load_dotenv(override=True)
logger = logging.getLogger(__name__)

CONSENT_CSS = """
#dr-consent, #dr-email-status { width: 100%; max-width: 820px; margin: 1rem auto 0 !important; }
#dr-consent {
    padding: 1rem !important;
    background: var(--dr-surface) !important;
    border: 1px solid var(--dr-border) !important;
    border-radius: 12px !important;
}
#dr-email-yes { background: var(--dr-accent) !important; color: var(--dr-on-accent) !important; }
"""


def status_pill(update: Update) -> str:
    """Render a ResearchManager status line as a pill with a state dot."""
    # Escape: error text can contain model output.
    text = html.escape(" ".join(update.status.split()))
    if update.trace_url:
        url = html.escape(update.trace_url)
        text += f' · <a href="{url}" target="_blank" rel="noopener">View trace</a>'

    return (
        f'<div class="dr-status dr-status-{update.kind}" role="status">'
        f'<span class="dr-dot"></span><span>{text}</span></div>'
    )


def destination() -> str:
    """Where a confirmed send goes, masked because the page may be public."""
    if not USE_EMAIL:
        return "the configured Pushover device"
    name, _, domain = (EMAIL_ADDRESS or "").partition("@")
    return f"{name[:2]}•••@{domain}" if domain else "the configured email address"


async def run(query: str):
    """Outputs: article, finished report (for emailing), consent panel, email status."""
    if not query.strip():
        gr.Warning("Type a research question first.")
        yield gr.skip(), gr.skip(), gr.skip(), gr.skip()
        return
    async for update in ResearchManager().run(query):
        yield (
            f"{status_pill(update)}\n\n{update.report}",
            update.data,
            gr.update(visible=update.data is not None),
            "",
        )


async def send(report: ReportData | None):
    """Outputs: consent panel, finished report, email status. Runs only on an explicit yes."""
    if report is None:  # already sent or declined
        yield gr.skip(), gr.skip(), gr.skip()
        return
    yield gr.update(visible=False), None, "Sending email..."
    try:
        await ResearchManager().send_email(report)
    except asyncio.TimeoutError:
        yield gr.skip(), gr.skip(), "Email timed out (it may still arrive)."
    except Exception as e:
        logger.exception("Email failed")
        yield gr.update(visible=True), report, f"Email failed ({type(e).__name__}). You can try again."
    else:
        yield gr.skip(), gr.skip(), "Email sent."


def decline():
    return gr.update(visible=False), None, "Not sent. The article stays on this page."




with gr.Blocks(title="Deep Research") as ui:
    gr.HTML(HEADER_HTML, padding=False)

    with gr.Row(elem_id="dr-search", elem_classes="dr-query-row", equal_height=True):
        query_textbox = gr.Textbox(
            placeholder="Type a research question...",
            show_label=False,
            container=False,
            autofocus=True,
            max_lines=1,
            elem_id="dr-query",
            scale=5,
        )
        run_button = gr.Button("Run", variant="primary", elem_id="dr-run", scale=0)

    gr.HTML('<div class="dr-examples-label">Try one</div>', padding=False)
    # Plain buttons rather than gr.Examples, which cuts off long prompts.
    # Both sets are rendered; CSS shows the one matching the active theme.
    with gr.Column(elem_id="dr-examples"):
        for theme_name, prompts in EXAMPLES.items():
            with gr.Row(elem_id=f"dr-examples-{theme_name}"):
                for prompt in prompts:
                    gr.Button(prompt, elem_classes="dr-example", scale=0).click(
                        lambda value=prompt: value,
                        outputs=query_textbox,
                        show_progress="hidden",
                    )

    # The status pill shows progress, so Gradio's loading overlay is hidden.
    report = gr.Markdown(elem_id="dr-report")

    finished_report = gr.State(None)
    with gr.Column(visible=False, elem_id="dr-consent") as consent:
        gr.Markdown(f"Want your article to be mailed ? .. Just one click away.")
        with gr.Row():
            yes_button = gr.Button("Yes, email it", elem_id="dr-email-yes")
            no_button = gr.Button("No, thanks")
    email_status = gr.Markdown(elem_id="dr-email-status")

    gr.HTML(REMINDER_HTML, elem_id="dr-reminder", padding=False)

    # The default limit is 1 per event, which leaves a second visitor waiting with no feedback.
    gr.on(
        [run_button.click, query_textbox.submit],
        run,
        inputs=query_textbox,
        outputs=[report, finished_report, consent, email_status],
        show_progress="hidden",
        concurrency_limit=2,
    )
    email_outputs = [consent, finished_report, email_status]
    yes_button.click(send, finished_report, email_outputs, show_progress="hidden")
    no_button.click(decline, outputs=email_outputs, show_progress="hidden")


if __name__ == "__main__":
    # Gradio 6 takes css/head in launch() rather than in gr.Blocks().
    ui.launch(server_name="0.0.0.0", css=CSS + CONSENT_CSS, head=HEAD, theme=gr.themes.Base())
    # test locally at this link- http://127.0.0.1:7860/