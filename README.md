# Admeme Fluxer

A self-hosted Python bot for Fluxer communities. Earn the same roles through conversation or voice, keep track of warnings in a staff channel and run the bot on your own infrastructure.

[Setup](#quick-start) · [Commands](#commands) · [Contribute](CONTRIBUTING.md) · [Open an issue](https://github.com/ohi07/Admeme-Fluxer/issues/new/choose) · [Discord edition](https://github.com/ohi07/Admeme)

**Early release.** The offline suite simulates Fluxer events and HTTP calls. A live guild smoke test is still needed. Use a private test guild first.

## Quick start

Create a bot application on your Fluxer instance and install it in your test community. Give it access to the channels you want it to observe and permission to send messages. Only grant Manage Roles if using rewards. Put its role above the reward roles. Avoid administrator access.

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

Create the staff channel yourself and verify that ordinary members cannot read it before setting it. The bot checks the channel ID, not the access overrides. Use `!set moderator off` or `!set staff off` to disable delegation or warning commands. Never enter private warning details in public channels.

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

Create permission-free roles in Fluxer. Run `!reward 2 ROLE_ID` with the Beginner role ID, then repeat for the other levels. Review channel overrides separately. Never link a role with access to private or staff channels. Rewards stack. Unlinking leaves existing assignments in place. Staff, volunteer and supporter roles remain manual.

## Scope and privacy

The [gateway client](gateway.py) speaks Fluxer v1 directly using aiohttp. It reconnects with a fresh session. Events during gaps may be missed. Single shard only. The Discord bot’s automatic content filtering, moderation actions such as bans and timeouts, and message logs are outside this first release.

Tell members about activity tracking before deployment. SQLite retains guild settings, IDs, XP, time counters, cooldown timestamps and warning reasons until the operator removes them. Ordinary message bodies are not saved in SQLite. Remove records and backups according to your community policy. Users with voice states missing member identity are skipped.

## Join development

A particularly useful first contribution is a [private test guild report](CONTRIBUTING.md). You can also improve the Windows setup guide or add a regression test without a bot token. Open an issue if you want someone to pair with you.

MIT licensed. Built by [Abdur Rahman Ohi](https://github.com/ohi07), sharing SQLite logic with [Admeme](https://github.com/ohi07/Admeme).
