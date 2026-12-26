"""Avvia giveaway con un comando slash; i vincitori vengono estratti automaticamente."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, command_allowed

LOG = logging.getLogger("navy.giveaway")
STORE = Path(__file__).resolve().parents[2] / "data" / "giveaways.json"
GIVEAWAY_EMOJI = "🎉"


def parse_duration(value: str) -> int | None:
    """Converte durate come 30m, 2h, 1d, 1h30m in secondi."""
    matches = re.findall(r"(\d+)\s*([mhd])", value.strip().casefold())
    if not matches:
        return None
    units = {"m": 60, "h": 3600, "d": 86400}
    total = sum(int(amount) * units[unit] for amount, unit in matches)
    return total if 60 <= total <= 168 * 3600 else None


class GiveawayCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.giveaways: dict[str, dict] = self._load()
        self.tasks: dict[int, asyncio.Task] = {}

    @staticmethod
    def _load() -> dict[str, dict]:
        try:
            if STORE.exists():
                loaded = json.loads(STORE.read_text(encoding="utf-8"))
                return loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            LOG.exception("Impossibile caricare giveaways.json")
        return {}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.giveaways, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("Impossibile salvare giveaways.json")

    async def cog_load(self) -> None:
        for key, data in self.giveaways.items():
            try:
                message_id = int(key)
                data.setdefault("entries", [])
                data.setdefault("winners", 1)
                if data.get("ended"):
                    continue
                ends_at = datetime.fromisoformat(data["ends_at"])
                delay = (ends_at - datetime.now(timezone.utc)).total_seconds()
                self.tasks[message_id] = asyncio.create_task(self._auto_end(message_id, delay))
            except (KeyError, TypeError, ValueError):
                LOG.warning("Giveaway salvato non valido, ignorato: %s", key)
        LOG.info("Ripristinati %d giveaway", len(self.giveaways))

    def cog_unload(self) -> None:
        for task in self.tasks.values():
            task.cancel()
        self.tasks.clear()

    def _embed(self, data: dict, *, ended: bool) -> Embed:
        ends_at = datetime.fromisoformat(data["ends_at"])
        if ended:
            winners = data.get("winner_ids", [])
            mention_list = ", ".join(f"<@{user_id}>" for user_id in winners) if winners else "Nessun partecipante"
            embed = Embed(
                title="🎉 Giveaway concluso",
                description=data["prize"],
                color=NAVY,
            )
            embed.add_field(name="Vincitore/i", value=mention_list, inline=False)
            embed.add_field(name="Partecipanti", value=str(len(data.get("entries", []))), inline=True)
            embed.set_footer(text="Navy • Complimenti ai vincitori")
            return embed

        embed = Embed(title="🎉 Giveaway", description=data["prize"], color=NAVY)
        embed.add_field(name="Durata", value=f"Termina <t:{int(ends_at.timestamp())}:R>", inline=False)
        embed.add_field(name="Vincitori", value=str(data["winners"]), inline=True)
        embed.add_field(name="Partecipanti", value=str(len(data.get("entries", []))), inline=True)
        embed.set_footer(text=f"Reagisci con {GIVEAWAY_EMOJI} per partecipare")
        return embed

    async def _refresh(self, message_id: int, data: dict) -> None:
        try:
            channel = self.bot.get_channel(data["channel_id"])
            if channel is None:
                channel = await self.bot.fetch_channel(data["channel_id"])
            if isinstance(channel, discord.TextChannel):
                message = await channel.fetch_message(message_id)
                await message.edit(embed=self._embed(data, ended=bool(data.get("ended"))))
        except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
            LOG.warning("Aggiornamento giveaway %s fallito: %s", message_id, exc)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        data = self.giveaways.get(str(payload.message_id))
        if not data or data.get("ended") or str(payload.emoji) != GIVEAWAY_EMOJI:
            return
        if payload.user_id == self.bot.user.id:
            return
        entries = data.setdefault("entries", [])
        if payload.user_id not in entries:
            entries.append(payload.user_id)
            self._save()
            await self._refresh(payload.message_id, data)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        data = self.giveaways.get(str(payload.message_id))
        if not data or data.get("ended") or str(payload.emoji) != GIVEAWAY_EMOJI:
            return
        entries = data.setdefault("entries", [])
        if payload.user_id in entries:
            entries.remove(payload.user_id)
            self._save()
            await self._refresh(payload.message_id, data)

    async def _auto_end(self, message_id: int, delay: float) -> None:
        try:
            await asyncio.sleep(max(1, delay))
            await self._finish(message_id)
        except asyncio.CancelledError:
            pass
        except Exception:
            LOG.exception("Chiusura giveaway %s fallita", message_id)

    async def _finish(self, message_id: int) -> None:
        data = self.giveaways.get(str(message_id))
        if not data or data.get("ended"):
            return
        data["ended"] = True

        guild = self.bot.get_guild(self.bot.guild_id) if self.bot.guild_id else None
        eligible = []
        for user_id in data.get("entries", []):
            member = guild.get_member(user_id) if guild else None
            if member is not None and not member.bot:
                eligible.append(user_id)
        count = min(int(data.get("winners", 1)), len(eligible))
        data["winner_ids"] = random.sample(eligible, count) if count else []
        self._save()

        await self._refresh(message_id, data)

        channel = self.bot.get_channel(data["channel_id"])
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(data["channel_id"])
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return
        if isinstance(channel, discord.TextChannel):
            winners = data["winner_ids"]
            text = (
                ", ".join(f"<@{user_id}>" for user_id in winners)
                if winners else "Nessuno ha partecipato a questo giveaway."
            )
            try:
                await channel.send(
                    embed=Embed(
                        title="🎉 Risultati del giveaway",
                        description=f"**{data['prize']}**\n\n{text}",
                        color=NAVY,
                    ).set_footer(text="Navy • Grazie a tutti per la partecipazione"),
                    allowed_mentions=discord.AllowedMentions(users=True),
                )
            except discord.HTTPException as exc:
                LOG.warning("Annuncio dei vincitori fallito: %s", exc)

        task = self.tasks.pop(message_id, None)
        if task and task is not asyncio.current_task():
            task.cancel()

    @app_commands.command(name="giveaway", description="Avvia un giveaway in questo canale")
    @command_allowed("giveaway")
    @app_commands.describe(
        prize="Premio in palio",
        duration="Durata: 30m, 2h, 1d, 1h30m (max 7 giorni)",
        winners="Numero di vincitori (1–10)",
    )
    async def giveaway(
        self,
        interaction: discord.Interaction,
        prize: str,
        duration: str = "24h",
        winners: app_commands.Range[int, 1, 10] = 1,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        if interaction.guild is None or not isinstance(interaction.channel, discord.TextChannel):
            await interaction.edit_original_response(content="🌊 Usa questo comando in un canale testuale del server.")
            return
        if len(prize) > 500:
            await interaction.edit_original_response(content="🌊 Il premio deve essere sotto i 500 caratteri.")
            return

        seconds = parse_duration(duration)
        if seconds is None:
            await interaction.edit_original_response(
                content="🌊 Usa una durata come 30m, 2h, 1d o 1h30m (da 1 minuto a 7 giorni)."
            )
            return

        ends_at = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        data = {
            "prize": prize.strip(),
            "channel_id": interaction.channel.id,
            "ends_at": ends_at.isoformat(),
            "winners": winners,
            "entries": [],
            "winner_ids": [],
            "ended": False,
            "author_id": interaction.user.id,
        }
        try:
            message = await interaction.channel.send(embed=self._embed(data, ended=False))
            await message.add_reaction(GIVEAWAY_EMOJI)
        except discord.HTTPException as exc:
            LOG.warning("Avvio giveaway fallito: %s", exc)
            await interaction.edit_original_response(
                content="🌊 Impossibile pubblicare il giveaway. Controlla i miei permessi nel canale."
            )
            return

        self.giveaways[str(message.id)] = data
        self._save()
        self.tasks[message.id] = asyncio.create_task(self._auto_end(message.id, seconds))
        await interaction.edit_original_response(
            content=f"🎉 Giveaway avviato in {interaction.channel.mention}: {message.jump_url}"
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GiveawayCog(bot))
