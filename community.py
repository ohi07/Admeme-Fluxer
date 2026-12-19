import aiohttp
import asyncio, logging, random, re, time
from math import isqrt
from collections import Counter
from staff import Staff, new_role

BADGES = (
    "👑 Owner",
    "⚔️ Administrator",
    "⚔️ Staff",
    "⚔️ Trial Staff",
    "⚔️ Moderator",
    "Trusted",
    "Volunteer",
    "Contributor",
    "Early Supporter",
)

TIERS = {
    2: "Beginner",
    5: "Intermediate",
    8: "Advanced",
    12: "Expert",
    16: "Elite",
    20: "Godly",
}


def number(value):
    match = re.fullmatch(r"(?:<@!?|<@&)?([0-9]{1,19})>?", value)
    if not match or not 0 < int(match[1]) < 2**63:
        raise ValueError
    return int(match[1])


def level(total):
    return isqrt(total // 100)


class Community:
    def __init__(self, db, api):
        self.db, self.api = db, api
        self.guilds = {}
        self.staff = Staff(db, api)
        self.lock = asyncio.Lock()
        self.clock = time.monotonic

    async def event(self, name, d):
        if name == "READY":
            self.staff.uid = int(d["user"]["id"])
            logging.info("Connected to Fluxer")
            return
        if name in ("GUILD_CREATE", "GUILD_SYNC"):
            g = int(d["id"])
            async with self.lock:
                if g in self.guilds:
                    await self.settle(g)
                state = self.guilds[g] = dict(
                    props=d["properties"],
                    roles={int(r["id"]): r for r in d["roles"]},
                    voice={},
                    at=self.clock(),
                )
                for v in d.get("voice_states", []):
                    self.voice(state, v)
            return
        if not d.get("guild_id") and name != "GUILD_DELETE":
            return
        g = int(d.get("guild_id") or d["id"])
        state = self.guilds.get(g)
        if not state:
            return
        if name == "GUILD_DELETE":
            async with self.lock:
                self.guilds.pop(g, None)
        elif name == "GUILD_UPDATE":
            state["props"].update(d)
        elif name in ("GUILD_ROLE_CREATE", "GUILD_ROLE_UPDATE"):
            state["roles"][int(d["role"]["id"])] = d["role"]
        elif name == "GUILD_ROLE_UPDATE_BULK":
            for r in d["roles"]:
                state["roles"][int(r["id"])] = r
        elif name == "GUILD_ROLE_DELETE":
            state["roles"].pop(int(d["role_id"]), None)
        elif name == "VOICE_STATE_UPDATE":
            async with self.lock:
                await self.settle(g)
                old = (
                    state["voice"].get(int(d.get("user_id") or 0), {}).get("channel_id")
                )
                self.voice(state, d)
            await self.staff.event(g, name, d, old)
        elif name in ("MESSAGE_DELETE", "MESSAGE_DELETE_BULK", "MESSAGE_UPDATE"):
            await self.staff.event(g, name, d)
        elif name == "MESSAGE_CREATE":
            await self.message(g, state, d)

    def voice(self, state, v):
        if not v.get("user_id"):
            return
        uid = int(v["user_id"])
        user = (v.get("member") or {}).get("user") or {}
        if v.get("channel_id") and user.get("id") and not user.get("bot"):
            state["voice"][uid] = v
        else:
            state["voice"].pop(uid, None)

    async def tick(self):
        while True:
            await asyncio.sleep(15)
            async with self.lock:
                for g in list(self.guilds):
                    try:
                        await self.settle(g)
                    except Exception:
                        logging.exception("Voice update failed")

    async def settle(self, g):
        state = self.guilds[g]
        now = self.clock()
        elapsed = now - state["at"]
        state["at"] = now
        active = {
            u: v["channel_id"]
            for u, v in state["voice"].items()
            if v["channel_id"] != state["props"].get("afk_channel_id")
            and not any(
                v.get(k) for k in ("self_mute", "self_deaf", "mute", "deaf", "suppress")
            )
        }
        if not active or elapsed <= 0:
            return
        counts = Counter(active.values())
        c = await self.db.config(g)
        for u, ch in active.items():
            earns = counts[ch] >= 2 or not c["company"]
            result = await self.db.score(g, u, "seconds", elapsed, c if earns else None)
            if level(result[1]) > level(result[0]):
                await self.award(g, u, c, result[1])

    def safe(self, g, rid, c):
        r = self.guilds[g]["roles"].get(rid)
        return (
            r
            and rid not in (g, c["moderator"])
            and rid not in c["log_protected"]
            and rid not in c.get("badges", {}).values()
            and not r.get("managed")
            and int(r.get("permissions", -1)) == 0
        )

    async def award(self, g, u, c, total):
        for n, rid in c["rewards"].items():
            if level(total) >= int(n) and self.safe(g, rid, c):
                try:
                    await self.api.request(
                        "PUT", f"/guilds/{g}/members/{u}/roles/{rid}"
                    )
                except Exception:
                    logging.exception("Role grant failed")

    async def message(self, g, state, d):
        author = d.get("author") or {}
        if (
            author.get("bot")
            or d.get("webhook_id")
            or not author.get("id")
            or d.get("type", 0) not in (0, 19)
        ):
            return
        u = int(author["id"])
        ch = int(d["channel_id"])
        c = await self.db.config(g)
        p = c["prefix"]
        text = (d.get("content") or "").strip()
        if not text.startswith(p):
            if text or d.get("attachments"):
                result = await self.db.score(
                    g, u, "text", random.randint(c["minimum"], c["maximum"]), c
                )
                if result and level(result[1]) > level(result[0]):
                    await self.award(g, u, c, result[1])
                    await self.api.send(ch, f"<@{u}> reached level {level(result[1])}!")
            return
        parts = text[len(p) :].split()
        if not parts:
            return
        cmd, *args = parts
        owner = str(u) == str(state["props"].get("owner_id"))
        mod = owner or str(c["moderator"]) in (d.get("member") or {}).get("roles", [])
        if cmd.lower() in ("warn", "warnings") and ch != c["staff"]:
            return await self.api.send(
                ch, "Warnings require the configured staff channel."
            )
        try:
            if cmd.lower() in ("log", "community"):
                if not owner:
                    result = "Guild owner only."
                elif cmd.lower() == "log":
                    result = await self.staff.setup(g, state, c, args, u)
                else:
                    result = await self.preset(g, state, c, args)
            else:
                result = await self.command(g, u, c, cmd.lower(), args, owner, mod)
            if result == "Saved." or result == "Community tiers linked.":
                await self.staff.audit(
                    g, f"Configuration changed by {u} • {cmd.lower()}"
                )
        except (RuntimeError, TimeoutError, OSError, aiohttp.ClientError):
            result = "Request failed. Check permissions and existing roles or channels before retrying."
        except (ValueError, IndexError) as exc:
            if (
                cmd.lower() in ("log", "community")
                and owner
                and isinstance(exc, ValueError)
                and str(exc)
                and "invalid literal" not in str(exc)
            ):
                return await self.api.send(ch, str(exc))
            result = f"Invalid arguments. See {p}help."
        if result:
            await self.api.send(ch, result)

    async def command(self, g, u, c, cmd, args, owner, mod):
        p = c["prefix"]
        if cmd == "help":
            return f"{p}rank • {p}leaderboard [total/text/voice] [page] • {p}roles • {p}claim • {p}config\nStaff: {p}warn USER reason • {p}warnings USER [page]\nOwner: {p}log • {p}community • {p}set prefix|moderator|staff|cooldown|company VALUE • {p}reward LEVEL ROLE"
        if cmd == "config":
            return f"Prefix {p} • cooldown {c['cooldown']}s • voice pair required: {c['company']}"
        if cmd in ("rank", "roles", "claim"):
            s = await self.db.get(g, u)
            total = s["text"] + s["voice"]
            if cmd == "claim":
                await self.award(g, u, c, total)
                return "Checked eligible rewards. Ask staff about missing roles."
            if cmd == "roles":
                return "\n".join(
                    f"{name} • level {n} • {max(0,100*n*n-total)} XP left • "
                    + (
                        f"<@&{c['rewards'][str(n)]}>"
                        if str(n) in c["rewards"]
                        else "unlinked"
                    )
                    for n, name in TIERS.items()
                )
            pos = await self.db.rank(g, total, u) if total else "—"
            return f"Rank #{pos} • Level {level(total)} • {total} XP ({s['text']} chat, {s['voice']} voice) • {int(s['seconds']//60)} active minutes"
        if cmd == "leaderboard":
            kind = args[0] if args else "total"
            page = int(args[1]) if len(args) > 1 else 1
            if kind not in ("total", "text", "voice") or not 1 <= page <= 100000:
                raise ValueError
            rows = await self.db.board(g, kind, page)
            return (
                "\n".join(
                    f"{idx}. <@{r['u']}> • {r['xp']} XP"
                    for idx, r in enumerate(rows, 10 * (page - 1) + 1)
                )
                or "No scores here yet."
            )
        if cmd in ("warn", "warnings"):
            if not mod:
                return "Staff only."
            target = number(args[0])
            if cmd == "warn":
                if target == u or str(target) == str(
                    self.guilds[g]["props"].get("owner_id")
                ):
                    return "Protected target."
                if len(args) < 2:
                    raise ValueError
                await self.api.request("GET", f"/guilds/{g}/members/{target}")
                await self.db.warn(g, target, u, " ".join(args[1:])[:300])
                await self.staff.audit(
                    g, f"Warning recorded • moderator {u} • member {target}"
                )
                return "Warning recorded."
            page = int(args[1]) if len(args) > 1 else 1
            if not 1 <= page <= 100000:
                raise ValueError
            rows = await self.db.history(g, target, page)
            return (
                "\n".join(f"#{r['id']} • {r['reason']}" for r in rows)
                or "No warnings on this page."
            )
        if cmd not in ("set", "reward"):
            return
        if not owner:
            return "Guild owner only."
        if cmd == "reward" and len(args) >= 3 and args[1] == "new":
            key = args[0]
            if key not in map(str, TIERS):
                raise ValueError
            value = str(await new_role(self.api, g, self.guilds[g], " ".join(args[2:])))
        else:
            key, value = args
        if cmd == "reward":
            if key not in map(str, TIERS):
                raise ValueError
            if value == "off":
                await self.db.update(g, lambda cfg: cfg["rewards"].pop(key, None))
            else:
                rid = number(value)
                if not self.safe(g, rid, c):
                    return (
                        "Choose an unmanaged, non-staff role with no guild permissions."
                    )
                await self.db.update(g, lambda cfg: cfg["rewards"].update({key: rid}))
        else:
            if key == "prefix" and re.fullmatch(r"[!$?~.+-]{1,3}", value):
                pass
            elif key == "cooldown" and 1 <= int(value) <= 86400:
                value = int(value)
            elif key == "company" and value in ("on", "off"):
                value = value == "on"
            elif key == "staff":
                value = None if value == "off" else number(value)
            elif key == "moderator":
                value = None if value == "off" else number(value)
                if value and (
                    value == g
                    or value not in self.guilds[g]["roles"]
                    or value in c["rewards"].values()
                ):
                    raise ValueError
            else:
                raise ValueError
            await self.db.update(g, lambda cfg: cfg.update({key: value}))
        return "Saved."

    async def preset(self, g, state, c, args):
        if args not in ([], ["apply"]):
            raise ValueError("Preview with community, then use community apply.")
        selected = {}
        preview = []
        for key, name in [(str(n), label) for n, label in TIERS.items()] + [
            (label, label) for label in BADGES
        ]:
            badge = key in BADGES
            rid = c.get("badges", {}).get(key) if badge else c["rewards"].get(key)
            if badge and rid not in state["roles"]:
                rid = None
            if not rid:
                matches = [
                    r
                    for r, role in state["roles"].items()
                    if role.get("name", "").casefold() == name.casefold()
                ]
                if len(matches) > 1:
                    raise ValueError(
                        f"Multiple {name} roles. Rename duplicates or bind an XP role with reward."
                    )
                rid = matches[0] if matches else None
            if rid and not badge and not self.safe(g, rid, c):
                raise ValueError(
                    f"Unsafe or missing {name} role. Review your reward mappings."
                )
            selected[key] = rid
            preview.append(f"{name}: " + (f"reuse {rid}" if rid else "create"))
        if {v for k, v in selected.items() if v and k in BADGES} & {
            v for k, v in selected.items() if v and k not in BADGES
        }:
            raise ValueError("A staff or community badge cannot also be an XP tier.")
        if not args:
            return "\n".join(preview) + f"\nConfirm with {c['prefix']}community apply."
        for key, rid in selected.items():
            if not rid:
                rid = await new_role(
                    self.api, g, state, key if key in BADGES else TIERS[int(key)]
                )
            field = "badges" if key in BADGES else "rewards"
            await self.db.update(
                g, lambda cfg: cfg.setdefault(field, {}).update({key: rid})
            )
        return "Community tiers linked."
