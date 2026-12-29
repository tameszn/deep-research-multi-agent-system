# Deep Research

A multi-agent web research application built with Python and Gradio. It takes a research question, plans and runs several web searches concurrently, streams a cited Markdown report, and optionally emails, downloads, or saves the result.

## Features

- **Concurrent search pipeline**
  - The raw query is searched immediately while a planner model generates additional search angles, so planning does not delay the first result.
  - Falls back to a template search plan if the planner model fails or exceeds `PLAN_TIMEOUT`.
  - Searches run with bounded concurrency (`SEARCH_CONCURRENCY`) and stop early once a quorum of searches returns, with a grace period and an overall deadline.
- **Search providers and source handling**
  - Uses `ddgs` with configurable engines (`SEARCH_BACKEND`), then a fallback engine set (`yahoo,wikipedia`).
  - Optionally uses Tavily first when `TAVILY_API_KEY` is set.
  - Filters blocked domains, prioritizes trusted domains, deduplicates URLs, caps results per domain, and truncates snippets.
- **Streaming cited report**
  - Streams Markdown from the main writer model, with a smaller backup writer model on failure or stall.
  - Citation numbers are cleaned against the source count; the source list is generated in code from actual search results, not by the model.
  - Adds a read time, an automated figure check comparing numbers in cited sentences against the cited snippets, and a sources section.
  - If every writer fails, renders an evidence board built from the search snippets; if no sources exist, shows an error state with fallback query suggestions.
- **Quick answer and brief card**
  - Generates a short preliminary answer in parallel with research, then shows a revised TL;DR card with word-level diff highlighting and a collapsed view after completion.
- **Query refinement**
  - As you type a query of at least 12 characters, requests refinements and four alternative query suggestions from the refiner model.
  - Refinements are rejected if they introduce numbers or dates not present in the input. On timeout or failure, template suggestions are returned.
- **Report actions**
  - User-initiated email delivery over SMTP (STARTTLS, port 587), with address validation and a limit of 10 sends per hour per process.
  - Download the report as a Markdown file or copy it to the clipboard.
  - Link citations in the exported Markdown.
- **Interface**
  - Gradio 6 single-page UI with dark and light themes persisted in browser storage.
  - Example prompt sets per theme, streaming status pills with an activity log, and optional OpenAI trace links when `OPENAI_API_KEY` is set.
  - A Google Calendar link that opens a pre-filled recurring 30-minute daily reminder.
- **Accounts and insights (optional, Supabase)**
  - Email/password sign-up and login, plus GitHub OAuth, handled in the browser against Supabase Auth.
  - Signed-in users can save reports (`runs`) and record per-search metrics (`searches`).
  - Account page at `#account`: recent searches with re-run, specificity/signal sparkline, first-three vs latest-three comparison, high-yield terms and domains, and saved articles with PDF download via jsPDF (loaded from a CDN).
  - Search metrics displayed in the UI: added query terms, specificity score, hit rate (cited sources / total sources), search count, and cited domains.

## Tech Stack

- **Language:** Python 3.10+ (verified on 3.12.6)
- **UI:** Gradio 6 (`gradio>=6,<7`), custom CSS/JavaScript injected from Python modules
- **Agents:** `openai-agents` (`Agent`, `Runner`, `Runner.run_streamed`, tracing, function tools)
- **LLM access:** `openai` `AsyncOpenAI` client against a Groq-compatible OpenAI endpoint (default models: `openai/gpt-oss-20b`, `openai/gpt-oss-120b`)
- **Search:** `ddgs`, plus optional Tavily REST API via `requests`
- **Validation:** Pydantic models for plans, refinements, and report data
- **Delivery and storage:** `smtplib` email, Supabase Auth/REST over HTTPS, `markdown` for HTML email bodies
- **Tests:** Python standard library `unittest`

## Getting Started

### Prerequisites

