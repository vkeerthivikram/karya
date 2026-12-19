"""Local, query-counting server shared by the disposable browser fixtures."""

import os
import sys
import time

import httpx


def wait_for_fixture(api, server):
    # Never post setup credentials to a different run on the same port.
    for _ in range(100):
        if server.poll() is not None:
            raise RuntimeError("The browser fixture stopped before startup")
        try:
            response = api.get("/api/config").raise_for_status()
        except httpx.ConnectError:
            time.sleep(0.15)
            continue
        if response.headers.get("x-fixture-pid") != str(server.pid):
            raise RuntimeError(f"Another process is using {api.base_url}")
        if not response.json().get("workstation"):
            raise RuntimeError("Expected a local workstation")
        return
    raise TimeoutError(f"Browser fixture did not start at {api.base_url}")


def serve(port):
    import contextvars

    import uvicorn
    from sqlalchemy import event

    import workstation
    from models import engine

    counter = contextvars.ContextVar("queries", default=None)

    @event.listens_for(engine, "before_cursor_execute")
    def record(*args):
        queries = counter.get()
        if queries is not None:
            queries.append(1)

    @workstation.app.middleware("http")
    async def count(request, call_next):
        queries = []
        counter.set(queries)
        response = await call_next(request)
        response.headers["X-Queries"] = str(len(queries))
        if request.scope["path"] == "/api/config":
            response.headers["X-Fixture-Pid"] = str(os.getpid())
        return response

    uvicorn.run(
        workstation.app,
        host="127.0.0.1",
        port=port,
        access_log=False,
        log_level="warning",
        timeout_graceful_shutdown=30,
    )


if __name__ == "__main__":
    serve(int(sys.argv[1]))
