"""The #account dashboard. Runs in the browser and reads only the signed-in user's rows."""
CSS = """
.dr-strip { border:1px solid var(--dr-border); border-radius:8px; padding:8px 12px; margin-bottom:12px; font:12px 'JetBrains Mono',monospace; }
.dr-strip div { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; } .dr-strip code { margin-left:4px; font-size:11px; }
.dr-strip small, .dr-strip .dr-mono { color:var(--dr-muted); }
#dr-account section { border-top:1px solid var(--dr-border); margin-top:28px; padding-top:12px; }
#dr-account .row { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:8px 0; font-size:13px; }
#dr-account .cols { display:grid; grid-template-columns:1fr 1fr; } #dr-account .cols > div + div { border-left:1px solid var(--dr-border); padding-left:16px; }
#dr-account .spark { width:100%; height:64px; }
#dr-account { position:fixed; inset:0; z-index:900; overflow:auto; background:var(--dr-bg); color:var(--dr-text); padding:28px 16px 60px; }
#dr-account > div { max-width:760px; margin:auto; }
#dr-account h2 { font:500 26px/1.35 Newsreader,Georgia,serif; color:var(--dr-text); }
#dr-account button { border:1px solid var(--dr-border); border-radius:8px; background:var(--dr-surface); color:var(--dr-text); padding:6px 12px; margin:0 6px 6px 0; cursor:pointer; }
#dr-account button[aria-pressed=true] { border-color:var(--dr-accent); }
#dr-account .mono { font:12px 'JetBrains Mono',monospace; letter-spacing:.04em; color:var(--dr-muted); }
#dr-account .stats { display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin:16px 0; }
#dr-account .box, #dr-account article { border:1px solid var(--dr-border); border-radius:8px; background:var(--dr-surface); padding:12px; margin-bottom:10px; }
#dr-account b { display:block; font:500 22px 'JetBrains Mono',monospace; }
#dr-account progress { width:100%; accent-color:var(--dr-accent); }
"""

