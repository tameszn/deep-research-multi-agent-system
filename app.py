import asyncio
import html
import logging
import os
import re
import tempfile
from contextvars import ContextVar

import gradio as gr
from dotenv import load_dotenv

import account_page
import accounts
import auth_modal
import evidence_board
import features
import metrics
import research_manager
from refiner_agent import fallback, refine
from research_manager import ResearchManager, Update
from search_agent import pack_sources
from styles import CSS, EXAMPLES, HEAD, HEADER_HTML, REMINDER_HTML

load_dotenv(override=True)
logger = logging.getLogger(__name__)
INTRO = re.compile(r"^>off you go !\.\.\n>\n> .*\n\n")


SEARCHES: ContextVar[list] = ContextVar("searches")
_web_search = research_manager.web_search


async def _counted_search(term: str):
    if (box := SEARCHES.get(None)) is not None:
        box[0] += 1
    return await _web_search(term)


research_manager.web_search = _counted_search


class Manager(ResearchManager):
    """Keeps the quick answer so it can be shown as its own card."""
    quick = ""
    batches: list = []
    count = (0,)

    async def research(self, query, batches, quick):
        self.batches = batches
        self.count = [0]
        SEARCHES.set(self.count)  # inherited by the search tasks
        async for update in super().research(query, batches, quick):
            yield update

    async def write_report(self, query, batches):
        if os.getenv("FORCE_EVIDENCE"):  # preview the board without calling a writer
            return
        async for item in super().write_report(query, batches):
            yield item

    async def quick_answer(self, query: str) -> str:
        self.quick = await super().quick_answer(query)
        return self.quick


def status_pill(update: Update) -> str:
    text = html.escape(" ".join(update.status.split()))
    if update.trace_url:
        text += f' · <a href="{html.escape(update.trace_url)}" target="_blank" rel="noopener">View trace</a>'
    return (f'<div class="dr-status dr-status-{update.kind}" role="status">'
            f'<span class="dr-dot"></span><span>{text}</span></div>')


def quote(words: list[str]) -> str:
    if not words:
        return ""
    return ('<div class="dr-quick"><strong>Pulling the threads together</strong>'
            f'<p>{html.escape(" ".join(words))}</p></div>\n\n')


