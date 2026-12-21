# ⚓ Navy Discord Bot

A small English-language Discord bot with a navy-blue theme (`#172C53`). It has only the features Navy needs:

- **Welcome** — automatic welcome embed when a member joins.
- **Reaction role** — a single message in the verification channel; reacting with ⚓ assigns `Verified`.
- **Boost thanks** — automatically thanks a booster and reacts with ❤️ to their boost message.
- **Polls** — `/poll` creates a customizable embed poll with voting buttons.
- **Giveaways** — `/giveaway` starts a timed giveaway; winners are drawn automatically.

## Commands

Only two slash commands exist:

- `/poll` — title, question, 2–4 options, duration (1–168 h), hex color (default `#172C53`).
- `/giveaway` — prize, duration (1–168 h), number of winners (1–10).

Everything else is automatic. The bot syncs only these commands to the configured server, so old commands from earlier versions are removed on startup.

## IDs in use

| Purpose | ID |
|---|---|
| Welcome channel | `1584595177165819934` |
| Verification message channel | `1584602868248485908` |
| `Verified` role | `1584244912503787721` |
| Boost thanks + heart reaction channel | `1584601586582163627` |

## Setup

1. Enable **Server Members Intent** in the Developer Portal. Message Content Intent is not needed.
2. Invite with `bot` and `applications.commands` scopes; the bot needs to send messages, embed links, add reactions, and manage roles. Keep its role above `Verified` and any role it assigns.
3. On your host set `DISCORD_TOKEN` and, if the bot is in more than one server, `GUILD_ID`.
4. Install and run:

```sh
python -m pip install -r requirements.txt
python main.py
```

The verification message is posted (or updated) automatically on startup in `1584602868248485908`.

## Configuration

`config.json` is optional when using environment variables. The bot reads the token from `DISCORD_TOKEN` (or `DISCORD_BOT_TOKEN`, `BOT_TOKEN`, `TOKEN`) and the server ID from `GUILD_ID` (or `DISCORD_GUILD_ID`). `config.json` is ignored by git; never publish your bot token.

## Persistent data

`data/polls.json` and `data/giveaways.json` keep polls, votes, and giveaways across restarts. The `data/` directory is ignored by git.
