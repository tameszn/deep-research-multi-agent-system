"""Login / sign-up dialog. The browser calls Supabase directly, so there is no server round trip."""
import json

from accounts import KEY, URL

CSS = """
#dr-auth { --bg:#1B1B19; --line:#34342F; --text:#FAF9F6; --muted:#A3A29B; --hover:#262623;
  width:min(410px, calc(100vw - 24px)); padding:36px 32px; border:1px solid var(--line); border-radius:12px;
  background:var(--bg); color:var(--text); font:14px Inter,system-ui,sans-serif;
  opacity:0; transform:scale(.96); transition:opacity .16s ease-out, transform .18s cubic-bezier(.2,1.3,.4,1); }
:root[data-theme="light"] #dr-auth { --bg:#FAF9F6; --line:#E5E4DF; --text:#141413; --muted:#6B6A65; --hover:#F3F2EE; }
#dr-auth.on { opacity:1; transform:none; }
#dr-auth::backdrop { background:rgba(20,20,19,.35); backdrop-filter:blur(4px); }
#dr-auth h2 { font:500 26px Newsreader,Georgia,serif; margin:8px 0 16px; color:var(--text); }
#dr-auth .mono, #dr-auth label { font:500 11px 'JetBrains Mono',monospace; letter-spacing:.04em; text-transform:uppercase; color:var(--muted); }
#dr-auth button { cursor:pointer; border-radius:8px; border:1px solid var(--line); background:none; color:var(--text); padding:10px; font:500 14px Inter,sans-serif; }
#dr-auth button:hover { background:var(--hover); } #dr-auth button:focus-visible { outline:2px solid #D97757; }
#dr-auth .wide { display:block; width:100%; margin-top:8px; }
#dr-auth .cta { background:var(--text); color:var(--bg); margin-top:16px; }
#dr-auth .cta:hover { background:var(--text); box-shadow:0 0 0 2px #C96442; } #dr-auth .cta:disabled { opacity:.6; }
#dr-auth .tabs { display:grid; grid-template-columns:1fr 1fr; gap:4px; }
#dr-auth .tabs button[aria-selected=true] { border-color:#D97757; }
#dr-auth label { display:block; margin:14px 0 6px; }
#dr-auth input { box-sizing:border-box; width:100%; padding:10px 12px; border:1px solid var(--line); border-radius:8px; background:none; color:var(--text); }
#dr-auth input:focus { outline:1.5px solid #D97757; border-color:transparent; }
#dr-auth .pw { position:relative; } #dr-auth .pw button { position:absolute; right:4px; top:4px; padding:4px 8px; border:0; }
#dr-auth .msg { min-height:18px; margin:8px 0 0; color:#D97757; font-size:13px; }
#dr-auth .foot { text-align:center; margin:20px 0 0; }
#dr-auth [hidden] { display:none !important; }
#dr-auth form .cta { width:60%; margin:16px auto 0; padding:7px; font-size:13px; }
.dr-toast { position:fixed; top:14px; right:14px; z-index:10000; padding:8px 16px;
  border-radius:999px; border:1px solid var(--dr-accent); background:var(--dr-surface); color:var(--dr-text); font:500 13px Inter,sans-serif; }
.dr-star-card { border:2px solid #5F7F70; border-radius:6px; box-shadow:3px 3px 0 #2F4A3D; padding:8px 10px; margin:0 3px 10px 0; }
.dr-star-card div { white-space:pre-wrap; max-height:220px; overflow:auto; margin-top:8px; font-size:12px; }
#dr-star { align-self:flex-end; width:42px !important; min-width:42px !important; font-size:1.3rem; }
#dr-auth { max-height:90vh; }
#dr-auth img { width:16px; height:16px; vertical-align:-3px; margin-right:8px; filter:invert(1); }
:root[data-theme="light"] #dr-auth img { filter:none; }
.dr-login.on { position:relative; width:34px; padding:0; font-weight:700; }
.dr-login.on::after { content:""; position:absolute; right:0; bottom:0; width:9px; height:9px; border-radius:50%; background:#34D399; }
.dr-login { height:34px; padding:0 .9rem; border-radius:999px; border:1px solid var(--dr-border); background:var(--dr-surface); color:var(--dr-text); cursor:pointer; }
@media (prefers-reduced-motion: reduce) { #dr-auth { transition:none; transform:none; } }
"""

