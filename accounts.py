"""Supabase sign-in and saved history over plain HTTPS. Each call carries that user's own token."""
import os
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

load_dotenv(override=True)
URL = os.getenv("SUPABASE_URL", "").rstrip("/")
KEY = os.getenv("SUPABASE_KEY", "")  # publishable or anon key, never the secret one
APP_URL = os.getenv("APP_URL", "http://127.0.0.1:7860")


def _call(method: str, path: str, token: str = "", **kw):
    headers = {"apikey": KEY, **({"Authorization": f"Bearer {token}"} if token else {})}
    r = requests.request(method, URL + path, headers=headers, timeout=10, **kw)
    r.raise_for_status()
    return r.json() if r.content else {}


def oauth_url(provider: str) -> str:
    return f"{URL}/auth/v1/authorize?{urlencode({'provider': provider, 'redirect_to': APP_URL})}"


def sign_up(email: str, password: str) -> tuple[str, str]:
    try:
        data = _call("POST", "/auth/v1/signup", json={"email": email, "password": password})
    except requests.RequestException:
        return "", "Sign up failed. Check the email and use 8 or more characters."
    token = data.get("access_token", "")
    return token, "Signed in." if token else "Check your email to confirm, then log in."


def log_in(email: str, password: str) -> tuple[str, str]:
    try:
        data = _call("POST", "/auth/v1/token?grant_type=password",
                     json={"email": email, "password": password})
    except requests.RequestException:
        return "", "Login failed."
    return data["access_token"], "Signed in."


def check_token(token: str) -> tuple[str, str]:
    """Verify a token returned by Google or GitHub."""
    if not token:
        return "", ""
    try:
        user = _call("GET", "/auth/v1/user", token)
    except requests.RequestException:
        return "", "Sign in failed."
    return token, f"Signed in as {user.get('email', 'your account')}."


def save(token: str, query: str, report) -> str:
    if not token or report is None:
        return ""
    try:
        _call("POST", "/rest/v1/runs", token,
              json={"query": query[:500], "report": report.markdown_report})
    except requests.RequestException:
        return "Couldn't save to your history. Log in again."
    return "Saved to your history."


def history(token: str) -> str:
    if not token:
        return "Log in to see your history."
    try:
        rows = _call("GET", "/rest/v1/runs?select=query,report,created_at&order=created_at.desc&limit=5", token)
    except requests.RequestException:
        return "Couldn't load history. Log in again."
    return "\n\n---\n\n".join(
        f"**{r['query']}** ({r['created_at'][:10]})\n\n{r['report']}" for r in rows) or "No saved runs yet."