import json
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal

import jwt
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from redis.asyncio import Redis
from sqlalchemy import delete, insert, select

from app.agents.navigator import origin
from app.core.security import resolve, vault
from app.db import credentials, engine, init, runs
from app.worker import execute

cache = Redis.from_url(os.getenv("REDIS_URL", "redis://localhost/0"))


@asynccontextmanager
async def lifespan(app):
    if (
        len(os.environ["JWT_SECRET"]) < 32
        or len(os.environ["DASHBOARD_PASSWORD"]) < 12
        or len(bytes.fromhex(os.environ["VAULT_KEY"])) != 32
    ):
        raise RuntimeError("Invalid key length")
    await init()
    yield
    await cache.aclose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
async def health():
    await cache.ping()
    async with engine.connect() as db:
        await db.execute(select(1))
    return {"ok": True}


async def limit(request: Request):
    now = time.time()
    login = request.url.path == "/api/login"
    key = f"limit:{login}:{request.client.host}"
    async with cache.pipeline() as p:
        p.zremrangebyscore(key, 0, now - 60).zadd(key, {uuid.uuid4().hex: now}).zcard(
            key
        ).expire(key, 61)
        if (await p.execute())[2] > (10 if login else 240):
            raise HTTPException(429, "Rate limited")
    if (
        request.method != "GET"
        and request.headers.get("content-type", "").split(";")[0] != "application/json"
    ):
        raise HTTPException(415)


async def auth(request: Request, _=Depends(limit)):
    try:
        jwt.decode(
            request.cookies.get("session", ""),
            os.environ["JWT_SECRET"],
            algorithms=["HS256"],
            options={"require": ["exp"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Login required") from None


class Login(BaseModel):
    password: SecretStr


@app.post("/api/login", dependencies=[Depends(limit)])
async def login(body: Login, response: Response):
    if not secrets.compare_digest(
        body.password.get_secret_value().encode(),
        os.environ["DASHBOARD_PASSWORD"].encode(),
    ):
        raise HTTPException(401)
    response.set_cookie(
        "session",
        jwt.encode(
            {"sub": "operator", "exp": int(time.time()) + 28800},
            os.environ["JWT_SECRET"],
            algorithm="HS256",
        ),
        httponly=True,
        samesite="strict",
        secure=os.getenv("COOKIE_SECURE", "true") == "true",
        max_age=28800,
        path="/api",
    )
    return {"ok": True}


class Job(BaseModel):
    url: str = Field(max_length=2048)
    flow: str = Field(min_length=1, max_length=2000)
    aliases: list[str] = Field(default_factory=list, max_length=10)
    repo: str = ""
    report: Literal["none", "pr", "issue"] = "none"


class Credential(BaseModel):
    url: str
    alias: str = Field(pattern="^[A-Z_][A-Z0-9_]{0,63}$")
    value: SecretStr = Field(min_length=1)


async def validate(url):
    try:
        await resolve(url)
    except (ValueError, OSError):
        raise HTTPException(422, "Invalid or restricted URL") from None


@app.post("/api/vault", dependencies=[Depends(auth)])
async def store(body: Credential):
    await validate(body.url)
    if origin(body.url)[0] != "https":
        raise HTTPException(422, "HTTPS required")
    key = json.dumps(origin(body.url))
    async with engine.begin() as db:
        await db.execute(
            delete(credentials).where(
                credentials.c.origin == key, credentials.c.alias == body.alias
            )
        )
        await db.execute(
            insert(credentials).values(
                origin=key,
                alias=body.alias,
                payload=vault(key, body.alias, body.value.get_secret_value()),
            )
        )
    return {"ok": True}


@app.post("/api/runs", dependencies=[Depends(auth)], status_code=202)
async def submit(job: Job):
    await validate(job.url)
    if not job.flow.startswith("offline:") and not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(
            503, "Set OPENAI_API_KEY or use offline:click Start then see Ready"
        )
    if job.report != "none" and (
        job.aliases
        or not os.getenv("GITHUB_TOKEN")
        or not os.getenv("REPORT_REPO")
        or job.repo != "https://github.com/" + os.environ["REPORT_REPO"]
    ):
        raise HTTPException(422, "Reporting unavailable for these settings")
    rid = uuid.uuid4().hex
    async with engine.begin() as db:
        await db.execute(
            insert(runs).values(
                id=rid, status="queued", request=job.model_dump(), result={}
            )
        )
    execute.delay(rid)
    return {"id": rid}


@app.get("/api/runs", dependencies=[Depends(auth)])
async def listing():
    async with engine.connect() as db:
        return [
            dict(r)
            for r in (
                await db.execute(
                    select(runs.c.id, runs.c.created, runs.c.status, runs.c.request)
                    .order_by(runs.c.created.desc())
                    .limit(30)
                )
            ).mappings()
        ]


@app.get("/api/runs/{rid}", dependencies=[Depends(auth)])
async def get_run(rid: str):
    async with engine.connect() as db:
        row = (
            (await db.execute(select(runs).where(runs.c.id == rid))).mappings().first()
        )
    if not row:
        raise HTTPException(404)
    return dict(row)
