# InQuery 🌐🧑‍💻

### An end to end multi-agent research and briefing system that does the web search for you, streams a cited report, and emails it at once.

[**check it out**](https://deep-research-multi-agent-system.onrender.com)

---

## 🎯 The Problem It Solves

Researching a topic means running many searches, opening many tabs, and stitching notes together. InQuery turns one question into a structured, source-linked report.

* **Researchers & Analysts:** Get a structured overview of a topic or industry trend before digging deeper.
* **Executives & Founders:** Receive a concise intelligence brief in your inbox.
* **Academics & Writers:** Collect sources, an outline and follow-up questions to start a paper or article.

## ✨ Key Features

* **📝 Live, cited reports:** The report streams as it is written, with numbered citations and a source list.
* **🛟 Built-in fallbacks:** A template plan and a backup writer cover slow or failed model calls.
* **📬 Inbox delivery:** The finished report is shown on screen, then emailed as formatted HTML.





## 🌱 Few things changed:
 
 - *|🎨 **Soothing themes** | *Slate & Sage* dark and *Warm Alabaster* light themes, each upto user's comfort and assist in hours of work |*
 - *| 🧠 **New engine** | Groq-hosted `gpt-oss` models, with fallbacks when planning or writing fails |*
 - *| 🔗 **Show your sources** | Numbered citations linked to a source list built in code |*
 - *| 📅 **Research habit** | Add a daily research session to Google Calendar |*

## ⚙️ Engineering Highlights

| Challenge | Approach |
|---|---|
| Planning delays the first search | The raw question is searched while the planner runs |
| Slow searches hold up the report | 60% quorum, a short grace period, and a research deadline |
| Planner is slow or fails | Template search plan |
| Writer fails or stalls | Timeouts, then a smaller backup model |
| Model returns invalid JSON | Retry, then prompted JSON validated with Pydantic |
| Repetitive sources | URL deduplication and a cap of 3 results per domain |
| Invented links or citation numbers | Source list built in code; out-of-range citations removed |


## 🛠 Tech Stack

* **Language:** Python
* **Agent Framework:** `openai-agents`
* **LLM Provider:** Groq (OpenAI-compatible API)
* **Search:** `ddgs` (DuckDuckGo, Brave, Startpage, Mojeek)
* **Data Validation:** `Pydantic`
* **Web Interface:** `Gradio` 6
* **Formatting & Delivery:** `Markdown`, SMTP (`smtplib`), Pushover via `Requests`

## 🚀 Getting Started

### Prerequisites

* Python 3.10 or higher
* A [Groq API key](https://console.groq.com/keys)
* For email delivery: SMTP credentials, such as an email app password

### Installation

**1. Navigate to the project directory**

```bash
cd inquery
```

**2. Create and activate a virtual environment**

```bash
python -m venv venv

# Linux/macOS
source venv/bin/activate

# Windows
venv\Scripts\activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Create a `.env` file in the project root**

```env
# Required
GROQ_API_KEY="your-groq-api-key"

# Email delivery (the report is sent from and to this address)
USE_EMAIL=true
EMAIL_ADDRESS="you@example.com"
EMAIL_SMTP_SERVER="smtp.gmail.com"
EMAIL_APP_PASSWORD="your-app-password"

# Used only when USE_EMAIL=false
PUSHOVER_USER="your-pushover-user-key"
PUSHOVER_TOKEN="your-pushover-app-token"

# Optional: enables OpenAI tracing
# OPENAI_API_KEY="your-openai-api-key"
```

SMTP uses STARTTLS on port 587.

**5. Start the application**

```bash
python app.py
```

**6. Open the app** at [http://127.0.0.1:7860](http://127.0.0.1:7860)

For a minimal interface without custom styling, run `python simple.py` instead.

## 🎛 Configuration

All settings are optional environment variables.

| Variable | Default | Purpose |
|---|---|---|
| `FAST_MODEL` | `openai/gpt-oss-20b` | Planner, email and backup writer model |
| `WRITER_MODEL` | `openai/gpt-oss-120b` | Main writer model |
| `HOW_MANY_SEARCHES` | `5` | Searches per question, including the question itself |
| `SEARCH_CONCURRENCY` | `4` | Searches running at once |
| `SEARCH_BACKEND` | `duckduckgo,brave,startpage,mojeek` | Search engines used |
| `PLAN_TIMEOUT` | `10` | Seconds before using the template plan |
| `RESEARCH_TIMEOUT` | `28` | Deadline in seconds for planning and searching |
| `SEARCH_QUORUM` | `0.6` | Share of searches needed before dropping slow ones |
| `STRAGGLER_GRACE` | `3` | Extra seconds to wait after the quorum is met |
| `ENGINE_TIMEOUT` | `4` | Timeout in seconds for each search engine request |
| `SEARCH_TIMEOUT` | `8` | Hard limit in seconds for each search attempt |
| `FIRST_TOKEN_TIMEOUT` | `40` | Seconds to wait for the writer to start |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Model API endpoint |

## 📁 Project Structure

```text
inquery/
├── app.py                # Main Gradio app
├── simple.py             # Minimal Gradio app
├── research_manager.py   # Pipeline orchestration
├── planner_agent.py      # Search planning
├── search_agent.py       # Web retrieval and source packing
├── writer_agent.py       # Report writing and citations
├── email_agent.py        # Report delivery
├── structured.py         # Reliable structured output
├── model_config.py       # Models and API client
├── messenger.py          # SMTP and Pushover
├── styles.py             # UI content, CSS and JavaScript
└── requirements.txt
```

## ⚠️ Limitations

* Reports rely on short search snippets, not full web pages.
* model rate limits and search engine availability might affect speed and results.
* Email is sent automatically when a report finishes.


## 🔮 What's Next: QA Room
 
> **Don't just read the report. Challenge it.**
 
A space to work through your research with a smart, proactive AI partner:
 
* **🔍 Cross-question:** Probe claims, dig into gaps and ask follow-ups.
* **💡 Brainstorm:** Explore new angles and ideas, with the bot suggesting directions on its own.