- Python 3.10 or newer
- A Groq API key (or any OpenAI-compatible endpoint configured via `GROQ_BASE_URL`)
- Network access for web search and model calls
- Optional: SMTP credentials for email delivery
- Optional: a Supabase project (publishable/anon key) for accounts and saved history

### Installation

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/macOS
source venv/bin/activate

pip install -r requirements.txt
```

### Environment

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your-groq-api-key

# Optional email delivery
EMAIL_ADDRESS=you@example.com
EMAIL_SMTP_SERVER=smtp.gmail.com
EMAIL_APP_PASSWORD=your-app-password

# Optional Supabase accounts and history
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-publishable-or-anon-key
```

Modules load `.env` with `load_dotenv(override=True)`, so values in `.env` override variables already present in the shell.

### Run

```bash
python app.py
```

Open <http://127.0.0.1:7860>.

A minimal unstyled Gradio interface using the same pipeline is available with:

```bash
python simple.py
```

`simple.py` also binds to port 7860 by default, so do not run both at the same time.

### Tests

```bash
python -m unittest discover -s tests -v
```

The suite contains 5 tests covering the refiner fallback/validation logic and citation linking.

The application requires `GROQ_API_KEY` at import time; without it, startup raises `RuntimeError`. External model and search providers must be reachable for a complete run.

## Configuration

All variables are read at import time.

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | required | API key for the OpenAI-compatible model endpoint |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Base URL for the model endpoint |
| `FAST_MODEL` | `openai/gpt-oss-20b` | Planner, email agent, quick answer, and fallback writer model |
| `WRITER_MODEL` | `openai/gpt-oss-120b` | Main writer model |
| `REFINER_MODEL` | `openai/gpt-oss-20b` | Query refinement model |
| `OPENAI_API_KEY` | unset | Enables OpenAI tracing and trace links in the UI |
| `TAVILY_API_KEY` | unset | When set, Tavily is tried before `ddgs` |
| `HOW_MANY_SEARCHES` | `4` | Total searches per run (minimum 2); one slot is the raw query |
| `SEARCH_CONCURRENCY` | `4` | Maximum concurrent searches |
| `SEARCH_BACKEND` | `duckduckgo,brave,startpage,mojeek` | Primary `ddgs` backends |
| `ENGINE_TIMEOUT` | `4` | Seconds per search-engine request |
| `SEARCH_TIMEOUT` | `8` | Hard timeout per search attempt |
| `PLAN_TIMEOUT` | `10` | Seconds before falling back to the template plan |
| `RESEARCH_TIMEOUT` | `28` | Deadline for planning and searching |
| `SEARCH_QUORUM` | `0.6` | Share of searches required to start the straggler grace period |
| `STRAGGLER_GRACE` | `3` | Extra seconds after quorum before cancelling slow searches |
| `FIRST_TOKEN_TIMEOUT` | `40` | Seconds to wait for the writer's first token |
| `FORCE_EVIDENCE` | unset | When truthy, skips the writer and shows the evidence board |
| `USE_EMAIL` | `true` | Enables SMTP sending from the UI when `true`; disables the email button when `false` |
| `EMAIL_ADDRESS` | unset | SMTP sender and recipient; also used as the login address |
| `EMAIL_SMTP_SERVER` | unset | SMTP server hostname |
| `EMAIL_APP_PASSWORD` | unset | SMTP password or app password |
| `PUSHOVER_USER`, `PUSHOVER_TOKEN` | unset | Used by `messenger.push`; only reachable through the email agent path when `USE_EMAIL=false` |
| `SUPABASE_URL` | unset | Supabase project URL; required for login and saved history |
| `SUPABASE_KEY` | unset | Supabase publishable/anon key; `sb_secret` keys are rejected by the auth script |
| `APP_URL` | `http://127.0.0.1:7860` | Redirect URL used by the `accounts.oauth_url` helper |

Fixed timeouts in code: quick answer 8s, writer stall 20s, total write 120s, email agent 30s, refiner 2.5s.

