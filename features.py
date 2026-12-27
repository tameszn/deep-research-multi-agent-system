"""Brief card, citation export, and the extra CSS/JS."""
import asyncio
import difflib
import html
import re
import time

_CITE = re.compile(r"\[(\d+)\](?!\()")


def link_citations(report: str) -> str:
    """Turn [1] into [1](url) using the report's own source list."""
    body, sep, sources = report.partition("\n## Sources\n")
    urls = dict(re.findall(r"^(\d+)\. \[.*\]\((\S+)\)$", sources, re.M))
    body = _CITE.sub(lambda m: f"[{m[1]}]({urls[m[1]]})" if m[1] in urls else m[0], body)
    return body + sep + sources


def _figs(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)*", _CITE.sub("", text))}


async def sharpen(quick: str, summary: str) -> str:
    """Minimal rewrite of the quick answer against the findings. Unchanged on failure."""
    try:
        from agents import Agent, Runner
        from model_config import fallback_writer_model, settings
        agent = Agent(name="Brief Reviser", model=fallback_writer_model, model_settings=settings(500),
                      instructions="Correct or sharpen the draft using only the findings. Change as few "
                      "words as possible, keep the same length, plain text, no citations.")
        run = Runner.run(agent, f"Draft: {quick}\nFindings: {summary}")
        out = (await asyncio.wait_for(run, 8)).final_output
        return " ".join(str(out).split()) or quick
    except Exception:
        return quick


def brief_card(quick: str, revised: str = "", report: str = "", collapsed: bool = False) -> str:
    if not quick:
        return ""
    cited = _figs(" ".join(s for s in re.split(r"(?<=[.!?])\s+", report.partition("\n## Sources")[0])
                           if _CITE.search(s)))

    def mark(words):
        return " ".join(f'<u>{html.escape(w)}</u>' if _figs(w) & cited else html.escape(w) for w in words)

    old, new = quick.split(), (revised or quick).split()
    parts = []
    for op, a, b, c, d in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if op == "equal":
            parts.append(mark(new[c:d]))
        else:
            if a < b:
                parts.append(f"<del>{html.escape(' '.join(old[a:b]))}</del>")
            if c < d:
                parts.append(f"<ins>{mark(new[c:d])}</ins>")
    text = f"<p>{' '.join(parts)}</p>"
    if collapsed:
        return f'<details class="dr-card"><summary>TL;DR</summary>{text}</details>'
    if collapsed:
        return f'<details class="dr-quick"><summary>TL;DR</summary>{text}</details>'
    return f'<div class="dr-quick"><strong>Pulling the threads together</strong>{text}</div>'


_sent: list[float] = []


def send_report(to: str, report: str) -> str:
    """Email the report to a visitor's address. Capped, because the page is public."""
    import markdown
    from email_agent import EMAIL_TEMPLATE, USE_EMAIL
    from messenger import send_email

    to = to.strip()
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", to):
        return "Enter one valid email address."
    if not USE_EMAIL:
        return "Email delivery is switched off."
    _sent[:] = [t for t in _sent if time.time() - t < 3600]
    if len(_sent) >= 10:
        return "Email limit reached. Try again later."
    _sent.append(time.time())
    title = re.search(r"^# (.+)", report, re.M)
    body = markdown.markdown(report, extensions=["tables", "fenced_code", "sane_lists"])
    try:
        send_email(title[1] if title else "Your research report", report,
                   EMAIL_TEMPLATE.format(body=body))
    except Exception as e:
        return f"Email failed ({type(e).__name__}). Try again."
    return "Email sent."


