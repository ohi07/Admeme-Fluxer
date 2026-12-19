# Admeme Fluxer

A self-hosted Python bot for Fluxer communities. Earn the same roles through conversation or voice, keep track of warnings in a staff channel and run the bot on your own infrastructure.

[Setup](#quick-start) · [Commands](#commands) · [Contribute](CONTRIBUTING.md) · [Open an issue](https://github.com/ohi07/Admeme-Fluxer/issues/new/choose) · [Discord edition](https://github.com/ohi07/Admeme)

**Early release.** The offline suite simulates Fluxer events and HTTP calls. A live guild smoke test is still needed. Use a private test guild first.

## Quick start

Create a bot application on your Fluxer instance and install it in your test community. Give it access to the channels you want it to observe and permission to send messages. Grant Manage Roles for role management or channel access changes. Private channel creation also needs Manage Channels. Put its role above the reward roles. Avoid administrator access.

```sh
git clone https://github.com/ohi07/Admeme-Fluxer.git
cd Admeme-Fluxer
cp config.example.env .env
```

In PowerShell, use `Copy-Item config.example.env .env`. Edit .env locally. Set FLUXER_TOKEN to the raw bot token without a Bot prefix. Set FLUXER_INSTANCE to the trusted instance origin, such as https://fluxer.com. The bot discovers the public API and gateway through [Fluxer discovery](https://docs.fluxer.com/). Only point it at an instance you trust with this token. HTTPS and WSS are required.

### Docker Compose

```sh
docker compose up -d --build
docker compose logs -f
```

### Python 3.12

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python bot.py
```

On Windows replace the activation line with `.\\.venv\\Scripts\\Activate.ps1`. Run a single process per database. Keep a separate database and volume for each instance. Stop the process before backing up data/. The default Compose volume survives docker compose down. Adding -v deletes it.

## Commands

Use numeric IDs in place of uppercase placeholders. Every reply is a channel message. The default prefix is `!`.

| Who | Example | Effect |
|---|---|---|
| Everyone | `!help`, `!config` | Show commands and settings |
| Everyone | `!rank`, `!roles` | See XP, active voice time and reward progress |
| Everyone | `!leaderboard voice 2` | Ten scores per page, using total, text or voice |
| Everyone | `!claim` | Retry eligible role grants after setup |
| Owner | `!set prefix ?` | Change the prefix for this guild |
| Owner | `!set cooldown 60` | Set chat cooldown in seconds |
| Owner | `!set company on` | Require two eligible participants for voice XP. Use off for solo XP |
| Owner | `!reward 2 ROLE_ID` | Link an existing cosmetic role. Replace the ID with off to unlink |
| Owner | `!set staff CHANNEL_ID` | Designate a private staff channel for warnings |
| Owner | `!set moderator ROLE_ID` | Delegate warning commands to one role |
| Owner or designated moderator | `!warn USER_ID reason`, `!warnings USER_ID 1` | Record or review warnings in the designated channel |

Verify that ordinary members cannot read the warning channel before setting it. The warning commands check the designated channel ID. The log destination is separate. Use `!set moderator off` or `!set staff off` to disable delegation or warning commands. Never enter private warning details in public channels.

## Private staff logs

The guild owner can create a private text channel or select one. Run setup in a trusted channel. Replace numeric placeholders with real IDs. If you changed the prefix, substitute it for `!`.

| Goal | Command |
|---|---|
| Create a channel with an existing reader role | `!log create mod-log ROLE_ID` |
| Create a channel and a new reader role | `!log create mod-log new Log Readers` |
| Select an existing private channel | `!log use CHANNEL_ID` |
| Use the existing warning channel | `!log use staff` |
| Add an existing reader role or create another | `!log add ROLE_ID` or `!log new Review Team` |
| Clear explicit view and history grants | `!log remove ROLE_ID` |
| View settings, test delivery or stop logs | `!log status`, `!log test`, `!log off` |

An existing channel must explicitly deny View Channel to @everyone. Allow the bot to view and send messages there. You can append a role ID or `new NAME` to a use command. Creation uses lowercase names with digits and hyphens. A test message checks delivery before switching. Check for partially created roles or channels after errors.

Assign new roles manually. Reader access grants View Channel and Read Message History, including previous messages. It does not grant moderation commands. Other permissions, including write access, are preserved. Clearing grants does not restore prior denials or remove access inherited through other roles. Review all overrides with a regular account. Administrators bypass channel restrictions.

Warnings and configuration changes, message updates and deletions, and voice joins, moves and leaves produce event summaries. These summaries omit message bodies and warning reasons. Message events from the log channel itself are ignored. The bot rechecks the channel before posting. Disabling logs or switching destinations leaves the previous channel and permissions intact. Recorded reader roles remain blocked from XP rewards.

## Community roles

Run `!community` as owner for a preview. Check existing roles for access to private channels before confirming with `!community apply`. The preset keeps current tier mappings, reuses unique case-insensitive role names and creates missing roles with zero guild permissions. Duplicate names must be resolved. Roles retain their IDs, members and permissions.

The preset includes six XP tiers plus Owner, Administrator, Staff, Trial Staff, Moderator, Trusted, Volunteer, Contributor and Early Supporter badges. Badges are manually assigned. The bot never grants administrator privileges. Use `!set moderator ROLE_ID` to authorize warnings separately.

## Progression

A qualifying chat message earns 15–25 XP once per minute by default. Voice earns 10 XP per eligible minute. Solo time counts toward duration. Muted, deafened, suppressed and AFK participants are excluded. Screen sharing is independent of progression. The bot never records audio or changes streaming permissions.

| Tier | Level | Combined XP |
|---|---:|---:|
| Beginner | 2 | 400 |
| Intermediate | 5 | 2,500 |
| Advanced | 8 | 6,400 |
| Expert | 12 | 14,400 |
| Elite | 16 | 25,600 |
| Godly | 20 | 40,000 |

Use `!reward 2 ROLE_ID` to reuse a role or `!reward 2 new Newcomer` to create a custom one. Repeat for the other tiers. Review channel overrides separately. Never link a role with access to private or staff channels. Rewards stack. Unlinking leaves existing assignments in place. Staff, volunteer and supporter roles remain manual.

## Scope and privacy

The [gateway client](gateway.py) speaks Fluxer v1 directly using aiohttp. It reconnects with a fresh session. Events during gaps may be missed. Single shard only. The Discord bot’s automatic content filtering, moderation actions such as bans and timeouts, and full message content logs are outside this release.

Tell members about activity tracking before deployment. SQLite retains guild settings, IDs, XP, time counters, cooldown timestamps and warning reasons until the operator removes them. Ordinary message bodies are not saved in SQLite. Remove records and backups according to your community policy. Users with voice states missing member identity are skipped.

## Join development

A particularly useful first contribution is a [private test guild report](CONTRIBUTING.md). You can also improve the Windows setup guide or add a regression test without a bot token. Open an issue if you want someone to pair with you.

MIT licensed. Built by [Abdur Rahman Ohi](https://github.com/ohi07), sharing SQLite logic with [Admeme](https://github.com/ohi07/Admeme).
