"""Small, fail-closed access guard for a single-operator hosted deployment.

Set MEDIAOS_PUBLIC_DEPLOYMENT=true and both MEDIAOS_AUTH_USERNAME and
MEDIAOS_AUTH_PASSWORD in the private backend environment. This intentionally
uses HTTP Basic Auth so reverse proxies can protect every API route without
putting credentials in browser storage. HTTPS is mandatory in public mode.
"""
import hmac
import os
from fastapi import Request
from fastapi.responses import JSONResponse


async def protect_public_deployment(request: Request, call_next):
    if request.url.path == "/health":
        return await call_next(request)

    public_mode = os.getenv("MEDIAOS_PUBLIC_DEPLOYMENT", "false").lower() == "true"
    if not public_mode:
        return await call_next(request)

    username = os.getenv("MEDIAOS_AUTH_USERNAME", "")
    password = os.getenv("MEDIAOS_AUTH_PASSWORD", "")
    if not username or not password:
        return JSONResponse(
            status_code=503,
            content={"detail": "Private deployment credentials are not configured."},
        )

    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    if request.url.scheme != "https" and forwarded_proto != "https":
        return JSONResponse(
            status_code=400,
            content={"detail": "HTTPS is required for the private Northstar deployment."},
        )

    origin = request.headers.get("origin")
    if origin:
        from urllib.parse import urlsplit
        parsed = urlsplit(origin)
        if not parsed.netloc or parsed.netloc.lower() != request.headers.get("host", "").lower():
            return JSONResponse(status_code=403, content={"detail": "Cross-origin request blocked."})

    auth = request.headers.get("authorization", "")
    scheme, _, encoded = auth.partition(" ")
    if scheme.lower() != "basic" or not encoded:
        return JSONResponse(
            status_code=401,
            content={"detail": "Sign in to Northstar."},
            headers={"WWW-Authenticate": 'Basic realm="Northstar MediaOS", charset="UTF-8"'},
        )

    import base64
    try:
        decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
        supplied_user, supplied_password = decoded.split(":", 1)
    except (ValueError, UnicodeDecodeError):
        supplied_user, supplied_password = "", ""

    user_ok = hmac.compare_digest(supplied_user.encode(), username.encode())
    password_ok = hmac.compare_digest(supplied_password.encode(), password.encode())
    if not (user_ok and password_ok):
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid username or password."},
            headers={"WWW-Authenticate": 'Basic realm="Northstar MediaOS", charset="UTF-8"'},
        )

    return await call_next(request)
