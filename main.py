"""Navy Bot entry point.

The server channels already exist; this bot handles the community's daily needs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord.ext import commands

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"

if CONFIG_PATH.exists():
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as fp:
            CONFIG = json.load(fp)
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Could not read config.json: {exc}") from exc
else:
    CONFIG = {}

# Hosting providers commonly inject secrets as environment variables. Prefer
# DISCORD_TOKEN, while accepting the aliases used by some bot hosts.
TOKEN = (
    os.getenv("DISCORD_TOKEN")
    or os.getenv("DISCORD_BOT_TOKEN")
    or os.getenv("BOT_TOKEN")
    or os.getenv("TOKEN")
    or CONFIG.get("token", "")
)

raw_guild_id = os.getenv("GUILD_ID") or os.getenv("DISCORD_GUILD_ID") or CONFIG.get("guild_id")
try:
    GUILD_ID = int(raw_guild_id) if raw_guild_id else None
except (TypeError, ValueError):
    raise SystemExit("GUILD_ID must be a numeric Discord server ID.")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
LOG = logging.getLogger("navy")

COGS = [
    "navy_bot.cogs.roles",
    "navy_bot.cogs.moderation",
    "navy_bot.cogs.polls",
    "navy_bot.cogs.announcements",
    "navy_bot.cogs.welcome",
    "navy_bot.cogs.radio",
    "navy_bot.cogs.utility",
    "navy_bot.cogs.panels",
]

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.message_content = True

bot = commands.Bot(
    command_prefix="!",
    help_command=None,
    intents=intents,
    description="Navy community bot: moderation, polls, self-roles, verification, and radio.",
)
bot.cfg = CONFIG
bot.guild_id = GUILD_ID
bot.base_dir = BASE_DIR


@bot.event
async def on_ready() -> None:
    LOG.info("Connected as %s", bot.user)

    # If no server ID was configured, auto-detect it only when the bot is in
    # exactly one server. Multi-server deployments must set GUILD_ID explicitly.
    if not bot.guild_id:
        if len(bot.guilds) == 1:
            bot.guild_id = bot.guilds[0].id
            LOG.info("Auto-detected server ID: %s", bot.guild_id)
        else:
            LOG.error("Set GUILD_ID (or DISCORD_GUILD_ID) in the host environment.")
            await bot.close()
            return

    await bot.change_presence(
        activity=discord.Activity(type=discord.ActivityType.watching, name="/help · Navy")
    )
    try:
        target_guild = discord.Object(id=bot.guild_id)
        # Commands declared on cogs are global by default. Copy them into the
        # target guild before guild-scoped sync so they appear immediately.
        bot.tree.copy_global_to(guild=target_guild)
        synced = await bot.tree.sync(guild=target_guild)
        LOG.info("Synced %d application commands to guild %s", len(synced), bot.guild_id)
    except discord.HTTPException as exc:
        LOG.warning("Command sync failed: %s", exc)


@bot.tree.error
async def on_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
    if isinstance(error, app_commands.CheckFailure):
        text = f"⛔ {error}"
    elif isinstance(error, app_commands.CommandInvokeError):
        LOG.exception("Command %s failed", interaction.command.name if interaction.command else "?")
        text = f"❌ Something went wrong: {error.original}"
    else:
        LOG.exception("Command failed")
        text = f"❌ {error}"

    kwargs = {"content": text, "ephemeral": True}
    try:
        if interaction.response.is_done():
            await interaction.edit_original_response(**kwargs)
        else:
            await interaction.response.send_message(**kwargs)
    except discord.HTTPException:
        pass


async def main() -> None:
    if not TOKEN or TOKEN in {"YOUR_BOT_TOKEN", "IL_TUO_TOKEN_BOT"}:
        raise SystemExit(
            "Set DISCORD_TOKEN in your hosting panel, or add a valid token to config.json."
        )

    async with bot:
        for ext in COGS:
            await bot.load_extension(ext)
            LOG.info("Loaded cog: %s", ext)
        await bot.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