HEAD = r"""<script>(() => {
const PROMPTS = ["Most popular AI agent frameworks in 2026", "Economics of nuclear microreactors", "How autonomous freight changes supply chains"];
const TOPICS = { AI: /\b(ai|agent|agentic|llm|rag|model)s?\b/i, Health: /health|disease|symptom|medic|cancer|diet/i,
  Economy: /econom|market|financ|trade|cost|supply/i, Science: /science|energy|nuclear|climate|space|physics/i };
const topic = q => Object.keys(TOPICS).find(k => TOPICS[k].test(q)) || "Other";
const links = md => [...(md.split("\n## Sources")[1] || "").matchAll(/\]\((https?:[^)\s]+)\)/g)].map(m => m[1]);
const el = (tag, text, parent, cls) => { const e = document.createElement(tag); if (text) e.textContent = text;
  if (cls) e.className = cls; parent?.append(e); return e; };
const button = (text, parent, fn) => { el("button", text, parent).onclick = fn; };

const run = (query, old) => { location.hash = "";
  const box = document.querySelector("#dr-query textarea, #dr-query input"); if (!box) return;
  box.value = query; box.dispatchEvent(new Event("input", { bubbles: true }));
  setTimeout(() => document.getElementById("dr-run").click(), 100);
  if (old) watch(old); };
const watch = old => { let busy = false, n = 0; const t = setInterval(() => {
  const report = document.getElementById("dr-report");
  if (report?.querySelector(".dr-status-busy")) busy = true;
  if (busy && report.querySelector(".dr-status-done")) { clearInterval(t);
    const now = [...([...report.querySelectorAll("ol")].pop()?.querySelectorAll("a") || [])].map(a => a.href);
    const added = now.filter(u => !old.includes(u)).length, gone = old.filter(u => !now.includes(u)).length;
    window.drToast(`Source diff · ${added} new, ${gone} dropped`); }
  if (++n > 600) clearInterval(t); }, 500); };

const pdf = async r => {
  if (!window.jspdf) await new Promise((ok, no) => { const s = el("script", "", document.head);
    s.src = "https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js"; s.onload = ok; s.onerror = no; });
  const doc = new jspdf.jsPDF({ unit: "pt", format: "a4" }); doc.setFontSize(11);
  const text = r.report.replace(/^#+\s*/gm, "").replace(/\*\*|^> /gm, "").replace(/\[([^\]]*)\]\((https?:[^)]+)\)/g, "$1 ($2)");
  let y = 50;
  doc.splitTextToSize(text, 500).forEach(line => { if (y > 790) { doc.addPage(); y = 50; } doc.text(line, 48, y); y += 15; });
  doc.save((r.query.replace(/[^\w]+/g, "-").slice(0, 40) || "report") + ".pdf"); };

const section = (root, title, sub) => { const s = el("section", "", root); el("h3", title, s, "mono"); if (sub) el("p", sub, s, "mono"); return s; };
const avg = (rows, k) => { const v = rows.map(r => r.metrics[k]).filter(x => x != null);
  return v.length ? Math.round(10 * v.reduce((a, b) => a + b, 0) / v.length) / 10 : null; };
const top = list => Object.entries(list.reduce((o, x) => (o[x] = (o[x] || 0) + 1, o), {})).filter(e => e[1] > 1).sort((a, b) => b[1] - a[1]).slice(0, 6).map(e => e[0]);
const STOP = new Set("a an and are as at be by do does for from how in is it of on or that the this to what when which who why with".split(" "));

const spark = (root, rows) => { const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 300 64"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("class", "spark");
  [["specificityScore", "var(--dr-muted)"], ["hitRate", "var(--dr-accent)"]].forEach(([k, color]) => {
    const line = document.createElementNS(ns, "polyline");
    line.setAttribute("points", rows.map((r, i) => r.metrics[k] == null ? "" : `${300 * i / (rows.length - 1)},${62 - .6 * r.metrics[k]}`).join(" "));
    line.setAttribute("style", `fill:none;stroke:${color};stroke-width:1.5;vector-effect:non-scaling-stroke`); svg.append(line); });
  root.append(svg); el("p", "grey: specificity · green: signal", root, "mono"); };

const render = async () => {
  document.getElementById("dr-account")?.remove();
  if (location.hash !== "#account") return;
  const page = el("div", "", document.body); page.id = "dr-account"; const root = el("div", "", page);
  button("← Workspace", root, () => location.hash = "");
  if (!window.drToken) return el("p", "Sign in to see your account.", root);
  button("Log out", root, () => window.drLogout());
  let rows, starred;
  try { [rows, starred] = await Promise.all([
    window.drApi("/rest/v1/searches?select=query,metrics,created_at&order=created_at.desc&limit=500"),
    window.drApi("/rest/v1/runs?select=query,report,created_at&order=created_at.desc&limit=100")]); }
  catch (e) { return el("p", "Couldn't load your account. Try signing in again.", root); }
  el("h2", rows.length ? "Your research so far" : "Your research canvas is clear—run your first deep query to turn raw links into structured insight.", root);
  if (!rows.length) PROMPTS.forEach(p => button(p, root, () => run(p)));
  else { const past = section(root, "PAST SEARCHES", "Your five most recent, exactly as searched.");
    rows.slice(0, 5).forEach(r => { const a = el("div", "", past, "row"); el("span", r.query, a); button("Re-run", a, () => run(r.query)); }); }
  const all = [...rows].reverse();
  if (all.length >= 2) spark(section(root, "SPECIFICITY / SIGNAL", "Query specificity against cited source yield over time."), all);
  if (all.length >= 6) { const s = section(root, "FIRST 3 VS LATEST 3", "Retrieval efficiency across your earliest and most recent queries.");
    const grid = el("div", "", s, "cols");
    [["First 3", all.slice(0, 3)], ["Latest 3", all.slice(-3)]].forEach(([name, set]) => {
      const c = el("div", "", grid); el("p", name, c, "mono"); el("p", `Signal ${avg(set, "hitRate") ?? "–"}%`, c); el("p", `Searches ${avg(set, "retryCount")}`, c); }); }
  const good = rows.filter(r => r.metrics.hitRate >= 65);
  const words = top(good.flatMap(r => [...new Set((r.query.toLowerCase().match(/[a-z0-9-]+/g) || []).filter(w => !STOP.has(w)))]));
  const hosts = top(good.flatMap(r => r.metrics.domains || []));
  if (words.length || hosts.length) { const s = section(root, "HIGH-YIELD TERMS & DOMAINS", "Keywords and domains consistently producing cited results.");
    if (words.length) el("p", words.join(" · "), s); if (hosts.length) el("p", hosts.join(" · "), s); }
  const stars = section(root, "STARRED ARTICLES");
  if (!starred.length) el("p", "None, let's save some.", stars);
  starred.forEach(r => { const a = el("div", "", stars, "row"); el("span", `${r.query} · ${r.created_at.slice(0, 10)}`, a);
    button("↓", a, () => pdf(r).catch(() => window.drToast("Download failed."))); a.lastChild.title = "Download PDF"; a.lastChild.setAttribute("aria-label", "Download PDF"); }); };
addEventListener("hashchange", render);
addEventListener("load", () => setTimeout(render, 300));
})();</script>"""