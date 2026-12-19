"""Exercise the HTTP middleware without hosted accounts or network calls."""

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.testclient import TestClient


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    import main

    # Exercise the registered dependency even alongside tests using an override.
    monkeypatch.delitem(main.app.dependency_overrides, main.identity, raising=False)
    return main


def test_local_auth_dispatch_and_hosted_default(api, monkeypatch):
    def hosted(request, s, local):
        assert local is False
        raise HTTPException(401, "Session expired")

    monkeypatch.setattr(api, "session_user", hosted)
    with TestClient(api.app, headers={"X-Karya": "1"}) as client:
        assert client.get("/api/config").json()["workstation"] is False
        denied = client.post("/api/renew", json={})
        assert denied.status_code == 401
        assert denied.headers["cache-control"] == "private, no-store"
        assert denied.headers["server-timing"].startswith("app;dur=")

        monkeypatch.setattr(
            api.app.state, "local_identity", lambda request, s: object()
        )
        assert client.get("/api/config").json()["workstation"] is True
        assert client.post("/api/session", json={}).status_code == 404
        assert client.post("/api/renew", json={}).status_code == 200


def test_cancelled_request_releases_session_off_the_event_loop(api, monkeypatch):
    import threading
    import anyio
    import httpx
    from fastapi import Depends

    async def exercise():
        event_thread = threading.get_ident()
        closed = []
        started = anyio.Event()

        class Session:
            def close(self):
                closed.append(threading.get_ident())

        monkeypatch.setattr(api, "Session", Session)
        app = FastAPI()

        @app.get("/waiting")
        async def waiting(s=Depends(api.db)):
            assert isinstance(s, Session)
            started.set()
            await anyio.sleep_forever()

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://fixture"
        ) as client:
            with anyio.fail_after(5):
                async with anyio.create_task_group() as tasks:
                    tasks.start_soon(client.get, "/waiting")
                    await started.wait()
                    tasks.cancel_scope.cancel()
        assert len(closed) == 1 and closed[0] != event_thread

    anyio.run(exercise)


def test_header_rules_for_assets_uploads_and_streaming_refresh(api):
    app = FastAPI()
    app.add_middleware(api.headers)

    @app.get("/api/stream")
    def stream(request: Request):
        request.state.refresh_cookie = True
        response = StreamingResponse(iter([b"first", b"second"]))
        response.set_cookie("other", "untouched")
        return response

    @app.get("/assets/{status}")
    def asset(status: int):
        return Response(status_code=status)

    @app.patch("/api/tasks/1")
    @app.post("/api/do/comment")
    async def upload(request: Request):
        return len(await request.body())

    with TestClient(app, base_url="https://testserver") as client:
        client.cookies.set(api.COOKIE, "renew-me")
        result = client.get("/api/stream")
        assert result.content == b"firstsecond"
        assert result.cookies["other"] == "untouched"
        assert result.cookies[api.COOKIE] == "renew-me"
        session = result.headers.get_list("set-cookie")[1]
        for flag in ("Secure", "HttpOnly", "SameSite=strict", "Path=/api"):
            assert flag in session
        assert result.headers["x-content-type-options"] == "nosniff"
        assert result.headers["referrer-policy"] == "no-referrer"
        assert result.headers["x-frame-options"] == "DENY"
        for status in (200, 304):
            asset_response = client.get(f"/assets/{status}")
            assert "immutable" in asset_response.headers["cache-control"]
        assert client.get("/assets/404").headers["cache-control"] == "private, no-store"
        data = b"x" * 32769
        assert client.patch("/api/tasks/1", content=data).status_code == 413
        assert client.post("/api/do/comment", content=data).json() == len(data)
