import base64
import json
import os

import httpx


def har(network):
    entries = []
    for n in network:
        common = {
            "headers": [],
            "headersSize": -1,
            "bodySize": -1,
            "httpVersion": "unknown",
            "cookies": [],
        }
        entries.append(
            {
                "startedDateTime": n["started"],
                "time": n["ms"],
                "request": dict(
                    **common, method=n["method"], url=n["url"], queryString=[]
                ),
                "response": dict(
                    **common,
                    status=n["status"],
                    statusText="",
                    redirectURL="",
                    content={"size": 0, "mimeType": "application/octet-stream"},
                ),
                "cache": {},
                "timings": {"send": 0, "wait": n["ms"], "receive": 0},
            }
        )
    return {
        "log": {
            "version": "1.2",
            "creator": {"name": "QA Sentinel", "version": "1"},
            "entries": entries,
        }
    }


async def report(rid, req, result):
    repo = os.environ["REPORT_REPO"]
    if req["repo"] != "https://github.com/" + repo:
        raise ValueError("Unapproved repository")
    title = f"QA Sentinel · {len(result['issues'])} findings · {rid[:8]}"
    branch = "qa-sentinel/" + rid
    folder = "qa-artifacts/" + rid
    async with httpx.AsyncClient(
        base_url=f"https://api.github.com/repos/{repo}/",
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]},
        timeout=30,
    ) as client:

        async def api(path, payload=None, method="POST"):
            response = await (
                client.request(method, path, json=payload)
                if payload
                else client.get(path)
            )
            response.raise_for_status()
            return response.json()

        base = (await api(""))["default_branch"]
        sha = (await api("git/ref/heads/" + base))["object"]["sha"]
        await api("git/refs", {"ref": "refs/heads/" + branch, "sha": sha})

        async def put(path, data):
            await api(
                "contents/" + path,
                {
                    "message": title,
                    "branch": branch,
                    "content": base64.b64encode(data).decode(),
                },
                "PUT",
            )
            return req["repo"] + "/blob/" + branch + "/" + path

        log = await put(
            folder + "/network.har", json.dumps(har(result["network"])).encode()
        )
        body = [
            f"Target: {req['url']}",
            f"Flow: {req['flow']}",
            f"[Network HAR]({log})",
            "## Findings",
        ]
        body.extend(
            f"- **{i['severity']}** {i['view']} {i['kind']} — {i['detail']}"
            for i in result["issues"]
        )
        if result["spec"]:
            spec = await put(f"tests/e2e/{rid}.spec.ts", result["spec"].encode())
            body.append(f"[Playwright test]({spec})")
        body.append("## Reproduction")
        for index, s in enumerate(result["steps"]):
            link = await put(f"{folder}/{index}.jpg", base64.b64decode(s["image"]))
            body.append(
                f"{index + 1}. {s['view']} {s['action']} {s['name']} [screenshot]({link})"
            )
        payload = {"title": title, "body": "\n\n".join(body).replace("@", "＠")[:64000]}
        if req["report"] == "pr":
            return (await api("pulls", dict(**payload, base=base, head=branch)))[
                "html_url"
            ]
        return (await api("issues", payload))["html_url"]
