"""OAuth for the Satish MCP connector, so claude.ai can connect without the key in a URL.

The flow (OAuth 2.1 with PKCE and dynamic client registration, as MCP asks):

1. Claude calls /api/mcp, gets 401 pointing at the protected-resource metadata.
2. It reads /.well-known/oauth-authorization-server, registers itself
   (/api/oauth/register) and opens /api/oauth/authorize in the browser.
3. That page asks the owner to paste an agent key made in Satish → Connect
   to Claude. Signing in with Telegram isn't possible in a normal browser,
   and the key already carries the permissions and limits the owner chose.
4. Claude swaps the one-time code for an access token (/api/oauth/token).

Tokens are signed, short-lived and tied to the key: revoking or pausing the
key in the app cuts the connector off at once. Clients, codes and tokens are
stateless (HMAC-signed); codes are also remembered in memory so each works once.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlparse

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from xp_core.config import get_settings
from xp_core.db import get_session_factory
from xp_core.logging import get_logger
from xp_core.models.entities import AgentKey, User

from app.api.mcp import public_base
from app.services import agent_service as svc

log = get_logger(__name__)
router = APIRouter(tags=["oauth"])

ACCESS_TTL = 24 * 3600
REFRESH_TTL = 90 * 24 * 3600
CODE_TTL = 300
_used_codes: dict[str, float] = {}


def _secret() -> bytes:
    s = get_settings()
    base = s.agent_wallet_key or s.ops_operator_token or s.telegram_bot_token
    if not base:
        raise RuntimeError("OAuth needs XP_AGENT_WALLET_KEY (or the bot token) to sign tokens.")
    return hashlib.sha256(b"satish-oauth|" + base.encode()).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign(kind: str, payload: dict) -> str:
    body = _b64(json.dumps({**payload, "t": kind}, separators=(",", ":")).encode())
    mac = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{mac}"


def verify(kind: str, token: str) -> dict | None:
    try:
        body, mac = token.split(".", 1)
        want = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(mac, want):
            return None
        data = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError, RuntimeError):
        return None
    if data.get("t") != kind or int(data.get("e", 0)) < time.time():
        return None
    return data


async def key_from_access_token(session, token: str) -> tuple[User, AgentKey] | None:
    data = verify("access", token.removeprefix("sat_at_"))
    if not data:
        return None
    k = await session.get(AgentKey, data.get("k"))
    if k is None or k.revoked_at is not None:
        return None
    user = await session.get(User, k.user_id)
    return (user, k) if user else None


# ------------------------------------------------------------------ metadata


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/api/mcp")
async def protected_resource(request: Request) -> dict:
    base = public_base(request)
    return {"resource": f"{base}/api/mcp", "authorization_servers": [base], "bearer_methods_supported": ["header"],
            "resource_name": "Satish wallet"}


@router.get("/.well-known/oauth-authorization-server")
@router.get("/.well-known/openid-configuration")
async def authorization_server(request: Request) -> dict:
    base = public_base(request)
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/api/oauth/authorize",
        "token_endpoint": f"{base}/api/oauth/token",
        "registration_endpoint": f"{base}/api/oauth/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": ["satish"],
    }


# ------------------------------------------------------------------ registration


def _redirect_ok(uri: str) -> bool:
    u = urlparse(uri)
    host = (u.hostname or "").lower()
    allowed = [h.strip().lower() for h in get_settings().agent_oauth_redirect_hosts.split(",") if h.strip()]
    if host in ("localhost", "127.0.0.1"):
        return host in allowed and u.scheme in ("http", "https")
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in allowed)


@router.post("/api/oauth/register", status_code=201)
async def register(request: Request) -> JSONResponse:
    try:
        meta = await request.json()
    except json.JSONDecodeError:
        return JSONResponse({"error": "invalid_client_metadata"}, status_code=400)
    uris = [u for u in (meta.get("redirect_uris") or []) if isinstance(u, str)][:5]
    if not uris or not all(_redirect_ok(u) for u in uris):
        return JSONResponse({"error": "invalid_redirect_uri",
                             "error_description": "Only Claude's own sign-in return addresses are allowed."}, status_code=400)
    name = str(meta.get("client_name") or "An app")[:60]
    client_id = sign("client", {"r": uris, "n": name, "e": int(time.time()) + 10 * 365 * 86400})
    return JSONResponse(status_code=201, content={
        "client_id": client_id, "client_name": name, "redirect_uris": uris,
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "token_endpoint_auth_method": "none", "client_id_issued_at": int(time.time()),
    })


def _client(client_id: str) -> dict | None:
    return verify("client", client_id)


# ------------------------------------------------------------------ authorize


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Connect to Satish</title><style>
body{{font:16px/1.5 system-ui,sans-serif;background:#0f1115;color:#e8e8e8;display:grid;place-items:center;min-height:100vh;margin:0}}
main{{max-width:420px;padding:28px;background:#181b21;border-radius:16px;margin:16px}}
h1{{font-size:22px;margin:0 0 8px}} p{{color:#b9bcc4;margin:8px 0}} b{{color:#fff}}
input{{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #333;background:#0f1115;color:#fff;font:14px monospace}}
button{{width:100%;margin-top:14px;padding:12px;border:0;border-radius:10px;background:#f7931a;color:#000;font-weight:600;font-size:16px;cursor:pointer}}
.err{{color:#ff8080}} small{{color:#8a8f98}}</style></head><body><main>
<h1>⚡ Connect {client} to Satish</h1>
<p><b>{client}</b> ({host}) is asking to use your Satish wallet.</p>
<p>In the Satish app, open <b>Connect to Claude</b>, make a key, and paste it here. The key's permissions and spending limits decide what it can do; you can pause or revoke it there at any time.</p>
{error}
<form method="post" action="/api/oauth/authorize">
{hidden}
<input name="agent_key" placeholder="sat_agent_..." autocomplete="off" required autofocus>
<button type="submit">Connect</button>
</form>
<p><small>Only continue if you started this from Claude yourself. Payments from your main wallet always need your approval on your phone.</small></p>
</main></body></html>"""

