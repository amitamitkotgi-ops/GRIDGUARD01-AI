"""Operator sessions and independent ingestion credentials."""
import logging
import secrets
import time
from urllib.parse import urlsplit

from fastapi import Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from config.settings import settings

sessions = {}
log = logging.getLogger(__name__)


def secure_origin(value):
    try:
        url = urlsplit(value)
        return (url.scheme == "https" and bool(url.hostname) and not url.username
                and not url.password and not url.path and not url.query and not url.fragment
                and "*" not in value and "@" not in value and url.port != 0
                and not any(c.isspace() for c in value))
    except ValueError:
        return False


def validate():
    keys = (settings.OPERATOR_KEY, settings.DEVICE_KEY)
    if any(len(k) < 32 or not k.isascii() or any(c.isspace() or not c.isprintable() for c in k) for k in keys) or keys[0] == keys[1]:
        raise RuntimeError("Configure distinct ASCII OPERATOR_KEY and DEVICE_KEY (32+ characters)")
    if settings.PRODUCTION:
        origins = settings.get_cors_origins()
        if (not settings.DATABASE_URL.startswith("sqlite:///") or ":memory:" in settings.DATABASE_URL
                or not origins or settings.DEMO_AUTO_START or settings.API_HOST != "127.0.0.1"
                or any(not secure_origin(o) for o in origins)
                or len(origins) != len(settings.CORS_ORIGINS.split(","))):
            raise RuntimeError("Production requires explicit HTTPS origins, loopback and demo disabled")


def matches(value, key):
    return bool(key and value.isascii() and secrets.compare_digest(value, key))


def allowed(conn):
    origin = conn.headers.get("origin")
    return origin is None or origin in settings.get_cors_origins()


def operator(conn):
    return allowed(conn) and (
        matches(conn.headers.get("x-api-key", ""), settings.OPERATOR_KEY)
        or sessions.get(conn.cookies.get("gg"), 0) > time.monotonic()
    )


async def authorize(request: Request):
    if operator(request):
        request.state.role = "operator"
    elif allowed(request) and matches(request.headers.get("x-api-key", ""), settings.DEVICE_KEY):
        if request.method != "POST" or request.url.path not in ("/api/telemetry", "/api/v1/telemetry"):
            raise HTTPException(403, "Device limited to ingestion")
        request.state.role = "device"
    else:
        raise HTTPException(401, "Authentication required")


def install(app):
    @app.post("/session")
    async def login(request: Request):
        if not allowed(request) or not matches(request.headers.get("x-api-key", ""), settings.OPERATOR_KEY):
            raise HTTPException(401, "Invalid key")
        now = time.monotonic()
        for token in list(sessions):
            if sessions[token] <= now:
                sessions.pop(token, None)
        sessions.pop(request.cookies.get("gg"), None)
        token = secrets.token_urlsafe(32)
        sessions[token] = now + 3600
        response = JSONResponse({"expires_in": 3600})
        response.set_cookie("gg", token, max_age=3600, httponly=True,
                            secure=settings.PRODUCTION, samesite="strict")
        return response

    @app.middleware("http")
    async def guard(request, call_next):
        path = request.url.path
        if path.startswith("/dashboard") and (path.endswith(("/", ".html")) or path == "/dashboard") and not operator(request):
            return HTMLResponse("""<!doctype html><title>GridGuard sign in</title>
<body style="background:#101b2a;color:white;font:18px system-ui;margin:15%">
<h1>GridGuard AI</h1><form id="login"><label>Operator key
<input type="password" required id="key"></label> <button>Sign in</button></form>
<p id="error"></p><script>
document.querySelector('form').onsubmit=async e=>{
 e.preventDefault();
 const res=await fetch('/session',{method:'POST',headers:{'X-API-Key':document.querySelector('input').value}});
 if(res.ok) location.reload(); else document.querySelector('p').textContent='Sign in failed';
}</script>""", headers={"Cache-Control":"no-store"})
        try:
            result = await call_next(request)
            if path.startswith("/api") or path.endswith(".html") or path.endswith("/"):
                result.headers["Cache-Control"] = "no-store"
            return result
        except Exception as exc:
            log.error("Unhandled request failure %s", type(exc).__name__)
            return JSONResponse({"detail":"Internal server error"}, 500)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail":"Invalid request"}, 422)
