"""Punto d'ingresso del bot Navy.

I canali del server esistono già: questo bot gestisce le attività quotidiane della community.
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

from navy_bot import settings

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"

if CONFIG_PATH.exists():
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as fp:
            CONFIG = json.load(fp)
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Impossibile leggere config.json: {exc}") from exc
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
    raise SystemExit("GUILD_ID deve essere un ID numerico del server Discord.")

logging.basicConfig(
    level=logging.INFO,
    datefmt="%Y-%m-%d %H:%M:%S",
    format="%(asctime)s | %(levelname)-7s | %(name)-20s | %(message)s",
)
LOG = logging.getLogger("navy")

COGS = [
    "navy_bot.cogs.welcome",
    "navy_bot.cogs.verify",
    "navy_bot.cogs.boost",
    "navy_bot.cogs.admin",
    "navy_bot.cogs.applications",
    "navy_bot.cogs.tickets",
    "navy_bot.cogs.levels",
    "navy_bot.cogs.polls",
    "navy_bot.cogs.giveaway",
]

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.message_content = False

bot = commands.Bot(
    command_prefix="!",
    help_command=None,
    intents=intents,
    description="Bot di Navy: benvenuti automatici, XP, sondaggi, giveaway e candidature.",
)
bot.cfg = CONFIG
bot.guild_id = GUILD_ID
bot.base_dir = BASE_DIR


@bot.event
async def on_ready() -> None:
    LOG.info("[PRONTO] Connesso come %s | server=%d", bot.user, len(bot.guilds))

    # If no server ID was configured, auto-detect it only when the bot is in
    # exactly one server. Multi-server deployments must set GUILD_ID explicitly.
    if not bot.guild_id:
        if len(bot.guilds) == 1:
            bot.guild_id = bot.guilds[0].id
            LOG.info("Auto-detected server ID: %s", bot.guild_id)
        else:
            LOG.error("Imposta GUILD_ID (o DISCORD_GUILD_ID) nelle variabili d'ambiente.")
            await bot.close()
            return

    settings.load()
    roles_cache = [
        {"id": role.id, "name": role.name, "color": f"#{role.color.value:06X}"}
        for role in bot.guilds[0].roles
    ] if bot.guilds else []
    settings.save_roles_cache(roles_cache)
    LOG.info("[PRONTO] Salvati %d ruoli per la dashboard", len(roles_cache))

    await bot.change_presence(
        activity=discord.Activity(type=discord.ActivityType.watching, name="/sondaggio · Navy")
    )
    try:
        target_guild = discord.Object(id=bot.guild_id)
        # Commands declared on cogs are global by default. Copy them into the
        # target guild before guild-scoped sync so they appear immediately.
        bot.tree.copy_global_to(guild=target_guild)
        synced = await bot.tree.sync(guild=target_guild)
        LOG.info("[SYNC] %d comandi slash -> server %s", len(synced), bot.guild_id)
    except discord.HTTPException as exc:
        LOG.error("[SYNC] Fallito: %s", exc)


@bot.event
async def on_command_completion(command):
    LOG.info("[COMANDO] /%s eseguito", command.qualified_name)


async def settings_watcher() -> None:
    """Applica le modifiche della dashboard ai cog senza riavviare il bot."""
    last_version = settings.version()
    while True:
        await asyncio.sleep(3)
        current = settings.version()
        if current == last_version:
            settings.load()
            current = settings.version()
        if current != last_version:
            last_version = current
            LOG.info("[IMPOSTAZIONI] Applicazione configurazione v%s", current)
            for cog in bot.cogs.values():
                hook = getattr(cog, "on_settings_changed", None)
                if hook:
                    try:
                        await hook()
                    except Exception:
                        LOG.exception("[IMPOSTAZIONI] Aggiornamento fallito in %s", type(cog).__name__)


@bot.tree.error
async def on_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
    if isinstance(error, app_commands.CheckFailure):
        text = f"⛔ {error}"
    elif isinstance(error, app_commands.CommandInvokeError):
        LOG.exception("Comando %s fallito", interaction.command.name if interaction.command else "?")
        text = f"❌ Si è verificato un errore: {error.original}"
    else:
        LOG.exception("Comando fallito")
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
            "Imposta DISCORD_TOKEN sul tuo host oppure inserisci un token valido in config.json."
        )

    source = "environment" if any(
        os.getenv(key) for key in ("DISCORD_TOKEN", "DISCORD_BOT_TOKEN", "BOT_TOKEN", "TOKEN")
    ) else "config.json"
    LOG.info("=" * 74)
    LOG.info("[AVVIO] Navy Bot | token=%s | server=%s | cog=%d", source, GUILD_ID or "auto", len(COGS))
    LOG.info("=" * 74)

    async with bot:
        for index, ext in enumerate(COGS, 1):
            await bot.load_extension(ext)
            LOG.info("[COG %d/%d] Caricato %s", index, len(COGS), ext)
        bot.loop.create_task(settings_watcher())
        LOG.info("[AVVIO] Connessione a Discord…")
        await bot.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
