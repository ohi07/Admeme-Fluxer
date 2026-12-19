import asyncio, unittest
from unittest.mock import AsyncMock
from community import Community
from database import Database
from gateway import Fluxer, endpoint


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = Database()
        await self.db.open(":memory:")
        self.addAsyncCleanup(self.db.conn.close)
        self.api = AsyncMock()
        self.bot = Community(self.db, self.api)
        self.now = 0
        self.bot.clock = lambda: self.now
        await self.bot.event(
            "GUILD_CREATE",
            dict(
                id="1",
                properties=dict(owner_id="2", afk_channel_id="77"),
                roles=[
                    dict(id=str(i), permissions="0" if i != 6 else "8")
                    for i in (1, 4, 5, 6)
                ],
            ),
        )

    async def msg(self, text, u=2, ch=7, roles=(), **kw):
        self.api.send.reset_mock()
        await self.bot.event(
            "MESSAGE_CREATE",
            dict(
                guild_id="1",
                channel_id=str(ch),
                author=dict(id=str(u)),
                member=dict(roles=roles),
                content=text,
                **kw,
            ),
        )
        if self.api.send.await_count:
            return self.api.send.await_args.args[1]

    async def test_ownership(self):
        await self.msg("!set prefix ?")
        await self.bot.event("GUILD_UPDATE", dict(guild_id="1", owner_id="3"))
        self.assertIn("owner", await self.msg("?set prefix +"))
        self.assertEqual("Saved.", await self.msg("?set prefix +", 3))
        self.assertEqual((await self.db.config(2))["prefix"], "!")

    async def test_warnings(self):
        await self.msg("!set moderator 4")
        await self.msg("!set staff 8")
        self.assertIn("channel", await self.msg("!warnings 9"))
        self.assertIn("Staff only", await self.msg("!warn 9 test", 3, 8))
        self.assertIn("recorded", await self.msg("!warn 9 test", 3, 8, ["4"]))
        self.assertIn("test", await self.msg("!warnings 9", 2, 8))
        self.assertFalse(await self.db.history(2, 9, 1))

    async def test_cooldown(self):
        await asyncio.gather(*(self.msg("hello") for _ in range(10)))
        self.assertIn((await self.db.get(1, 2))["text"], range(15, 26))
        self.assertIn("Rank #1", await self.msg("!rank"))
        self.assertIn("<@2>", await self.msg("!leaderboard text"))
        self.assertIn("Invalid", await self.msg("!leaderboard bad"))

    async def test_rewards(self):
        await self.msg("!reward 2 4")
        await self.msg("!reward 5 5")
        await self.db.score(1, 3, "text", 2500)
        await self.msg("!claim", 3)
        self.assertEqual(self.api.request.await_count, 2)
        await self.bot.event(
            "GUILD_ROLE_UPDATE", dict(guild_id="1", role=dict(id="4", permissions="8"))
        )
        await self.msg("!claim", 3)
        self.assertEqual(self.api.request.await_count, 3)

    async def test_no_privileged_roles(self):
        for rid in [1, 6, 99]:
            await self.msg(f"!reward 2 {rid}")
        await self.msg("!set moderator 4")
        await self.msg("!reward 2 4")
        self.assertFalse((await self.db.config(1))["rewards"])

    async def test_voice(self):
        async def join(uid, ch="8", **flags):
            await self.bot.event(
                "VOICE_STATE_UPDATE",
                dict(
                    guild_id="1",
                    user_id=uid,
                    member=dict(user=dict(id=uid)),
                    channel_id=ch,
                    **flags,
                ),
            )

        await join("3")
        self.now = 60
        await join("4")
        self.now = 120
        await join("3", self_mute=True)
        self.now = 180
        await join("3", "77")
        self.now = 240
        await join("3", None)
        s = await self.db.get(1, 3)
        self.assertEqual((s["seconds"], s["voice"]), (120, 10))
        self.assertEqual((await self.db.get(1, 4))["voice"], 10)

    async def test_ignore(self):
        await self.msg("hello", webhook_id="7")
        await self.bot.event("MESSAGE_CREATE", dict(author={"id": "2"}, content="dm"))
        self.assertFalse(await self.db.board(1, "total", 1))

    def test_secure_urls(self):
        for url in ("http://example.com", "https://a@b", "https://x?url=y"):
            self.assertRaises(ValueError, endpoint, url, "https")

    async def test_protocol(self):
        from unittest.mock import MagicMock
        import aiohttp

        http = MagicMock()
        http.get.return_value.__aenter__.return_value = AsyncMock(
            status=200,
            json=AsyncMock(
                return_value={
                    "endpoints": {
                        "api_public": "https://example.org/api",
                        "gateway": "wss://example.org/ws",
                    }
                }
            ),
        )
        client = Fluxer(http, "dummy")
        await client.discover("https://example.org")
        http.request.return_value.__aenter__.return_value = MagicMock(status=200)
        await client.send(7, "@everyone")
        args = http.request.call_args
        self.assertEqual(args.args[1], "https://example.org/api/v1/channels/7/messages")
        self.assertEqual(args.kwargs["headers"]["Authorization"], "Bot dummy")
        self.assertEqual(args.kwargs["json"]["allowed_mentions"], {})
        ws = MagicMock(close_code=1000)
        ws.receive_json = AsyncMock(
            return_value={"op": 10, "d": {"heartbeat_interval": 30000}}
        )
        ws.send_json = AsyncMock()
        ws.__aiter__.return_value = [
            MagicMock(type=aiohttp.WSMsgType.TEXT, json=lambda: {"op": 1})
        ]
        http.ws_connect.return_value.__aenter__.return_value = ws
        await client.connect(AsyncMock())
        self.assertEqual(ws.send_json.await_args_list[0].args[0]["d"]["token"], "dummy")
        self.assertEqual(ws.send_json.await_args.args[0]["op"], 1)
