# ⚓ Navy Discord Bot

A small English-language Discord bot with a navy-blue theme (`#172C53`). It has two features only:

1. An automatic welcome embed whenever a member joins Navy.
2. One customizable `/poll` command with voting buttons and automatic results.

## Welcome message

New members are welcomed automatically in the channel with ID `1584595177165819934`. The embed links to:

- [Server rules](https://discord.com/channels/1584242140387483739/1584255901584597042)
- [Choose your roles](https://discord.com/channels/1584242140387483739/1584255972300562482)
- [Latest updates](https://discord.com/channels/1584242140387483739/1584255979602845927)
- [Support](https://discord.com/channels/1584242140387483739/1584595177165819934)

## Poll command

Use `/poll` in a text channel to create an embed poll. Customize its title, question, 2–4 options, duration (1–168 hours), and accent color (hex, default `#172C53`). Members vote with buttons; they can change their vote while the poll is open. Results update in the embed and voting closes automatically when the duration expires.

By default, the poll is posted in the channel where `/poll` was used. To post every poll in one dedicated channel, set `poll_channel_id` in `config.json`.

## Setup

1. Create a Discord application and bot at <https://discord.com/developers/applications>.
2. Enable **Server Members Intent** in the Developer Portal. Message Content Intent is not needed.
3. Invite the bot with the `bot` and `applications.commands` scopes. It needs permission to view/send messages, embed links, and manage its poll messages. Make sure the bot is in the Navy server.
4. On FadeHost or another host, set `DISCORD_TOKEN` as an environment variable. If the bot is in only one server, its server ID is detected automatically. For multiple servers, also set `GUILD_ID`.
5. Install and start:

```sh
python -m pip install -r requirements.txt
python main.py
```

The bot syncs only `/poll` to the configured server. Existing Navy commands from older versions are removed by this guild-scoped sync.

## Configuration

`config.json` is optional when using environment variables. For local development, copy `config.example.json` to `config.json`, then set the bot token and server ID. To use a dedicated poll channel, set its numeric ID as `poll_channel_id`.

The bot supports `DISCORD_TOKEN` (preferred), `DISCORD_BOT_TOKEN`, `BOT_TOKEN`, or `TOKEN` for the token, and `GUILD_ID` or `DISCORD_GUILD_ID` for the server ID. `config.json` is ignored by git; never publish your bot token.

## Persistent poll data

Polls and votes are stored in `data/polls.json`; active poll buttons are restored after a restart. The `data/` directory is ignored by git.
