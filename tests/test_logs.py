from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from community import Community
from database import Database
from staff import overwrite, VIEW, READ, SEND


class Logs(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = Database()
        await self.db.open(":memory:")
        self.addAsyncCleanup(self.db.conn.close)
        self.api = AsyncMock()
        self.bot = Community(self.db, self.api)
        self.api.request.side_effect = self.request
        self.channels = {
            8: dict(
                id="8",
                guild_id="1",
                type=0,
                name="staff",
                permission_overwrites=[
                    overwrite(1, deny=VIEW),
                    overwrite(4, allow=32, deny=SEND),
                ],
            )
        }
        self.roles = [
            dict(id=str(i), name=name, permissions="0")
            for i, name in [
                (1, "everyone"),
                (4, "Team"),
                (5, "Custom"),
                (6, "Intermediate"),
            ]
        ]
        await self.bot.event("READY", dict(user=dict(id="70")))
        await self.bot.event(
            "GUILD_CREATE", dict(id="1", properties={"owner_id": "2"}, roles=self.roles)
        )

    async def request(self, method, path, **kw):
        if path == "/guilds/1/channels":
            if method == "GET":
                return list(self.channels.values())
            self.channels[9] = dict(kw["json"], id="9", guild_id="1")
            return self.channels[9]
        if path == "/guilds/1/roles":
            self.assertEqual(kw["json"]["permissions"], "0")
            role = dict(kw["json"], id=str(len(self.roles) + 100))
            self.roles.append(role)
            return role
        if method == "GET" and path.startswith("/channels/"):
            return self.channels[int(path.split("/")[2])]
        if method == "PUT" and path.startswith("/channels/"):
            _, _, ch, _, rid = path.split("/")
            rules = self.channels[int(ch)]["permission_overwrites"]
            rules[:] = [o for o in rules if o["id"] != rid] + [
                dict(id=rid, **kw["json"])
            ]
            return
        raise AssertionError((method, path))

    async def msg(self, text, uid=2):
        self.api.send.reset_mock()
        await self.bot.event(
            "MESSAGE_CREATE",
            dict(guild_id="1", channel_id="7", author={"id": str(uid)}, content=text),
        )
        return self.api.send.await_args.args[1]

    async def test_create(self):
        self.assertIn("owner", await self.msg("!log create team", 3))
        self.assertNotIn(9, self.channels)
        await self.msg("!log create team new Staff Logs")
        self.assertEqual(self.roles[-1]["name"], "Staff Logs")
        rules = self.channels[9]["permission_overwrites"]
        self.assertEqual(
            rules,
            [
                overwrite(1, deny=VIEW),
                overwrite(70, READ | SEND, kind=1),
                overwrite(104, READ),
            ],
        )
        self.assertEqual((await self.db.config(1))["log"], 9)
        self.assertIsNone((await self.db.config(2))["log"])
        self.assertIn("exists", await self.msg("!log create team"))
        await self.msg("!log off")
        self.assertIsNone((await self.db.config(1))["log"])

    async def test_merge(self):
        await self.msg("!set staff 8")
        await self.msg("!log use staff 4")
        rules = self.channels[8]["permission_overwrites"]
        self.assertIn(overwrite(4, 32 | READ, SEND), rules)
        await self.msg("!log add 5")
        self.assertIn(overwrite(5, READ), rules)
        await self.msg("!log remove 4")
        self.assertIn(overwrite(4, 32, SEND), rules)
        self.assertIn(overwrite(5, READ), rules)
        self.assertIn("non-staff", await self.msg("!reward 2 5"))
        self.assertIsNone((await self.db.config(1))["moderator"])

    async def test_rejections(self):
        await self.msg("!reward 2 5")
        self.assertIn("XP", await self.msg("!log use 8 5"))
        self.channels[8]["guild_id"] = "99"
        self.assertIn("this guild", await self.msg("!log use 8"))
        self.channels[8].update(guild_id="1", permission_overwrites=[])
        self.assertIn("deny", await self.msg("!log use 8"))
        self.assertIsNone((await self.db.config(1))["log"])

    async def test_audit(self):
        await self.msg("!log use 8")
        self.api.send.reset_mock()
        event = dict(guild_id="1", channel_id="7", id="111", content="secret")
        await self.bot.event("MESSAGE_DELETE", event)
        self.assertEqual(self.api.send.await_args.args[0], 8)
        self.assertNotIn("secret", self.api.send.await_args.args[1])
        await self.bot.event(
            "VOICE_STATE_UPDATE",
            dict(
                guild_id="1",
                user_id="42",
                member=dict(user=dict(id="42")),
                channel_id="15",
            ),
        )
        self.assertIn("joined", self.api.send.await_args.args[1])
        self.api.send.reset_mock()
        self.channels[8]["permission_overwrites"] = []
        with self.assertLogs(level="WARNING"):
            await self.bot.event("MESSAGE_UPDATE", event)
        self.api.send.assert_not_awaited()

    async def test_community(self):
        await self.msg("!reward 2 5")
        self.assertIn("reuse 5", await self.msg("!community"))
        self.assertEqual(len(self.roles), 4)
        for _ in range(2):
            self.assertIn("linked", await self.msg("!community apply"))
        self.assertEqual(len(self.roles), 17)
        c = await self.db.config(1)
        self.assertEqual(len(c["badges"]), 9)
        self.assertEqual(c["rewards"]["2"], 5)
        self.assertEqual(c["rewards"]["5"], 6)
        self.assertEqual(len(c["rewards"]), 6)
        self.assertIn("Saved", await self.msg("!reward 2 new Newcomer"))
        self.assertEqual(self.roles[-1]["name"], "Newcomer")
