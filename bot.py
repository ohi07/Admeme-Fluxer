import asyncio, logging, os, time
import aiohttp
from dotenv import load_dotenv
from gateway import Fluxer
from database import Database
from community import Community


async def main():
    load_dotenv()
    token = os.getenv("FLUXER_TOKEN", "").strip()
    if not token or token.startswith("Bot "):
        raise SystemExit("Set FLUXER_TOKEN to a raw bot token in .env")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as http:
        api = Fluxer(http, token)
        await api.discover(os.environ["FLUXER_INSTANCE"])
        db = Database()
        await db.open(os.getenv("DATABASE", "data/fluxer.db"))
        delay = 2
        try:
            while True:
                app = Community(db, api)
                tick = asyncio.create_task(app.tick())
                start = time.monotonic()
                try:
                    await api.connect(app.event)
                except PermissionError:
                    raise
                except Exception:
                    logging.exception("Gateway disconnected")
                finally:
                    tick.cancel()
                    await asyncio.gather(tick, return_exceptions=True)
                if time.monotonic() - start > 60:
                    delay = 2
                await asyncio.sleep(delay)
                delay = min(60, delay * 2)
        finally:
            await db.conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
