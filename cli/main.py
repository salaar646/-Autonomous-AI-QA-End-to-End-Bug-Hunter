import os
import time
from pathlib import Path

import httpx
import typer
from rich.live import Live
from rich.table import Table
from rich.text import Text

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main():
    """Run QA Sentinel jobs against authorized staging applications."""


@app.command()
def run(
    url: str = typer.Option(...),
    flow: str = typer.Option(...),
    export_playwright: Path | None = None,
    repo: str = "",
    report: str = "none",
    alias: list[str] = typer.Option([]),
    api: str = "http://127.0.0.1:8100",
):
    password = os.getenv("DASHBOARD_PASSWORD") or typer.prompt(
        "Dashboard password", hide_input=True
    )
    try:
        with httpx.Client(base_url=api, timeout=20) as client:
            client.post("/api/login", json={"password": password}).raise_for_status()
            rid = (
                client.post(
                    "/api/runs",
                    json={
                        "url": url,
                        "flow": flow,
                        "repo": repo,
                        "report": report,
                        "aliases": alias,
                    },
                )
                .raise_for_status()
                .json()["id"]
            )
            deadline = time.monotonic() + 360
            with Live() as live:
                while True:
                    job = client.get("/api/runs/" + rid).raise_for_status().json()
                    result = job["result"]
                    table = Table(
                        "Viewport", "Action", "Target", title=f"{rid} · {job['status']}"
                    )
                    for step in result.get("steps", []):
                        table.add_row(step["view"], step["action"], Text(step["name"]))
                    for issue in result.get("issues", []):
                        table.add_row(
                            issue["view"],
                            issue["severity"],
                            Text(issue["kind"] + " " + issue["detail"]),
                        )
                    live.update(table)
                    if job["status"] in ("complete", "failed"):
                        break
                    if time.monotonic() > deadline:
                        raise typer.Exit(2)
                    time.sleep(1)
            if export_playwright and result.get("spec"):
                export_playwright.mkdir(parents=True, exist_ok=True)
                (export_playwright / (rid + ".spec.ts")).write_text(result["spec"])
            for key in ("report", "error", "report_error"):
                if result.get(key):
                    typer.echo(result[key])
            if job["status"] == "failed" or result.get("report_error"):
                raise typer.Exit(2)
            if any(i["severity"] == "Critical" for i in result["issues"]):
                raise typer.Exit(1)
    except httpx.HTTPError as e:
        typer.echo(str(e), err=True)
        if isinstance(e, httpx.HTTPStatusError):
            typer.echo(e.response.text, err=True)
        raise typer.Exit(2) from e
