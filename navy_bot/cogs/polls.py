"""Comando slash per sondaggi personalizzati e interattivi di Navy."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, command_allowed

LOG = logging.getLogger("navy.sondaggi")
STORE = Path(__file__).resolve().parents[2] / "data" / "polls.json"
EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣")


class PollView(discord.ui.View):
    """Pulsanti di voto persistenti per un sondaggio."""

    def __init__(self, message_id: int, options: list[str], ended: bool = False) -> None:
        super().__init__(timeout=None)
        for index, option in enumerate(options):
            button = discord.ui.Button(
                label=option[:75],
                emoji=EMOJIS[index],
                style=discord.ButtonStyle.primary,
                custom_id=f"navy:poll:{message_id}:vote:{index}",
                disabled=ended,
                row=index // 2,
            )

            async def vote_callback(interaction: discord.Interaction, choice: int = index) -> None:
                cog = interaction.client.get_cog("PollsCog")
                if cog is None:
                    await interaction.response.send_message(
                        "🌊 I sondaggi non sono disponibili al momento. Riprova tra poco.",
                        ephemeral=True,
                    )
                    return
                await cog.cast_vote(interaction, message_id, choice)

            button.callback = vote_callback
            self.add_item(button)


class PollsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.polls: dict[str, dict] = self._load()
        self.tasks: dict[int, asyncio.Task] = {}

    @staticmethod
    def _load() -> dict[str, dict]:
        try:
            if STORE.exists():
                loaded = json.loads(STORE.read_text(encoding="utf-8"))
                return loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            LOG.exception("Impossibile caricare i sondaggi salvati")
        return {}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.polls, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("Impossibile salvare i dati dei sondaggi")

    async def cog_load(self) -> None:
        for key, data in self.polls.items():
            try:
                message_id = int(key)
                data.setdefault("title", "Sondaggio di Navy")
                data.setdefault("color", f"#{NAVY.value:06X}")
                data.setdefault("votes", {})
                data.setdefault("ended", False)
                self.bot.add_view(
                    PollView(message_id, data["options"], bool(data["ended"])),
                    message_id=message_id,
                )
                end_at = data.get("end_at")
                if not data["ended"] and end_at:
                    remaining = (datetime.fromisoformat(end_at) - datetime.now(timezone.utc)).total_seconds()
                    self.tasks[message_id] = asyncio.create_task(self._auto_end(message_id, remaining))
            except (KeyError, TypeError, ValueError):
                LOG.warning("Sondaggio salvato non valido, ignorato: %s", key)
        LOG.info("Ripristinati %d sondaggi", len(self.polls))

    def cog_unload(self) -> None:
        for task in self.tasks.values():
            task.cancel()
        self.tasks.clear()

    @staticmethod
    def _color(value: str) -> discord.Color | None:
        normalized = value.strip()
        if normalized.startswith("#"):
            normalized = normalized[1:]
        if not re.fullmatch(r"[0-9a-fA-F]{6}", normalized):
            return None
        return discord.Color(int(normalized, 16))

    @staticmethod
    def _bar(percent: int) -> str:
        filled = round(percent / 10)
        return "█" * filled + "░" * (10 - filled)

    def _embed(self, data: dict, *, ended: bool | None = None) -> Embed:
        votes = data.get("votes", {})
        counts = [0] * len(data["options"])
        for choice in votes.values():
            try:
                index = int(choice)
                if 0 <= index < len(counts):
                    counts[index] += 1
            except (TypeError, ValueError):
                continue

        total = len(votes)
        is_ended = data.get("ended", False) if ended is None else ended
        color = self._color(data.get("color", "#172C53")) or NAVY
        embed = Embed(
            title=f"⚓ {data.get('title', 'Sondaggio di Navy')}",
            description=data["question"],
            color=color,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_author(name="NAVY  •  SONDAGGIO")

        for index, option in enumerate(data["options"]):
            count = counts[index]
            percent = round(count / total * 100) if total else 0
            embed.add_field(
                name=f"{EMOJIS[index]}  {option}",
                value=f"`{self._bar(percent)}` **{percent}%**  ·  {count} voto{'i' if count != 1 else ''}",
                inline=False,
            )

        if is_ended:
            footer = f"💙 SONDAGGIO CHIUSO  •  {total} voto{'i' if total != 1 else ''}"
        else:
            end_at = data.get("end_at")
            closing = f"  •  Chiude <t:{int(datetime.fromisoformat(end_at).timestamp())}:R>" if end_at else ""
            footer = f"💙 {total} voto{'i' if total != 1 else ''}{closing}  •  Clicca un'opzione per votare"
        embed.set_footer(text=footer)
        return embed

    async def _poll_channel(self, interaction: discord.Interaction):
        configured_id = self.bot.cfg.get("poll_channel_id")
        if configured_id:
            try:
                channel_id = int(configured_id)
            except (TypeError, ValueError):
                return None
            channel = self.bot.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(channel_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    return None
            return channel
        return interaction.channel

    async def create_poll(
        self,
        interaction: discord.Interaction,
        title: str,
        question: str,
        options: list[str],
        duration_hours: int,
        color_hex: str,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        if interaction.guild is None:
            await interaction.edit_original_response(content="🌊 I sondaggi si possono creare solo in un server.")
            return
        if len(title) > 200 or len(question) > 1000 or any(len(option) > 80 for option in options):
            await interaction.edit_original_response(
                content="🌊 Titolo max 200 caratteri, domanda max 1.000, ogni opzione max 80."
            )
            return

        color = self._color(color_hex)
        if color is None:
            await interaction.edit_original_response(
                content="🌊 Inserisci un colore esadecimale valido, ad esempio `#172C53`."
            )
            return

        options = [option.strip() for option in options if option and option.strip()]
        if len(options) < 2:
            await interaction.edit_original_response(content="🌊 Servono almeno due opzioni non vuote.")
            return
        if len(set(option.casefold() for option in options)) != len(options):
            await interaction.edit_original_response(content="🌊 Le opzioni del sondaggio devono essere diverse.")
            return

        channel = await self._poll_channel(interaction)
        if not isinstance(channel, discord.TextChannel):
            await interaction.edit_original_response(
                content="🌊 Canale testuale non trovato. Usa `/sondaggio` in un canale testuale o imposta `poll_channel_id`."
            )
            return

        end_at = datetime.now(timezone.utc) + timedelta(hours=duration_hours)
        data = {
            "title": title.strip(),
            "question": question.strip(),
            "options": options,
            "votes": {},
            "author_id": interaction.user.id,
            "channel_id": channel.id,
            "ended": False,
            "end_at": end_at.isoformat(),
            "color": f"#{color.value:06X}",
        }
        try:
            message = await channel.send(embed=self._embed(data))
            self.polls[str(message.id)] = data
            self._save()
            view = PollView(message.id, options)
            await message.edit(view=view)
            self.bot.add_view(view, message_id=message.id)
        except discord.HTTPException as exc:
            LOG.warning("Creazione sondaggio fallita: %s", exc)
            await interaction.edit_original_response(
                content="🌊 Impossibile pubblicare il sondaggio. Controlla i permessi del bot nel canale."
            )
            return

        self.tasks[message.id] = asyncio.create_task(
            self._auto_end(message.id, duration_hours * 3600)
        )
        await interaction.edit_original_response(
            content=f"💙 Sondaggio attivo in {channel.mention}: {message.jump_url}"
        )

    async def cast_vote(self, interaction: discord.Interaction, message_id: int, choice: int) -> None:
        data = self.polls.get(str(message_id))
        if data is None or data.get("ended"):
            await interaction.response.send_message("🌊 Questo sondaggio è terminato o non disponibile.", ephemeral=True)
            return
        if choice < 0 or choice >= len(data["options"]):
            await interaction.response.send_message("🌊 Questa opzione non è più disponibile.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        previous = data["votes"].get(str(interaction.user.id))
        data["votes"][str(interaction.user.id)] = choice
        self._save()

        try:
            if interaction.message:
                await interaction.message.edit(
                    embed=self._embed(data),
                    view=PollView(message_id, data["options"]),
                )
        except discord.HTTPException as exc:
            LOG.warning("Aggiornamento sondaggio dopo il voto fallito: %s", exc)

        if previous == choice:
            reply = f"💙 Hai già votato **{data['options'][choice]}**."
        elif previous is not None:
            reply = f"⚓ Il tuo voto è stato cambiato in **{data['options'][choice]}**."
        else:
            reply = f"💙 Voto registrato: **{data['options'][choice]}**."
        await interaction.followup.send(reply, ephemeral=True)

    async def _auto_end(self, message_id: int, delay: float) -> None:
        try:
            await asyncio.sleep(max(1, delay))
            await self._finish_poll(message_id)
        except asyncio.CancelledError:
            pass
        except Exception:
            LOG.exception("Chiusura automatica del sondaggio %s fallita", message_id)

    async def _finish_poll(self, message_id: int) -> None:
        data = self.polls.get(str(message_id))
        if not data or data.get("ended"):
            return
        data["ended"] = True
        self._save()

        try:
            channel = self.bot.get_channel(data["channel_id"])
            if channel is None:
                channel = await self.bot.fetch_channel(data["channel_id"])
            if isinstance(channel, discord.TextChannel):
                message = await channel.fetch_message(message_id)
                await message.edit(
                    embed=self._embed(data, ended=True),
                    view=PollView(message_id, data["options"], ended=True),
                )
        except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
            LOG.warning("Impossibile chiudere il sondaggio %s: %s", message_id, exc)

        task = self.tasks.pop(message_id, None)
        if task and task is not asyncio.current_task():
            task.cancel()

    @app_commands.command(name="sondaggio", description="Crea un sondaggio personalizzato di Navy")
    @command_allowed("sondaggio")
    @app_commands.describe(
        title="Titolo del sondaggio",
        question="Domanda del sondaggio",
        option_one="Prima opzione",
        option_two="Seconda opzione",
        option_three="Terza opzione (opzionale)",
        option_four="Quarta opzione (opzionale)",
        duration_hours="Durata del voto in ore (1–168)",
        color_hex="Colore dell'embed in hex, ad esempio #172C53",
    )
    async def poll(
        self,
        interaction: discord.Interaction,
        title: str,
        question: str,
        option_one: str,
        option_two: str,
        option_three: str | None = None,
        option_four: str | None = None,
        duration_hours: app_commands.Range[int, 1, 168] = 24,
        color_hex: str = "#172C53",
    ) -> None:
        await self.create_poll(
            interaction,
            title,
            question,
            [option_one, option_two, option_three or "", option_four or ""],
            duration_hours,
            color_hex,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PollsCog(bot))
