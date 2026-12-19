"""Guild-only log channel provisioning and best-effort event delivery."""

import logging, re

VIEW, SEND, HISTORY = 1 << 10, 1 << 11, 1 << 16
READ = VIEW | HISTORY


def overwrite(rid, allow=0, deny=0, kind=0):
    return dict(id=str(rid), type=kind, allow=str(allow), deny=str(deny))


def inspect_channel(channel, g, ch, c):
    if (
        str(channel.get("guild_id")) != str(g)
        or str(channel.get("id")) != str(ch)
        or channel.get("type") != 0
    ):
        raise ValueError("Choose a text channel in this guild.")
    rules = {int(o["id"]): o for o in channel.get("permission_overwrites", [])}
    everyone = rules.get(g, {})
    if (
        everyone.get("type") != 0
        or not int(everyone.get("deny", 0)) & VIEW
        or int(everyone.get("allow", 0)) & VIEW
    ):
        raise ValueError("Explicitly deny View Channel to @everyone first.")
    readers = {
        rid for rid, o in rules.items() if o["type"] == 0 and int(o["allow"]) & VIEW
    }
    if readers.intersection(c["rewards"].values()):
        raise ValueError("Remove XP role access before using this channel.")
    return rules, readers


def protect(c, readers):
    if readers.intersection(c["rewards"].values()):
        raise ValueError("XP roles cannot read staff logs.")
    c["log_protected"] = sorted(set(c["log_protected"]) | readers)


async def new_role(api, g, state, name):
    if not 1 <= len(name) <= 100 or any(
        r.get("name", "").casefold() == name.casefold() for r in state["roles"].values()
    ):
        raise ValueError("Use a unique name or select a role by ID.")
    role = await api.request(
        "POST",
        f"/guilds/{g}/roles",
        result=True,
        json={"name": name, "permissions": "0"},
    )
    rid = int(role["id"])
    state["roles"][rid] = role
    return rid


class Staff:
    def __init__(self, db, api):
        self.db, self.api = db, api
        self.uid = None

    async def check(self, g, ch, c):
        channel = await self.api.request("GET", f"/channels/{ch}")
        return inspect_channel(channel, g, ch, c)

    async def audit(self, g, text, source=None):
        try:
            c = await self.db.config(g)
            ch = c["log"]
            if not ch or str(ch) == str(source):
                return
            await self.check(g, ch, c)
            await self.api.send(ch, text)
        except Exception:
            logging.warning("Staff log unavailable for guild %s", g)

    async def setup(self, g, state, c, args, actor):
        p = c["prefix"]
        if not args or args == ["status"]:
            return f"Log channel: {c['log'] or 'off'}. {p}log create NAME [ROLE_ID] • use CHANNEL_ID [ROLE_ID] • add ROLE_ID • new NAME • remove ROLE_ID • test • off"
        op, *rest = args
        ch = c["log"]
        if op == "off" and not rest:
            await self.db.update(g, lambda cfg: cfg.update(log=None))
            return "Logs disabled. Existing channel and permissions retained."
        if op == "create":
            name = rest.pop(0)
            if not re.fullmatch("[a-z0-9][a-z0-9-]{0,79}", name) or not self.uid:
                raise ValueError("Choose a lowercase channel name after Ready.")
            channels = await self.api.request("GET", f"/guilds/{g}/channels")
            if any(x.get("name") == name for x in channels):
                raise ValueError("Channel already exists. Use its ID.")
        elif op == "use":
            target = rest.pop(0)
            ch = c["staff"] if target == "staff" else int(target)
        elif op not in ("add", "remove", "new", "test"):
            raise ValueError("Unknown log operation.")
        if op != "create":
            if not ch or ch <= 0:
                raise ValueError("Select or create a log channel first.")
            rules, _ = await self.check(g, ch, c)
        rid = None
        if op == "new" or (op in ("create", "use") and rest[:1] == ["new"]):
            role_name = " ".join(rest if op == "new" else rest[1:])
            rid = await new_role(self.api, g, state, role_name)
        elif op in ("add", "remove") or rest:
            if len(rest) != 1 or op == "test":
                raise ValueError("Specify one role ID.")
            rid = int(rest[0])
        if rid is not None:
            role = state["roles"].get(rid)
            if not role or rid == g or role.get("managed"):
                raise ValueError("Choose a regular role from this guild.")
            if op != "remove":
                await self.db.update(g, lambda cfg: protect(cfg, {rid}))
        if op == "create":
            overrides = [
                overwrite(g, deny=VIEW),
                overwrite(self.uid, READ | SEND, kind=1),
            ]
            if rid:
                overrides.append(overwrite(rid, READ))
            made = await self.api.request(
                "POST",
                f"/guilds/{g}/channels",
                result=True,
                json={"name": name, "type": 0, "permission_overwrites": overrides},
            )
            ch = int(made["id"])
        elif rid:
            old = rules.get(rid, overwrite(rid))
            allow, deny = int(old["allow"]), int(old["deny"])
            if op == "remove":
                if not allow & VIEW:
                    raise ValueError("No explicit view grant to clear.")
                allow &= ~READ
            else:
                allow |= READ
                deny &= ~READ
            await self.api.request(
                "PUT",
                f"/channels/{ch}/permissions/{rid}",
                json=dict(type=0, allow=str(allow), deny=str(deny)),
            )
        _, readers = await self.check(g, ch, c)
        await self.api.send(ch, f"Log check by <@{actor}> • {op}. Review staff access.")

        def save(cfg):
            protect(cfg, readers)
            cfg["log"] = ch

        await self.db.update(g, save)
        return f"Logging to <#{ch}>." + (f" Reader role ID: {rid}." if rid else "")

    async def event(self, g, name, d, old_channel=None):
        if name == "VOICE_STATE_UPDATE":
            new = d.get("channel_id")
            if old_channel == new:
                return
            await self.audit(
                g,
                f"Voice • user {d.get('user_id')} • {old_channel or 'joined'} → {new or 'left'}",
            )
        elif name in ("MESSAGE_UPDATE", "MESSAGE_DELETE", "MESSAGE_DELETE_BULK"):
            author = (
                d.get("author_id") or (d.get("author") or {}).get("id") or "unknown"
            )
            label = {
                "MESSAGE_UPDATE": "Message updated",
                "MESSAGE_DELETE": "Message deleted",
                "MESSAGE_DELETE_BULK": "Bulk deletion",
            }[name]
            detail = d.get("id") or f"{len(d.get('ids',[]))} messages"
            await self.audit(
                g,
                f"{label} • channel {d['channel_id']} • {detail} • author {author}",
                d["channel_id"],
            )