async def run(query: str, history: list[str], token: str = "", raw: str = ""):
    """Outputs: article, report, cards, signup, email status, export text, download, history."""
    if not query.strip():
        gr.Warning("Type a research question first.")
        yield (gr.skip(),) * 8
        return
    history = [*history, query][-3:]
    manager, queue = Manager(), asyncio.Queue()

    async def produce():
        async for update in manager.run(query):
            queue.put_nowait(update)

    def frame(body, data=None, export="", path=None):
        shown = gr.update(visible=data is not None)
        return body, data, shown, shown, "", export, path, history

    task = asyncio.create_task(produce())
    u, words_shown, chars_shown, last = None, 0, 0, ""
    try:
        # Reveal text at a steady pace instead of in the bursts it arrives in.
        while not (task.done() and queue.empty()):
            while not queue.empty():
                u = queue.get_nowait()
            if u and u.kind != "busy":
                break
            if u:
                words = manager.quick.split()
                words_shown = min(len(words), words_shown + 2)
                text = INTRO.sub("", u.report)
                if u.status.startswith(("Writing", "Switching")):
                    chars_shown = min(len(text), chars_shown + max(8, (len(text) - chars_shown) // 10))
                    text = text[:chars_shown]
                body = f"{status_pill(u)}\n\n{quote(words[:words_shown])}{text}"
                if body != last:
                    last = body
                    yield frame(body)
            await asyncio.sleep(0.06)
        while not queue.empty():
            u = queue.get_nowait()
        if task.done():
            task.result()
    finally:
        task.cancel()

    pill, article = status_pill(u), INTRO.sub("", u.report)
    if u.data is None and manager.batches:
        sources, _ = pack_sources(manager.batches, 8000)
        u.status = "Showing the evidence board"
        u.kind = "error"
        yield frame(f"{status_pill(u)}\n\n{quote(manager.quick.split())}"
                    f"{evidence_board.board(query, sources)}")
        return
    if u.data is None:
        u.status, u.kind = "We couldn't complete this research", "error"
        yield frame(f"{pill}\n\n{quote(manager.quick.split())}{article}")
        return
    fetched = {s.url for batch in manager.batches for s in batch}
    searches = manager.count[0]
    m = metrics.compute(raw or query, query, u.data.markdown_report, fetched, searches)
    pill = f"{pill}\n\n{metrics.strip(m, query)}"
    if token:
        try:
            await asyncio.to_thread(accounts._call, "POST", "/rest/v1/searches", token,
                                    json={"query": query[:500], "metrics": m})
        except Exception:
            logger.warning("Couldn't record this search", exc_info=True)
    export = features.link_citations(u.data.markdown_report)
    with tempfile.NamedTemporaryFile("w", suffix=".md", prefix="inquery-", delete=False,
                                     encoding="utf-8") as f:
        f.write(export)
    yield frame(f"{pill}\n\n{quote(manager.quick.split())}{article}", u.data, export, f.name)
    if manager.quick:
        revised = await features.sharpen(manager.quick, u.data.short_summary)
        for collapsed in (False, True):
            card = features.brief_card(manager.quick, revised, u.data.markdown_report, collapsed)
            yield (f"{pill}\n\n{card}\n\n{article}", *(gr.skip(),) * 7)
            if not collapsed:
                await asyncio.sleep(6)


async def suggest(query: str, history: list[str]):
    """Outputs: panel, note, editable suggestion, alternatives."""
    hidden = (gr.update(visible=False), "", "", gr.update(choices=[], value=None))
    if len(query.strip()) < 12:
        return hidden
    await asyncio.sleep(0.5)  # throttle; with always_last only the newest text runs next
    r = await refine(query.strip(), history)
    if r.refined_query == query.strip() and not r.suggestions:
        return hidden
    lines = []
    if r.clarifying_question:
        lines.append(html.escape(r.clarifying_question))
    if r.refinements:
        lines.append(f"You might wanna include: {html.escape(', '.join(r.refinements))}")
    note = "\n\n".join(lines)
    return (gr.update(visible=True), note, r.refined_query,
            gr.update(choices=r.suggestions, value=None))


def recover(query: str, article: str):
    """After a failed run: small popup, then offer other ways to ask. No model call."""
    if 'class="dr-status dr-status-error"' not in (article or ""):
        return (gr.skip(),) * 4
    board = 'class="dr-ev"' in article
    gr.Warning("Looks like we ran into a problem. " +
               ("Showing the evidence board." if board else "Try one of these instead."), duration=6)
    return (gr.update(visible=True), "You might wanna try:", query,
            gr.update(choices=fallback(query).suggestions, value=None))


def send(address, report):
    if report is None:
        return "Nothing to send yet."
    return features.send_report(address, report.markdown_report)


with gr.Blocks(title="Deep Research") as ui:
    gr.HTML(HEADER_HTML.replace(
        '<button type="button" id="dr-theme-toggle"',
        '<button type="button" class="dr-login">Log in</button><button type="button" id="dr-theme-toggle"'),
        padding=False)
    with gr.Row(elem_id="dr-search", elem_classes="dr-query-row", equal_height=True):
        query_box = gr.Textbox(placeholder="Type a research question...", show_label=False,
                               container=False, autofocus=True, max_lines=1,
                               elem_id="dr-query", scale=5)
        run_button = gr.Button("Run", variant="primary", elem_id="dr-run", scale=0)

    with gr.Column(visible=False, elem_id="dr-refine") as panel:
        note = gr.Markdown()
        suggestion = gr.Textbox(show_label=False, container=False, interactive=True)
        choices = gr.Radio([], show_label=False, container=False)
        use = gr.Button("Use this query", size="sm", elem_id="dr-use", scale=0)

    gr.HTML('<div class="dr-examples-label">Try one</div>', padding=False)
    with gr.Column(elem_id="dr-examples"):
        for theme_name, prompts in EXAMPLES.items():
            with gr.Row(elem_id=f"dr-examples-{theme_name}"):
                for prompt in prompts:
                    gr.Button(prompt, elem_classes="dr-example", scale=0).click(
                        lambda value=prompt: value, outputs=query_box, show_progress="hidden")

    star = gr.Button("☆", visible=False, elem_id="dr-star", scale=0)
    report = gr.Markdown(elem_id="dr-report")
    finished = gr.State(None)
    history = gr.State([])
    export_box = gr.Textbox(visible=False)
    with gr.Column(visible=False) as cards:
        with gr.Column(elem_id="dr-email"):
            gr.Markdown("Want your article to be mailed ? .. Just one click away.")
            address = gr.Textbox(placeholder="you@example.com", show_label=False, type="email")
            with gr.Row():
                email = gr.Button("Yes, email it", elem_id="dr-email-yes")
                no = gr.Button("No, thanks")
            email_status = gr.Markdown()
        with gr.Column(elem_id="dr-save"):
            gr.Markdown("Keep a copy of this run.")
            with gr.Row():
                download = gr.DownloadButton("Save run")
                copy = gr.Button("Copy as Markdown")
    with gr.Column(visible=False, elem_id="dr-signup") as signup:
        gr.Markdown("Sign up to keep your history.")
        with gr.Row():
            join = gr.Button("Sign up", size="sm", elem_id="dr-join")
            close = gr.Button("Close", size="sm")
    gr.HTML(REMINDER_HTML, elem_id="dr-reminder", padding=False)

    query_box.input(suggest, [query_box, history], [panel, note, suggestion, choices],
                    trigger_mode="always_last", show_progress="hidden", concurrency_limit=2)
    choices.input(lambda c: c, choices, suggestion)
    raw_query = gr.State("")
    search_token = gr.Textbox(visible=False)
    query_box.input(lambda: "", outputs=raw_query)
    use.click(lambda q: q, query_box, raw_query).then(lambda s: (s, gr.update(visible=False)), suggestion, [query_box, panel])
    gr.on([run_button.click, query_box.submit], lambda: gr.update(visible=False), outputs=panel)
    gr.on([run_button.click, query_box.submit], run, [query_box, history, search_token, raw_query],
          [report, finished, cards, signup, email_status, export_box, download, history],
          show_progress="hidden", concurrency_limit=2,
          js="(q, h, t, r) => [q, h, window.drToken || '', r]"
          ).then(recover, [query_box, report], [panel, note, suggestion, choices], show_progress="hidden")
    email.click(send, [address, finished], email_status)
    address.submit(send, [address, finished], email_status)
    no.click(lambda: "Not sent. The article stays on this page.", outputs=email_status)
    token = gr.Textbox(visible=False)

    def star_run(t, q, r):
        message = accounts.save(t, q, r)
        done = message.startswith("Saved")
        if message and not done:
            gr.Warning(message)
        return gr.update(value="★" if done else "☆", interactive=not done)

    finished.change(lambda r: gr.update(visible=r is not None, value="☆", interactive=True), finished, star)
    star.click(star_run, [token, query_box, finished], star,
               js="(t, q, r) => { if (!window.drToken) window.drOpen('signup'); return [window.drToken || '', q, r]; }")
    close.click(lambda: gr.update(visible=False), outputs=signup)
    copy.click(None, export_box, None, js="(t) => { navigator.clipboard.writeText(t); }")

if __name__ == "__main__":
    ui.launch(server_name="0.0.0.0", css=CSS + features.CSS + auth_modal.CSS + account_page.CSS,
              head=HEAD + features.HEAD + auth_modal.HEAD + account_page.HEAD,
              theme=gr.themes.Base())