import asyncio, json, time
from functools import wraps
from pathlib import Path
import aiosqlite

DEFAULT = dict(
    prefix="!",
    moderator=None,
    staff=None,
    log=None,
    log_protected=[],
    minimum=15,
    maximum=25,
    cooldown=60,
    voice_xp=10,
    interval=60,
    company=True,
    rewards={},
)


def serial(fn):
    # One process owns the database. Serialize read-modify-write operations.
    @wraps(fn)
    async def run(self, *args, **kwargs):
        async with self.lock:
            return await fn(self, *args, **kwargs)

    return run


class Database:
    async def open(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = asyncio.Lock()
        self.conn = await aiosqlite.connect(path, isolation_level=None)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS settings(g INTEGER PRIMARY KEY,data TEXT);
        CREATE TABLE IF NOT EXISTS warnings(id INTEGER PRIMARY KEY,g INTEGER,u INTEGER,actor INTEGER,reason TEXT,at INTEGER);
        CREATE INDEX IF NOT EXISTS history ON warnings(g,u,id);
        CREATE TABLE IF NOT EXISTS stats(g INTEGER,u INTEGER,text INTEGER DEFAULT 0,voice INTEGER DEFAULT 0,seconds REAL DEFAULT 0,credit REAL DEFAULT 0,last REAL DEFAULT 0,PRIMARY KEY(g,u));
        """)

    async def rows(self, sql, *args):
        return await self.conn.execute_fetchall(sql, args)

    async def config(self, g):
        r = await self.rows("SELECT data FROM settings WHERE g=?", g)
        return json.loads(json.dumps(DEFAULT)) | (json.loads(r[0][0]) if r else {})

    @serial
    async def update(self, g, change):
        c = await self.config(g)
        change(c)
        if c["minimum"] > c["maximum"]:
            raise ValueError("Minimum exceeds maximum.")
        await self.conn.execute(
            "INSERT OR REPLACE INTO settings VALUES(?,?)", (g, json.dumps(c))
        )

    async def warn(self, g, u, actor, reason):
        await self.conn.execute(
            "INSERT INTO warnings(g,u,actor,reason,at) VALUES(?,?,?,?,?)",
            (g, u, actor, reason, int(time.time())),
        )

    async def history(self, g, u, page):
        return await self.rows(
            "SELECT * FROM warnings WHERE g=? AND u=? ORDER BY id DESC LIMIT 5 OFFSET ?",
            g,
            u,
            5 * (page - 1),
        )

    async def get(self, g, u):
        r = await self.rows("SELECT * FROM stats WHERE g=? AND u=?", g, u)
        return dict(r[0]) if r else dict(text=0, voice=0, seconds=0, credit=0, last=0)

    @serial
    async def score(self, g, u, kind, amount, c=None, mode="add", now=None):
        s = await self.get(g, u)
        old = s["text"] + s["voice"]
        if kind == "seconds":
            s["seconds"] += amount
            if c:
                ticks, s["credit"] = divmod(s["credit"] + amount, c["interval"])
                s["voice"] += int(ticks) * c["voice_xp"]
        else:
            if c:
                now = time.time() if now is None else now
                if now - s["last"] < c["cooldown"]:
                    return None
                s["last"] = now
            s[kind] = max(
                0,
                (
                    amount
                    if mode == "set"
                    else s[kind] + (-amount if mode == "remove" else amount)
                ),
            )
        await self.conn.execute(
            "INSERT OR REPLACE INTO stats VALUES(?,?,?,?,?,?,?)",
            (g, u, s["text"], s["voice"], s["seconds"], s["credit"], s["last"]),
        )
        return old, s["text"] + s["voice"]

    async def board(self, g, kind, page):
        col = {"total": "text+voice", "text": "text", "voice": "voice"}[kind]
        return await self.rows(
            f"SELECT u,{col} AS xp FROM stats WHERE g=? AND {col}>0 ORDER BY xp DESC,u LIMIT 10 OFFSET ?",
            g,
            (page - 1) * 10,
        )

    async def rank(self, g, total, u):
        return (
            1
            + (
                await self.rows(
                    "SELECT count(*) FROM stats WHERE g=? AND (text+voice>? OR (text+voice=? AND u<?))",
                    g,
                    total,
                    total,
                    u,
                )
            )[0][0]
        )