CSS = """
#dr-search { position: relative; }
#dr-glow { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
#dr-glow rect { fill: none; stroke: #34D399; stroke-width: .5px; stroke-dasharray: 14 86;
  filter: drop-shadow(0 0 3px #34D399); }
#dr-search.dr-blink { animation: dr-blink .35s 1; }
@keyframes dr-blink { 50% { box-shadow: 0 0 0 4px #34D39988; } }
.dr-quick { background: var(--dr-surface); border: 2px solid #5F7F70; border-radius: 6px;
  box-shadow: 5px 5px 0 #2F4A3D; padding: .9rem 1.1rem; margin: 0 5px 1.5rem 0; }
#dr-refine { gap: .5rem !important; margin-top: .5rem; }
#dr-refine .block, #dr-refine .form, #dr-refine .wrap { background: transparent !important;
  border: none !important; box-shadow: none !important; padding: 0 !important; }
#dr-refine p { margin: 0 !important; font-size: .8rem; color: var(--dr-muted) !important; }
#dr-refine textarea, #dr-refine input[type=text] { background: var(--dr-surface) !important; font-size: .85rem;
  border: 1px solid var(--dr-border) !important; border-radius: 8px !important; padding: .5rem .75rem !important; }
#dr-refine .wrap { gap: 6px !important; }
#dr-refine input[type=radio] { position: absolute; opacity: 0; }
#dr-refine label { background: transparent !important; border: 1px solid var(--dr-border) !important;
  border-radius: 999px !important; padding: .25rem .7rem !important; font-size: .78rem; box-shadow: none !important; }
#dr-refine label:hover, #dr-refine label:focus-within, #dr-refine label.selected { border-color: var(--dr-accent) !important; }
#dr-use { align-self: flex-start; width: auto !important; background: var(--dr-accent) !important;
  color: var(--dr-on-accent) !important; border-radius: 999px; font-size: .75rem; }
.dr-quick u { text-decoration: underline 2px #84A98C; } .dr-quick del { opacity: .5; }
.dr-quick ins { text-decoration: none; background: #84A98C33; }
#dr-email, #dr-save { width: 100%; max-width: 820px; margin: .75rem auto 0 !important; padding: 1rem !important;
  background: var(--dr-surface) !important; border: 1px solid var(--dr-border); border-radius: 16px; }
#dr-report { margin-bottom: 0 !important; }
.dr-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 14px; margin: 0 5px 1.25rem 0; }
.dr-ev { background: var(--dr-surface); border: 2px solid #5F7F70; border-radius: 6px; box-shadow: 4px 4px 0 #2F4A3D;
  padding: .75rem; font-size: .82rem; overflow-wrap: anywhere; }
.dr-ev b { display: block; font-size: 1.3rem; }
#dr-email-yes { background: var(--dr-accent) !important; color: var(--dr-on-accent) !important; }
#dr-signup { position: fixed !important; left: 12px; bottom: 12px; z-index: 50; width: 30% !important;
  max-width: 280px; min-width: 200px !important; padding: .6rem !important; gap: .4rem !important;
  background: var(--dr-surface) !important; border: 1px solid var(--dr-border); border-radius: 4px;
  font-size: .75rem; opacity: .92; }
body::after { content: ""; position: fixed; top: 0; left: 0; height: 4px; width: 100%; z-index: 9999; box-sizing: border-box;
  background: #84A98C; border-bottom: 1px solid #0F1419; box-shadow: 0 2px 0 #2F4A3D; transform-origin: left; transform: scaleX(var(--dr-scroll, 0)); pointer-events: none; }
@media (prefers-reduced-motion: reduce) { #dr-glow { display: none; } #dr-search.dr-blink { animation: none; } }
"""

HEAD = """<script>(() => {
addEventListener("scroll", () => { const d = document.documentElement, m = d.scrollHeight - innerHeight;
  d.style.setProperty("--dr-scroll", m > 0 ? d.scrollTop / m : 0); }, {passive: true});

let mx = .5, my = 0, pos = 0, start = null;
addEventListener("mousemove", e => { mx = e.clientX / innerWidth; my = e.clientY; }, {passive: true});
const frame = now => {
  requestAnimationFrame(frame);
  const bar = document.getElementById("dr-search");
  if (!bar || !bar.offsetWidth) return;
  let svg = document.getElementById("dr-glow");
  if (!svg) {
    const ns = "http://www.w3.org/2000/svg";
    svg = document.createElementNS(ns, "svg"); svg.id = "dr-glow";
    const r = document.createElementNS(ns, "rect");
    r.setAttribute("pathLength", "100"); r.setAttribute("rx", "12");
    svg.append(r); bar.append(svg);
  }
  const w = bar.clientWidth, h = bar.clientHeight, rect = svg.firstChild, box = bar.getBoundingClientRect();
  rect.setAttribute("width", w); rect.setAttribute("height", h);
  start ??= now;
  const t = (now - start) / 1800;
  if (t < 1) pos = 100 * t * t * (3 - 2 * t);
  else {
    const below = my > box.top + box.height / 2;
    const target = 100 * (below ? w + h + (1 - mx) * w : mx * w) / (2 * w + 2 * h);
    pos += ((target - pos + 150) % 100 - 50) * .07;
  }
  rect.style.strokeDashoffset = 7 - pos;
};
requestAnimationFrame(frame);

let last = 0;
const blink = () => { const s = document.getElementById("dr-search");
  if (!s || Date.now() - last < 600) return;
  last = Date.now(); s.classList.add("dr-blink"); setTimeout(() => s.classList.remove("dr-blink"), 360); };
addEventListener("click", e => e.target.closest("#dr-run") && blink(), true);
addEventListener("keydown", e => e.key === "Enter" && !e.repeat && e.target.closest("#dr-query") && blink(), true);
})();</script>"""