PARAMS = ("response_type", "client_id", "redirect_uri", "code_challenge", "code_challenge_method", "state", "scope", "resource")


def _page(params: dict, client: dict, error: str = "", status: int = 200) -> HTMLResponse:
    hidden = "".join(f'<input type="hidden" name="{k}" value="{html.escape(params.get(k) or "")}">' for k in PARAMS)
    host = urlparse(params.get("redirect_uri") or "").netloc
    body = PAGE.format(client=html.escape(client.get("n") or "An app"), host=html.escape(host), hidden=hidden,
                       error=f'<p class="err">{html.escape(error)}</p>' if error else "")
    return HTMLResponse(body, status_code=status, headers={
        "X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'", "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer"})


def _check(params: dict) -> tuple[dict | None, str]:
    client = _client(params.get("client_id") or "")
    if client is None:
        return None, "Unknown app. Start the connection again from Claude."
    if params.get("redirect_uri") not in client.get("r", []) or not _redirect_ok(params.get("redirect_uri") or ""):
        return None, "This app's return address doesn't match. Start again from Claude."
    if params.get("response_type") != "code" or params.get("code_challenge_method") != "S256" or not params.get("code_challenge"):
        return None, "This sign-in request is missing its security check (PKCE). Start again from Claude."
    return client, ""


@router.get("/api/oauth/authorize")
async def authorize_page(request: Request) -> HTMLResponse:
    params = {k: request.query_params.get(k) for k in PARAMS}
    client, err = _check(params)
    if client is None:
        return HTMLResponse(f"<p>{html.escape(err)}</p>", status_code=400)
    return _page(params, client)


