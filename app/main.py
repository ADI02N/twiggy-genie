from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .agent import CartEdit, Genie, _UNSET
from .commerce import CartChange, Commerce, Problem, Profile, SearchFilters
from .mcp_server import create_mcp
from .llm import status as llm_status
from .features import routes as feature_routes
from .limits import RequestLimits

WEB = Path(__file__).resolve().parents[1] / "web"


def create_app(db_path=None, use_llm=True):
    commerce = Commerce(db_path)
    mcp = create_mcp(commerce)
    mcp_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app):
        async with mcp.session_manager.run():
            yield

    def token(request):
        value = request.headers.get("Authorization", "")
        if not value.startswith("Bearer "):
            raise Problem("Bearer token required", "unauthorized", 401)
        return value[7:]

    def uid(request):
        return commerce.auth(token(request))

    def output(result):
        if hasattr(result, "model_dump"):
            result = result.model_dump(mode="json")
        elif isinstance(result, list):
            result = [r.model_dump(mode="json") if hasattr(r, "model_dump") else r for r in result]
        return JSONResponse(result)

    async def body(request):
        data = await request.json()
        if not isinstance(data, dict):
            raise Problem("Expected a JSON object")
        return data

    async def eval_token(request):
        profile = Profile.model_validate(await body(request))
        return output({"token": commerce.create_user(profile)})

    async def signup(request):
        data = await body(request)
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or not 8 <= len(password) <= 256:
            raise Problem("Provide a valid email and a password of 8–256 characters")
        profile = Profile.model_validate(data.get("profile", {}))
        return output({"token": commerce.create_user(profile, email, password)})

    async def login(request):
        data = await body(request)
        return output({"token": commerce.login(str(data.get("email", "")), str(data.get("password", "")))})

    async def profile(request):
        user = uid(request)
        if request.method == "PUT":
            return output(commerce.update_profile(user, Profile.model_validate(await body(request))))
        return output(commerce.profile(user))

    async def restaurants(request):
        allowed = {"query", "cuisine", "diet", "city", "restaurant_name"}
        filters = {k: v for k, v in request.query_params.items() if k in allowed}
        for key in ("max_price", "max_eta_minutes", "min_spice", "max_spice", "limit"):
            if key in request.query_params:
                filters[key] = int(request.query_params[key])
        if "min_rating" in request.query_params:
            filters["min_rating"] = float(request.query_params["min_rating"])
        if "veg" in request.query_params:
            filters["veg"] = request.query_params["veg"]
        if "allergens" in request.query_params:
            filters["allergens"] = [a for a in request.query_params["allergens"].split(",") if a.strip()]
        return output(commerce.search(uid(request), **SearchFilters.model_validate(filters).model_dump(exclude_none=True)))

    async def menu(request):
        filters=dict(request.query_params)
        if "allergens" in filters:
            filters["allergens"]=[a for a in filters["allergens"].split(",") if a.strip()]
        return output(commerce.menu(uid(request), request.path_params["restaurant_id"],**SearchFilters.model_validate(filters).model_dump(exclude_none=True)))

    async def cart(request):
        user = uid(request)
        if request.method == "POST":
            data = CartChange.model_validate(await body(request))
            return output(commerce.change_cart(user, **data.model_dump()))
        return output(commerce.cart(user))

    async def preview(request):
        return output(commerce.preview(uid(request)))

    def user_lock(user):
        locks = app.state.locks
        if len(locks) > 2000:
            for k in [k for k, lk in list(locks.items()) if k != user and not lk.locked()]:
                locks.pop(k, None)
        return locks.setdefault(user, asyncio.Lock())

    async def cart_edit(request):
        auth = token(request)
        user = commerce.auth(auth)
        edit = CartEdit.model_validate(await body(request))
        lock = user_lock(user)
        async with lock:
            return output(await app.state.genie.turn(auth, "", edit=edit))

    async def place(request):
        return output(commerce.place(uid(request), (await body(request)).get("confirmation_id", "")))

    async def order(request):
        user = uid(request)
        oid = request.path_params["order_id"]
        return output(commerce.cancel(user, oid) if request.method == "DELETE" else commerce.track(user, oid))

    async def order_stream(request):
        user, oid = uid(request), request.path_params["order_id"]
        commerce.track(user, oid)
        async def stream():
            last = None
            while not await request.is_disconnected():
                info = commerce.track(user, oid)
                if info.status != last:
                    yield "data: " + info.model_dump_json() + "\n\n"
                    last = info.status
                if last in ("DELIVERED", "CANCELLED"):
                    break
                await asyncio.sleep(2)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    async def chat(request):
        auth = token(request)
        user = commerce.auth(auth)
        payload = await body(request)
        message = str(payload.get("message", "")).strip()
        if not message or len(message)>1500:
            raise Problem("Message must contain 1–1500 characters")
        ctx_arg = _UNSET
        if "context" in payload:
            raw_ctx = payload.get("context")
            if raw_ctx is None:
                ctx_arg = None
            elif isinstance(raw_ctx, dict):
                ctx_arg = raw_ctx
            else:
                raise Problem("Context must be an object or null")
        # Serialize chat turns for the same user, preventing conflicting confirmations and edits.
        lock = user_lock(user)
        async def execute(sink=None):
            async with lock:
                return await app.state.genie.turn(auth, message, sink, context=ctx_arg)
        if "text/event-stream" not in request.headers.get("Accept", ""):
            return output(await execute())
        async def stream():
            queue = asyncio.Queue()
            async def work():
                try:
                    result = await execute(queue.put_nowait)
                    words = re.findall(r"\S+\s*", result["message"])
                    for pos in range(0, len(words), 5):
                        await queue.put({"type":"delta", "text":"".join(words[pos:pos+5])})
                    await queue.put({"type": "done", "result": result})
                except Exception:
                    await queue.put({"type":"error", "message":"Unable to process this request. Check your cart before retrying."})
                finally:
                    await queue.put(None)
            task = asyncio.create_task(work())
            try:
                while (event := await queue.get()) is not None:
                    yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
            finally:
                # Finish a started order transaction even if the browser disconnects.
                await asyncio.shield(task)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control":"no-cache", "X-Accel-Buffering":"no"})

    async def problem_handler(request, exc):
        return JSONResponse({"error": exc.code, "message": str(exc)}, status_code=exc.status)

    async def validation_handler(request, exc):
        if isinstance(exc, ValidationError):
            detail = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', ()))}: {e.get('msg', 'invalid')}" for e in exc.errors()) or "Invalid request payload"
            return JSONResponse({"error":"invalid_request", "message":detail}, status_code=422)
        return JSONResponse({"error":"invalid_request", "message":str(exc)}, status_code=422)

    async def index(request):
        return FileResponse(WEB / "index.html",headers={"Cache-Control":"no-cache"})

    async def health(request):
        return output({"status":"ok", "restaurants":len(commerce.restaurants), "dishes":len(commerce.dishes)})

    async def ready(request):
        from . import turso
        try:
            with commerce.db() as db:
                row = db.execute("SELECT 1").fetchone()
            ok = bool(row and row[0] == 1)
            return JSONResponse({"status": "ready" if ok else "unavailable", "db": "turso" if turso.is_configured() else "sqlite"}, status_code=200 if ok else 503)
        except Exception:
            return JSONResponse({"status": "unavailable", "db": "turso" if turso.is_configured() else "sqlite"}, status_code=503)

    async def agent_status(request):
        uid(request)
        return output(llm_status(use_llm))

    routes = [
        Route("/", index), Mount("/static", StaticFiles(directory=WEB), name="static"),
        Route("/health", health), Route("/ready", ready), Route("/api/eval/token", eval_token, methods=["POST"]),
        Route("/api/auth/signup", signup, methods=["POST"]), Route("/api/auth/login", login, methods=["POST"]),
        Route("/api/profile", profile, methods=["GET","PUT"]), Route("/api/restaurants", restaurants),
        Route("/api/restaurants/{restaurant_id}/menu", menu), Route("/api/cart", cart, methods=["GET","POST"]),
        Route("/api/cart/edit", cart_edit, methods=["POST"]),
        Route("/api/orders/preview", preview, methods=["POST"]), Route("/api/orders/place", place, methods=["POST"]),
        Route("/api/orders/{order_id}/events", order_stream), Route("/api/orders/{order_id}", order, methods=["GET","DELETE"]),
        Route("/api/chat", chat, methods=["POST"]), Route("/api/agent/status", agent_status), Mount("/", mcp_app),
    ]
    routes[-1:-1]=feature_routes(commerce,lambda:app.state.genie,lambda:app.state.locks)
    app = Starlette(routes=routes, lifespan=lifespan,
                    exception_handlers={Problem:problem_handler, ValidationError:validation_handler, ValueError:validation_handler})
    app.state.commerce = commerce
    app.state.mcp = mcp
    app.state.genie = Genie(commerce, app, use_llm)
    app.state.locks = {}
    class SecurityHeaders:
        def __init__(self, inner):
            self.inner = inner

        async def __call__(self, scope, receive, send):
            if scope["type"] != "http":
                return await self.inner(scope, receive, send)
            async def send_with_headers(message):
                if message["type"] == "http.response.start":
                    headers = list(message.get("headers", []))
                    existing = {k.lower() for k, _ in headers}
                    for k, v in (
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    ):
                        if k not in existing:
                            headers.append((k, v))
                    message = {**message, "headers": headers}
                await send(message)
            await self.inner(scope, receive, send_with_headers)

    app.add_middleware(RequestLimits)
    app.add_middleware(SecurityHeaders)
    return app


app = create_app()
