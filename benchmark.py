"""Reproduce the README measurements against the local HTML fixture."""

import asyncio
import json
import os
import subprocess
from pathlib import Path

from app.agents.navigator import prune
from playwright.async_api import async_playwright


async def measure():
    html = Path("demo/index.html").read_text()
    async with async_playwright() as pw:
        b = await pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        p = await b.new_page()
        await p.set_content(html)
        for label in ("initial", "after click"):
            tree = prune(await p.locator("body").aria_snapshot())
            raw = await p.content()
            counts = subprocess.check_output(
                [
                    "node",
                    "-e",
                    """
const enc=require('js-tiktoken').getEncoding('o200k_base')
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(t=>enc.encode(t).length)))
""",
                ],
                cwd="frontend",
                input=json.dumps([raw, tree]),
                text=True,
            )
            a, budget = json.loads(counts)
            print(label, a, budget, round(100 * (1 - budget / a), 1))
            if label == "initial":
                await p.get_by_role("button").click()
        await b.close()


if __name__ == "__main__":
    asyncio.run(measure())