Email is sent from and to `EMAIL_ADDRESS`; the address entered in the UI is validated but `messenger.send_email` always sets sender and recipient to `EMAIL_ADDRESS`.

## Supabase Setup

Auth and account features require both SQL files to be applied in the Supabase SQL Editor, in order:

1. `schema.sql` creates `public.runs` (saved reports) with row-level security scoped to `auth.uid()`.
2. `schema_insights.sql` creates `public.searches` (per-search metrics) with row-level security scoped to `auth.uid()`.

GitHub login also requires the GitHub provider to be enabled in Supabase Auth. If `SUPABASE_URL` or `SUPABASE_KEY` is missing, the auth script is not injected and the login button has no handler.

## Project Structure

```text
.
├── app.py                 # Main Gradio UI, report actions, auth wiring, orchestration
├── simple.py              # Minimal Gradio interface using ResearchManager
├── research_manager.py    # Pipeline orchestration, streaming, timeouts, fallbacks
├── planner_agent.py       # Search plan schema, planner agent, template fallback
├── search_agent.py        # Provider chain, filtering, dedup, source packing
├── writer_agent.py        # Writer/quick agents, citation cleanup, figure check, report builder
├── refiner_agent.py       # Query refinement agent, validation, template fallback
├── structured.py          # Retry and prompted-JSON fallback for structured output
├── model_config.py        # Client setup, model selection, tracing flag, settings
├── email_agent.py         # LLM email tool and HTML template
├── messenger.py           # SMTP sending and Pushover helper
├── features.py            # Brief card, citation links, email sending, extra CSS/JS
├── evidence_board.py      # Snippet-based evidence board fallback
├── metrics.py             # Deterministic query/search metrics and status strip
├── accounts.py            # Server-side Supabase REST helpers
├── auth_modal.py          # In-browser Supabase auth dialog (login/signup/OAuth)
├── account_page.py        # In-browser account dashboard (insights, re-run, PDF)
├── styles.py              # Theme tokens, CSS, header, examples, calendar reminder JS
├── schema.sql             # `runs` table and row-level security policies
├── schema_insights.sql    # `searches` table and row-level security policies
├── requirements.txt
├── tests/
│   ├── __init__.py
│   └── test_refiner.py    # Refiner validation/fallback and citation-linking tests
└── README.md
```

## Representative Usage

There is no HTTP API; the Gradio app is the user interface. The pipeline can also be driven directly from Python:

```python
import asyncio
from research_manager import ResearchManager

async def main():
    async for update in ResearchManager().run("What changed in solid-state battery manufacturing?"):
        print(f"[{update.kind}] {update.status}")
        if update.data:
            print(update.data.markdown_report)

asyncio.run(main())
```

## Current Limitations

- The **QA Room** control in the header is a disabled "Coming Soon" placeholder; it is not implemented.
- The application is a Gradio server, not a REST/JSON API service.
- Reports are written from search snippets only; full pages are not fetched. The figure check compares numbers against snippets and does not verify claim correctness.
- Search results and report quality depend on external providers and model availability; rate limits or provider blocks can reduce sources or trigger fallbacks.
- UI email delivery sends to `EMAIL_ADDRESS`, not to the address typed in the form, and requires `USE_EMAIL=true`.
- `ResearchManager.send_email` and `email_agent` are defined but not called by `app.py`; the UI's email button calls `features.send_report` directly. The Pushover path is likewise not reachable from the main UI.
- Account features require Supabase configuration and both schemas; PDF export downloads jsPDF from cdnjs at click time.
- Automated tests cover only query refinement helpers and citation linking; there are no end-to-end tests for search, model calls, SMTP, or Supabase flows.
- The repository tracks `venv/` and `__pycache__/` despite `.gitignore` entries, and contains an unrelated tracked file named `-files .env`; `.env` itself is ignored and should not be committed.
