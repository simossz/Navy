# ⚓ Navy Discord Bot

A community bot for the existing Navy server. The bot is themed in navy blue (`#172C53`) and **does not include a ticket system**.

## Features

| Feature | What it does |
|---|---|
| ⚓ Verification | Persistent Verify button assigns the configured `Verified` role |
| 📜 Rules | Navy-blue rules embed in the rules channel |
| 🎭 Self-roles | Persistent menus for colors, notifications, interests, and regions |
| 🛡️ Moderation | Ban, unban, kick, timeout, clear, slowmode, warnings, and automatic mod logs |
| 📊 Polls | Interactive polls with persistent voting buttons and results |
| 📢 Announcements | Navy embeds with optional notification-role ping |
| 👋 Welcome | Welcome and farewell messages; optional welcome role |
| 🎵 Radio | Optional audio stream in the Navy Radio voice channel |
| ℹ️ Utility | Ping, server info, rules link, invite, and command guide |

## Commands

- `/navy init` — post or refresh verification, rules, roles, and invite panels
- `/roles-panel` — repost the self-role panel
- `/poll` · `/end-poll` (staff)
- `/announcement` (staff)
- `/ban` · `/unban` · `/kick` · `/timeout` · `/untimeout` · `/clear` · `/slowmode` · `/warn` · `/warnings` (staff)
- `/radio-play [url]` · `/radio-stop` · `/radio-status` · `/voice-channels`
- `/ping` · `/server-info` · `/rules` · `/invite` · `/help`

## Setup

1. Create a Discord application at <https://discord.com/developers/applications>.
2. Enable **Server Members Intent** and **Message Content Intent** in the Developer Portal.
3. Invite the bot with the `bot` and `applications.commands` scopes. It needs permissions to send embeds, manage roles, moderate members, and manage messages. Keep its role **above** the `Verified` role and any self-assignable roles.
4. Set the bot token as the `DISCORD_TOKEN` environment variable in your host (or use `config.json` for local runs). If the bot is only in one server, its server ID is detected automatically. For multiple servers, also set `GUILD_ID`.
5. Create a server role named `Verified` (or set another name as `verify_role` in config). Configure the verified role and `@everyone` channel permissions in Discord so unverified members only see the verification/rules channels.
6. Install and start:

```powershell
python -m pip install -r requirements.txt
python main.py
```

7. Run `/navy init` in the server. It posts or updates:
   - verification and rules embeds in **📜・rules**
   - self-role embed in **🎭・roles**
   - permanent invite embed in **🔗・invite**

The panel command does not create, manage, or post anything for tickets.

## Configuration

```json
{
  "token": "YOUR_BOT_TOKEN",
  "guild_id": 0,
  "radio_url": "DIRECT_AUDIO_STREAM_URL_OR_EMPTY",
  "verify_role": "Verified",
  "welcome_role": "",
  "welcome_channel": "general"
}
```

For local runs, replace `guild_id: 0` with your Discord server ID and add your token. On hosting providers, set `DISCORD_TOKEN` and optionally `GUILD_ID` as environment variables instead. If `GUILD_ID` is omitted, the bot auto-detects it only when it belongs to exactly one server. `config.json` is ignored by git. Never share your bot token.

## Radio

`/radio-play` needs `discord.py[voice]`, FFmpeg installed on the host, and a direct audio stream URL (not a regular YouTube page URL). Radio is optional.

## Persistent data

- `data/warnings.json` — moderation warnings
- `data/polls.json` — poll votes and end times

These local data files are excluded from git.
