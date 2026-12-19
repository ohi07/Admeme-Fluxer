"""Fluxer v1 HTTP and WebSocket transport for a single instance."""

import asyncio, logging, sys
from urllib.parse import urlsplit
import aiohttp


def endpoint(url, scheme):
    parts = urlsplit(url)
    if (
        parts.scheme != scheme
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ValueError("Expected a trusted " + scheme + " endpoint")
    return url.rstrip("/")


class Fluxer:
    def __init__(self, http, token):
        self.http = http
        self.token = token

    async def discover(self, origin):
        url = endpoint(origin, "https") + "/.well-known/fluxer"
        async with self.http.get(url, allow_redirects=False) as r:
            if r.status != 200:
                raise RuntimeError("Instance discovery failed")
            endpoints = (await r.json())["endpoints"]
        self.api = endpoint(endpoints["api_public"], "https") + "/v1"
        self.ws = endpoint(endpoints["gateway"], "wss")

    async def request(self, method, path, *, result=False, **kw):
        for attempt in range(3):
            async with self.http.request(
                method,
                self.api + path,
                headers={"Authorization": "Bot " + self.token},
                allow_redirects=False,
                **kw,
            ) as r:
                if r.status == 429 and attempt < 2:
                    wait = float(r.headers.get("Retry-After", "2"))
                    if wait <= 15:
                        await asyncio.sleep(max(0.2, wait))
                        continue
                if not 200 <= r.status < 300:
                    raise RuntimeError(f"Fluxer HTTP {r.status}")
                if result or method == "GET":
                    return await r.json()
                return

    async def send(self, ch, text):
        await self.request(
            "POST",
            f"/channels/{int(ch)}/messages",
            json={"content": text[:1900], "allowed_mentions": {}},
        )

    async def connect(self, dispatch):
        async with self.http.ws_connect(
            self.ws, params={"v": "1", "encoding": "json"}, max_msg_size=16 * 1024**2
        ) as ws:
            hello = await asyncio.wait_for(ws.receive_json(), 20)
            if hello["op"] != 10:
                raise RuntimeError("Missing Hello")
            interval = hello["d"]["heartbeat_interval"] / 1000
            seq = None
            ack = True
            queue = asyncio.Queue(maxsize=1024)

            async def heartbeat():
                nonlocal ack
                while True:
                    await asyncio.sleep(interval)
                    if not ack:
                        raise ConnectionError("Missed heartbeat")
                    ack = False
                    await ws.send_json({"op": 1, "d": seq})

            async def consume():
                nonlocal seq
                while True:
                    packet = await queue.get()
                    try:
                        await dispatch(packet["t"], packet["d"])
                    except Exception:
                        logging.exception("Event failed: %s", packet["t"])
                    seq = packet.get("s", seq)

            async def read():
                nonlocal ack
                async for msg in ws:
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        break
                    packet = msg.json()
                    op = packet["op"]
                    if op == 0:
                        queue.put_nowait(packet)
                    elif op == 11:
                        ack = True
                    elif op == 1:
                        await ws.send_json({"op": 1, "d": seq})
                    elif op in (7, 9):
                        return
                if ws.close_code in (4004, 4011, 4012):
                    raise PermissionError(f"Gateway rejected session: {ws.close_code}")

            await ws.send_json(
                {
                    "op": 2,
                    "d": {
                        "token": self.token,
                        "properties": {
                            "os": sys.platform,
                            "browser": "Admeme",
                            "device": "server",
                        },
                    },
                }
            )
            jobs = [asyncio.create_task(fn()) for fn in (read, heartbeat, consume)]
            try:
                done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
                for job in done:
                    job.result()
            finally:
                for job in jobs:
                    job.cancel()
                await asyncio.gather(*jobs, return_exceptions=True)
