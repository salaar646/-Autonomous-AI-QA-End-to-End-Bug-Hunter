import asyncio
import os
import socket

import httpx
import pytest
from app.agents.bug_detector import classify
from app.agents.navigator import Action, prune, vision
from app.core.security import permitted, proxy, resolve, vault
from app.services.codegen import generate
from app.services.github_reporter import har, report
from cryptography.exceptions import InvalidTag


@pytest.fixture(autouse=True)
def normal(monkeypatch):
    monkeypatch.delenv("DEV_NO_SANDBOX", raising=False)
    monkeypatch.delenv("ALLOW_LOCALHOST_TESTING", raising=False)


@pytest.mark.parametrize(
    "ip",
    [
        "0.0.0.0",
        "127.0.0.1",
        "10.1.1.1",
        "172.31.1.1",
        "192.168.9.9",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "::ffff:127.0.0.1",
        "fe80::1",
        "fc00::1",
        "224.0.0.1",
        "64:ff9b::a00:1",
    ],
)
def test_private(ip):
    assert not permitted(ip)
    assert permitted("1.1.1.1")


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://2130706433",
        "http://127.1",
        "http://user@1.1.1.1",
        "http://[::1]",
        "http://0x7f000001",
        "javascript:alert(1)",
    ],
)
async def test_reject(url):
    with pytest.raises(ValueError):
        await resolve(url)


async def test_mixed_dns(monkeypatch):
    async def lookup(*a, **kw):
        return [(socket.AF_INET, 1, 0, "", (ip, 80)) for ip in ("1.1.1.1", "10.0.0.1")]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", lookup)
    with pytest.raises(ValueError):
        await resolve("https://staging.example")


async def test_redirect_rechecked(monkeypatch):
    monkeypatch.setenv("ALLOW_LOCALHOST_TESTING", "true")

    async def redirect(r, w):
        await r.readuntil(b"\r\n\r\n")
        w.write(
            b"HTTP/1.1 302 Found\r\nLocation: http://192.168.1.1/\r\nContent-Length: 0\r\n\r\n"
        )
        await w.drain()
        w.close()

    server = await asyncio.start_server(redirect, "127.0.0.1", 0)
    async with (
        server,
        proxy() as addr,
        httpx.AsyncClient(proxy=addr, follow_redirects=True) as c,
    ):
        res = await c.get(f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}")
        assert res.status_code == 403 and res.history[0].status_code == 302


def test_vault(monkeypatch):
    monkeypatch.setenv("VAULT_KEY", os.urandom(32).hex())
    encrypted = vault("a", "PASS", "private")
    assert vault("a", "PASS", encrypted, True) == "private"
    assert b"private" not in encrypted
    with pytest.raises(InvalidTag):
        vault("b", "PASS", encrypted, True)


def test_prune():
    assert prune('- generic:\n  - button "Go"\n- group:') == '- button "Go"'
    assert len(prune("word\n" * 9000)) == 5000


@pytest.mark.parametrize(
    "code,ms,levels",
    [
        (200, 3000, []),
        (204, 3001, ["Medium"]),
        (404, 50, ["High"]),
        (503, 3050, ["Critical", "Medium"]),
    ],
)
def test_classification(code, ms, levels):
    assert [s for s, _ in classify(code, ms)] == levels


def test_codegen():
    spec = generate(
        "https://example.org",
        {
            "390x844": [
                Action(action="fill", name='A"B', secret="USER", value="hidden"),
                Action(action="select", testid="region", value="CA"),
                Action(action="assert_visible", role="heading", name="Ready"),
            ]
        },
    )
    assert 'getByLabel("A\\"B"' in spec and "hidden" not in spec
    assert (
        'process.env["USER"]' in spec
        and "selectOption" in spec
        and "toBeVisible" in spec
    )


async def test_mocked_vision(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline")

    async def post(self, url, **kw):
        message = kw["json"]["messages"][1]["content"]
        assert "tree" in message[0]["text"] and message[1]["image_url"]["url"].endswith(
            "encoded"
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"action":"click","name":"Go","role":"button"}'
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert (await vision({"tree": "Go"}, "encoded")).name == "Go"


@pytest.mark.parametrize("mode", ["issue", "pr"])
async def test_github(monkeypatch, mode):
    monkeypatch.setenv("REPORT_REPO", "company/app")
    monkeypatch.setenv("GITHUB_TOKEN", "offline")
    paths = []

    async def request(self, method, url, **kw):
        paths.append(url)
        return httpx.Response(
            200,
            request=httpx.Request(method, "https://example.org"),
            json={
                "default_branch": "main",
                "object": {"sha": "abc"},
                "html_url": "created",
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    req = {
        "repo": "https://github.com/company/app",
        "report": mode,
        "url": "https://example.org",
        "flow": "test",
    }
    result = {
        "issues": [],
        "steps": [
            {"view": "390x844", "image": "YQ==", "action": "click", "name": "Start"}
        ],
        "network": [],
        "spec": "test",
    }
    assert await report("run", req, result) == "created"
    assert paths[-1] == ("pulls" if mode == "pr" else "issues")
    assert any(p.endswith(".har") for p in paths) and any(
        p.endswith(".spec.ts") for p in paths
    )
    assert har([])["log"]["version"] == "1.2"


async def test_unsandboxed_mode_is_local_only(monkeypatch):
    monkeypatch.setenv("DEV_NO_SANDBOX", "true")
    monkeypatch.setenv("ALLOW_LOCALHOST_TESTING", "true")
    assert await resolve("http://127.0.0.1:3100") == ("127.0.0.1", 3100)
    for url in ("https://1.1.1.1", "http://127.0.0.1:8100", "http://169.254.169.254"):
        with pytest.raises(ValueError):
            await resolve(url)
