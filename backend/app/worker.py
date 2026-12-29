import asyncio
import json
import os

from celery import Celery
from sqlalchemy import select, update

from app.agents.navigator import origin, run
from app.core.security import vault
from app.db import credentials, engine, runs
from app.services.github_reporter import report

queue = Celery("sentinel", broker=os.getenv("REDIS_URL", "redis://localhost/0"))
queue.conf.update(
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
)


async def process(rid):
    async with engine.begin() as db:
        req = (
            await db.execute(select(runs.c.request).where(runs.c.id == rid))
        ).scalar_one()
    secrets = {}
    latest = {}

    async def save(result, status="running"):
        nonlocal latest
        latest = result

        def clean(x):
            if isinstance(x, str):
                for v in secrets.values():
                    x = x.replace(v, "[redacted]")
            elif isinstance(x, list):
                return [clean(i) for i in x]
            elif isinstance(x, dict):
                return {k: clean(v) if k != "image" else "" for k, v in x.items()}
            return x

        async with engine.begin() as db:
            await db.execute(
                update(runs)
                .where(runs.c.id == rid)
                .values(status=status, result=clean(result) if secrets else result)
            )

    try:
        await save({})
        key = json.dumps(origin(req["url"]))
        async with engine.connect() as db:
            for alias in req["aliases"]:
                data = (
                    await db.execute(
                        select(credentials.c.payload).where(
                            credentials.c.origin == key, credentials.c.alias == alias
                        )
                    )
                ).scalar_one()
                secrets[alias] = vault(key, alias, data, True)
        result = await asyncio.wait_for(
            run(req["url"], req["flow"], secrets, save), 300
        )
        if req["report"] != "none":
            try:
                result["report"] = await report(rid, req, result)
            except Exception as e:
                result["report_error"] = type(e).__name__
        await save(result, "complete")
    except Exception as e:
        await save(dict(latest, error=type(e).__name__), "failed")


@queue.task
def execute(rid):
    asyncio.run(process(rid))
