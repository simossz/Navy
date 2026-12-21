# ⚓ Navy Discord Bot

A small English-language Discord bot with a navy-blue theme (`#172C53`):

- **Welcome** — automatic welcome embed when a member joins.
- **Reaction role** — one message in the support channel; ⚓ adds `Verified`, removing the reaction removes it.
- **Boost thanks** — thanks a booster and reacts with ❤️ to the boost message.
- **Giveaways** — `/giveaway` with a custom duration (`30m`, `2h`, `1d`, `1h30m`); winners drawn automatically.
- **Polls** — `/poll` with customizable title, options, duration, and color.
- **Levels & XP** — chat earns XP, level roles are assigned automatically, level-up cards include an XP bar, plus leaderboard and a race to max level.
- **Staff applications** — persistent Apply button, a 14-question form split across 3 modals, and review embeds sent to staff.

## Commands

Restricted to one of the 9 staff role IDs configured in `navy_bot/utils.py` (administrators always allowed):

- `/giveaway` — prize, duration (`30m`, `2h`, `1d`, `1h30m`, max 7 days), winners (1–10).
- `/poll` — title, question, 2–4 options, duration, hex color.
- `/level-race` — starts a race: the first member to reach Level 100 wins 1 month of Discord Nitro (€10) + 3 free Nitro trials. Invite: https://discord.gg/wzCQRyBJRa
- `/clear [amount]` — administrator only; deletes 1–100 recent messages.

Open to everyone:

- `/leaderboard` — top 10 by XP with level and XP bar.
- `/level [member]` — check XP, level, progress bar, and message count.

## Level system

- +25 XP per message, with a 20-second per-user cooldown. Only members with the `Navy` tag role (`1584261273439445012`) earn XP.
- Level thresholds: Member 1, Mist 5, Silverline 10, Starlight 15, Horizon 25, Dusk 35, Twilight 50, Midnight 75, Eclipse 100.
- Only the current level role is kept; lower level roles are removed on level-up.
- `/level-race` announces the race; the first to reach Level 100 wins a special announcement.
- XP, levels, and race state persist in `data/levels.json`.

## IDs in use

| Purpose | ID |
|---|---|
| Welcome + verification channel | `1584595177165819934` |
| `Verified` role | `1584244912503787721` |
| Boost thanks + heart reaction channel | `1584601586582163627` |
| Staff applications panel channel | `1584628677583577190` |
| Staff applications review channel | `1584628785699880980` |

## Setup

1. Enable **Server Members Intent** in the Developer Portal.
2. Invite with `bot` and `applications.commands` scopes; the bot needs to send messages, embed links, add reactions, and manage roles. Keep its role above `Verified` and all level roles.
3. On your host set `DISCORD_TOKEN` and, if in more than one server, `GUILD_ID`.
4. Install and run with `python main.py`.

## Persistent data

`data/polls.json`, `data/giveaways.json`, and `data/levels.json` keep state across restarts. The `data/` directory is ignored by git.
