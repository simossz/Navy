"""Navy Bot entry point.

The server channels already exist; this bot handles the community's daily needs.
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord.ext import commands

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"

with CONFIG_PATH.open("r", encoding="utf-8") as fp:
    CONFIG = json.load(fp)

TOKEN = CONFIG.get("token", "")
GUILD_ID = int(CONFIG["guild_id"])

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
    await bot.change_presence(
        activity=discord.Activity(type=discord.ActivityType.watching, name="/help · Navy")
    )
    try:
        synced = await bot.tree.sync(guild=discord.Object(id=GUILD_ID))
        LOG.info("Synced %d application commands", len(synced))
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
        raise SystemExit("Add the bot token to config.json.")

    async with bot:
        for ext in COGS:
            await bot.load_extension(ext)
            LOG.info("Loaded cog: %s", ext)
        await bot.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