_MARKUP = """
<span class="mono">Step inside</span> <button data-x style="float:right" class="mono">ESC</button>
<h2></h2>
<div data-v="form">
  <button class="wide" data-oauth="github"><img src="https://cdn.jsdelivr.net/npm/simple-icons@13.0.0/icons/github.svg" alt="">Continue with GitHub</button>
  <p class="mono foot">or continue with email</p>
  <form data-f="pass" novalidate>
    <label for="dr-em">Email address</label><input id="dr-em" type="email" autocomplete="email">
    <label for="dr-pw">Password</label>
    <div class="pw"><input id="dr-pw" type="password"><button type="button" data-eye aria-label="Show password">&#128065;</button></div>
    <button class="wide cta"></button>
  </form>
  <button class="wide" data-switch></button>
</div>
<div data-v="wait" hidden><p>Successfully registered. Click the link in your email; this window will continue by itself.</p></div>
<div data-v="me" hidden><div data-list></div><button class="wide" data-out>Log out</button></div>
<p class="msg" role="alert"></p>
<p class="mono foot">Terms · Privacy</p>
"""

_JS = r"""
(() => {
const URL_ = __URL__, KEY = __KEY__;
const load = () => { try { return JSON.parse(localStorage.getItem("dr-session")); } catch (e) { return null; } };
const keep = s => { window.drToken = s?.access_token || "";
  try { s ? localStorage.setItem("dr-session", JSON.stringify(s)) : localStorage.removeItem("dr-session"); } catch (e) {} };
const api = async (path, body, token) => {
  const r = await fetch(URL_ + path, { method: body ? "POST" : "GET", body: body && JSON.stringify(body),
    headers: { apikey: KEY, "Content-Type": "application/json", ...(token && { Authorization: "Bearer " + token }) } });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.msg || d.error_description || d.message || "Something went wrong.");
  return d;
};

const hash = new URLSearchParams(location.hash.slice(1));
if (hash.get("access_token")) {
  keep({ access_token: hash.get("access_token"), refresh_token: hash.get("refresh_token") });
  history.replaceState(null, "", location.pathname);
  if (location.search.includes("popup=1")) window.close();
}
let session = load(); window.drToken = session?.access_token || "";
const refresh = async () => { if (!session?.refresh_token) return;
  try { session = await api("/auth/v1/token?grant_type=refresh_token", { refresh_token: session.refresh_token }); keep(session); }
  catch (e) { session = null; keep(null); } label(); };

const MAIL = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-3px;margin-right:8px"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></svg>';
let dlg, mode = "signup", timer;
const toast = t => { const d = document.createElement("div"); d.className = "dr-toast"; d.textContent = t;
  document.body.append(d); setTimeout(() => d.remove(), 3000); };
const q = s => dlg.querySelector(s);
const say = t => q(".msg").textContent = t;
const initial = () => { try { return JSON.parse(atob(session.access_token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).email[0].toUpperCase(); } catch (e) { return "U"; } };
const label = () => document.querySelectorAll(".dr-login").forEach(b => { b.textContent = session ? initial() : "Log in"; b.classList.toggle("on", !!session); });
const view = v => { dlg.querySelectorAll("[data-v]").forEach(e => e.hidden = e.dataset.v !== v); say(""); };
const setMode = m => { mode = m; view("form");
  q("h2").textContent = m === "signup" ? "Create your free account" : "Sign in to continue";
  q("[data-f=pass] .cta").innerHTML = MAIL + (m === "signup" ? "Sign up with email" : "Log in with email");
  q("[data-switch]").textContent = m === "signup" ? "Already registered? Log in here" : "New here? Create an account";
  q("#dr-pw").autocomplete = m === "signup" ? "new-password" : "current-password"; };
const shut = () => { dlg.classList.remove("on"); setTimeout(() => dlg.close(), 160); };

const welcome = () => { clearInterval(timer); if (dlg?.open) shut(); toast("Workspace initialized · Your research history is now synced");
  setTimeout(() => document.getElementById("dr-report")?.scrollIntoView({ behavior: "smooth" }), 200); };
const signedIn = s => { session = s; keep(s); label(); welcome(); };
const awaitConfirm = (email, password) => { view("wait"); clearInterval(timer); let tries = 0;
  timer = setInterval(async () => { if (++tries > 45) return clearInterval(timer);
    try { signedIn(await api("/auth/v1/token?grant_type=password", { email, password })); } catch (e) {} }, 4000); };

const build = () => {
  dlg = document.createElement("dialog"); dlg.id = "dr-auth"; dlg.innerHTML = __MARKUP__; document.body.append(dlg);
  dlg.addEventListener("cancel", e => { e.preventDefault(); shut(); });
  dlg.addEventListener("click", async e => {
    if (e.target === dlg) { const r = dlg.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) shut(); return; }
    const b = e.target.closest("button"); if (!b) return;
    if ("x" in b.dataset) { e.preventDefault(); shut(); }
    else if ("switch" in b.dataset) { e.preventDefault(); setMode(mode === "signup" ? "login" : "signup"); }
    else if ("eye" in b.dataset) q("#dr-pw").type = q("#dr-pw").type === "password" ? "text" : "password";
    else if ("out" in b.dataset) { session = null; keep(null); label(); setMode("login"); }
    else if (b.dataset.oauth) { const u = URL_ + "/auth/v1/authorize?provider=" + b.dataset.oauth +
        "&redirect_to=" + encodeURIComponent(location.origin + "/?popup=1");
      if (!window.open(u, "dr-oauth", "width=480,height=640")) location.href = u.replace("%3Fpopup%3D1", ""); }
  });
  dlg.addEventListener("submit", async e => {
    e.preventDefault(); const f = e.target, cta = f.querySelector(".cta"); if (cta.disabled) return;
    try {
      const email = q("#dr-em").value.trim(), password = q("#dr-pw").value;
      if (!email || !q("#dr-em").checkValidity()) return say("Enter a valid email.");
      if (password.length < 8) return say("Use at least 8 characters.");
      cta.disabled = true; say("");
      if (mode === "login") signedIn(await api("/auth/v1/token?grant_type=password", { email, password }));
      else { const d = await api("/auth/v1/signup?redirect_to=" + encodeURIComponent(location.origin + "/?confirmed=1"), { email, password });
        if (d.access_token) signedIn(d); else if (d.identities && !d.identities.length) { setMode("login"); say("That email is already registered. Log in instead."); } else awaitConfirm(email, password); }
    } catch (err) { say(err.message); } finally { cta.disabled = false; }
  });
};

const open = m => { if (session) { location.hash = "account"; return; } if (!dlg) build(); dlg.showModal(); requestAnimationFrame(() => dlg.classList.add("on"));
  setMode(m); };
addEventListener("click", e => {
  const b = e.target.closest(".dr-login, #dr-join"); if (b) open(b.id === "dr-join" ? "signup" : "login"); }, true);
addEventListener("storage", e => { if (e.key !== "dr-session") return;
  const was = session; session = load(); window.drToken = session?.access_token || ""; label(); if (session && !was) welcome(); });
window.drOpen = open; window.drToast = toast;
window.drApi = path => api(path, null, session?.access_token);
window.drLogout = () => { session = null; keep(null); label(); location.hash = ""; };
setInterval(refresh, 3000000);
if (location.search.includes("confirmed=1")) addEventListener("load", () => toast("Email confirmed"));
refresh();
let n = 0; const t = setInterval(() => { label(); if (document.querySelector(".dr-login") || ++n > 50) clearInterval(t); }, 100);
})();
"""

HEAD = ""
if URL and KEY and not KEY.startswith("sb_secret"):  # a secret key must never reach the browser
    _js = (_JS.replace("__URL__", json.dumps(URL)).replace("__KEY__", json.dumps(KEY))
           .replace("__MARKUP__", json.dumps(_MARKUP)))
    HEAD = (f'<link rel="preconnect" href="{URL}" crossorigin>'
            '<link href="https://fonts.googleapis.com/css2?family=Newsreader:wght@500&display=swap" rel="stylesheet">'
            f"<script>{_js}</script>")