@router.post("/api/oauth/authorize", response_model=None)
async def authorize_submit(request: Request) -> HTMLResponse | RedirectResponse:
    form = await _form(request)
    params = {k: str(form.get(k) or "") or None for k in PARAMS}
    client, err = _check(params)
    if client is None:
        return HTMLResponse(f"<p>{html.escape(err)}</p>", status_code=400)
    raw = str(form.get("agent_key") or "").strip()
    async with get_session_factory()() as session:
        who = await svc.resolve_key(session, raw)
    if who is None:
        return _page(params, client, "That key isn't valid, or it was revoked. Make a new one in Satish → Connect to Claude.", 401)
    _, key = who
    code = sign("code", {"k": key.id, "c": params["code_challenge"], "r": params["redirect_uri"],
                         "i": hashlib.sha256((params["client_id"] or "").encode()).hexdigest()[:24],
                         "j": secrets.token_hex(8), "e": int(time.time()) + CODE_TTL})
    log.info("agent_oauth_authorized", key_id=key.id, client=client.get("n"))
    q = {"code": code}
    if params.get("state"):
        q["state"] = params["state"]
    sep = "&" if "?" in params["redirect_uri"] else "?"
    return RedirectResponse(f"{params['redirect_uri']}{sep}{urlencode(q)}", status_code=302)


# ------------------------------------------------------------------ token


def _token_error(error: str, desc: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": error, "error_description": desc}, status_code=status, headers={"Cache-Control": "no-store"})


async def _issue(key_id: str) -> JSONResponse:
    now = int(time.time())
    return JSONResponse({
        "access_token": "sat_at_" + sign("access", {"k": key_id, "e": now + ACCESS_TTL}),
        "token_type": "Bearer",
        "expires_in": ACCESS_TTL,
        "refresh_token": "sat_rt_" + sign("refresh", {"k": key_id, "e": now + REFRESH_TTL, "j": secrets.token_hex(6)}),
        "scope": "satish",
    }, headers={"Cache-Control": "no-store"})


async def _form(request: Request) -> dict[str, str]:
    """application/x-www-form-urlencoded (what OAuth uses), parsed without extra packages."""
    raw = (await request.body())[:16384].decode("utf-8", "replace")
    return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}


@router.post("/api/oauth/token")
async def token(request: Request) -> JSONResponse:
    f = await _form(request)
    grant_type, code, redirect_uri = f.get("grant_type", ""), f.get("code"), f.get("redirect_uri")
    client_id, code_verifier, refresh_token = f.get("client_id"), f.get("code_verifier"), f.get("refresh_token")
    now = time.time()
    for c, exp in list(_used_codes.items()):
        if exp < now:
            _used_codes.pop(c, None)
    if grant_type == "authorization_code":
        data = verify("code", code or "")
        if not data or not code_verifier:
            return _token_error("invalid_grant", "The code is invalid or expired.")
        if data["j"] in _used_codes:
            return _token_error("invalid_grant", "This code was already used.")
        challenge = _b64(hashlib.sha256(code_verifier.encode()).digest())
        if not hmac.compare_digest(challenge, data["c"]):
            return _token_error("invalid_grant", "PKCE check failed.")
        if redirect_uri and redirect_uri != data["r"]:
            return _token_error("invalid_grant", "redirect_uri doesn't match.")
        if client_id and hashlib.sha256(client_id.encode()).hexdigest()[:24] != data["i"]:
            return _token_error("invalid_client", "client_id doesn't match.")
        _used_codes[data["j"]] = data["e"]
        key_id = data["k"]
    elif grant_type == "refresh_token":
        data = verify("refresh", (refresh_token or "").removeprefix("sat_rt_"))
        if not data:
            return _token_error("invalid_grant", "The refresh token is invalid or expired.")
        key_id = data["k"]
    else:
        return _token_error("unsupported_grant_type", "Use authorization_code or refresh_token.")
    async with get_session_factory()() as session:
        k = await session.get(AgentKey, key_id)
        if k is None or k.revoked_at is not None:
            return _token_error("invalid_grant", "This key was revoked in Satish.")
    return await _issue(key_id)
