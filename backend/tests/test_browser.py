import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from app.agents.navigator import Action, run


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("ALLOW_LOCALHOST_TESTING", "true")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"""<button data-testid="go" onclick="document.querySelector('h1').hidden=false">Start</button><h1 hidden>Ready</h1><div style="width:600px;height:1px"></div>"""
            )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    monkeypatch.setenv("DEMO_PORT", str(server.server_port))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


async def test_agent(site):
    async def save(result):
        pass

    async def plan(state, image):
        assert image and "Start" in state["tree"] and "go" in state["dom"]
        return [
            Action(action="click", role="button", name="Start"),
            Action(action="assert_visible", role="heading", name="Ready"),
            Action(action="done"),
        ][len(state["history"])]

    r = await run(site, "test", {}, save, plan)
    assert len(r["steps"]) == 4 and all(s["passed"] for s in r["steps"]), r["issues"]
    assert "getByTestId" in r["spec"]
    assert [i["view"] for i in r["issues"] if i["kind"] == "Horizontal overflow"] == [
        "390x844"
    ]
    assert r["network"][0]["status"] == 200


async def test_failed_assertion(site):
    async def save(result):
        pass

    r = await run(site, "offline:see Missing", {}, save)
    assert not r["spec"]
    assert sum(i["severity"] == "Critical" for i in r["issues"]) == 2
