import asyncio
import ipaddress
import os
import socket
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def permitted(address):
    ip = ipaddress.ip_address(address)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.is_loopback:
        return os.getenv("ALLOW_LOCALHOST_TESTING") == "true"
    if ip.version == 6 and ip not in ipaddress.ip_network("2000::/3"):
        return False
    return ip.is_global and not ip.is_multicast and not getattr(ip, "sixtofour", None)


async def resolve(url):
    dest = urlsplit(url)
    if (
        dest.scheme not in ("http", "https")
        or not dest.hostname
        or dest.username is not None
        or "%" in dest.hostname
        or "\\" in url
    ):
        raise ValueError("Only HTTP(S) targets without credentials are accepted")
    port = dest.port or (443 if dest.scheme == "https" else 80)
    if os.getenv("DEV_NO_SANDBOX") == "true" and (
        dest.hostname not in ("127.0.0.1", "localhost")
        or port != int(os.getenv("DEMO_PORT", "3100"))
    ):
        raise ValueError("Unsandboxed development is restricted to the local demo")
    answers = await asyncio.get_running_loop().getaddrinfo(
        dest.hostname, port, type=socket.SOCK_STREAM
    )
    if not answers or any(not permitted(item[4][0]) for item in answers):
        raise ValueError("Restricted destination")
    return answers[0][4][0], port


async def relay(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


async def tunnel(reader, writer):
    # Resolve every connection once. Dial the validated numeric address to pin DNS.
    upstream = None
    jobs = []
    try:
        async with asyncio.timeout(90):
            headers = await reader.readuntil(b"\r\n\r\n")
            first, *rest = headers.split(b"\r\n")
            method, target, version = first.decode("ascii").split()
            connect = method == "CONNECT"
            url = "https://" + target if connect else target
            ip, port = await resolve(url)
            source, upstream = await asyncio.open_connection(ip, port)
            if connect:
                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            else:
                dest = urlsplit(url)
                path = (dest.path or "/") + ("?" + dest.query if dest.query else "")
                keep = [
                    h
                    for h in rest
                    if h
                    and h.lower().split(b":")[0]
                    not in (b"connection", b"proxy-connection", b"host")
                ]
                upstream.write(
                    b"\r\n".join(
                        [
                            f"{method} {path} {version}".encode(),
                            f"Host: {dest.netloc}".encode(),
                            *keep,
                            b"Connection: close",
                            b"",
                            b"",
                        ]
                    )
                )
            jobs = [
                asyncio.create_task(relay(reader, upstream)),
                asyncio.create_task(relay(source, writer)),
            ]
            await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
    except (
        OSError,
        ValueError,
        asyncio.IncompleteReadError,
        asyncio.LimitOverrunError,
    ):
        if not writer.is_closing():
            writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
    finally:
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        if upstream:
            upstream.close()
        writer.close()


@asynccontextmanager
async def proxy():
    server = await asyncio.start_server(tunnel, "127.0.0.1", 0)
    async with server:
        yield f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"


def vault(origin, label, data, decrypt=False):
    cipher = AESGCM(bytes.fromhex(os.environ["VAULT_KEY"]))
    aad = f"{origin}\0{label}".encode()
    if decrypt:
        return cipher.decrypt(data[:12], data[12:], aad).decode()
    nonce = os.urandom(12)
    return nonce + cipher.encrypt(nonce, data.encode(), aad)
