"""Candidature staff: una domanda alla volta in privato, poi embed di revisione."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import discord
from discord import Embed
from discord.ext import commands

from navy_bot import settings
from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.candidature")
CHANNEL_ID = 1584628677583577190
REVIEW_CHANNEL_ID = 1584628785699880980
STORE = Path(__file__).resolve().parents[2] / "data" / "applications.json"
PANEL_TITLE = "⚓ Candidature Staff"

DEFAULT_QUESTIONS = [
    "Ti piace il colore navy? (Sì, lo adoro / Va bene / Non proprio — e perché?)",
    "Perché vuoi diventare membro dello staff di Navy?",
    "Da quanto tempo sei nel server e cosa ti ha fatto restare?",
    "Hai esperienza come moderatore o nello staff, se sì quale?",
    "Un membro continua a infrangere le regole dopo diversi avvisi. Cosa fai?",
    "Due membri iniziano una discussione accesa in un canale pubblico. Qual è il tuo primo passo?",
    "Come resti imparziale quando a sbagliare è un tuo amico?",
    "Cosa significa «rispetto» per te in una community online?",
    "Come gestiresti spam, un raid o l'abuso dei ruoli ping?",
    "Vedi un altro membro dello staff commettere un errore in pubblico. Cosa fai?",
    "Quanto tempo puoi dedicare realisticamente al server ogni settimana?",
    "Ti senti a tuo agio nell'usare ticket, log e comandi del bot per gestire le segnalazioni?",
    "Qual è una cosa che miglioreresti di Navy?",
    "Ti impegni a mantenere riservate le conversazioni e i log dello staff?",
]


def questions() -> list[str]:
    return [str(q) for q in settings.get("applications.questions", DEFAULT_QUESTIONS)]


PANEL_EMBED = Embed(
    title=PANEL_TITLE,
    description=(
        "Vuoi aiutare a gestire Navy? Premi **Candidati per lo Staff** per iniziare.\n\n"
        "Riceverai una domanda alla volta, in privato. Rispondi onestamente e in italiano."
    ),
    color=NAVY,
)


class ApplyView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Candidati per lo Staff",
        emoji="⚓",
        style=discord.ButtonStyle.primary,
        custom_id="navy:apply:start",
    )
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog = interaction.client.get_cog("ApplicationsCog")
        if cog is None:
            await interaction.response.send_message("🌊 Le candidature non sono disponibili.", ephemeral=True)
            return
        await cog.start(interaction)


class QuestionView(discord.ui.View):
    def __init__(self, cog: "ApplicationsCog", user_id: int, index: int) -> None:
        super().__init__(timeout=900)
        self.cog = cog
        self.user_id = user_id
        self.index = index

    @discord.ui.button(label="Rispondi", emoji="✏️", style=discord.ButtonStyle.primary)
    async def answer(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("⚓ Questa candidatura non è tua.", ephemeral=True)
            return
        await interaction.response.send_modal(AnswerModal(self.cog, self.user_id, self.index))

    async def on_timeout(self) -> None:
        self.cog.pending.pop(self.user_id, None)


class AnswerModal(discord.ui.Modal, title="⚓ La tua risposta"):
    def __init__(self, cog: "ApplicationsCog", user_id: int, index: int) -> None:
        super().__init__()
        self.cog = cog
        self.user_id = user_id
        self.index = index
        self.answer = discord.ui.TextInput(
            label="La tua risposta",
            placeholder="Scrivi qui la tua risposta…",
            max_length=1000,
            required=True,
        )
        self.add_item(self.answer)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        answers = self.cog.pending.setdefault(self.user_id, {})
        answers[self.index] = str(self.answer.value).strip()
        next_index = self.index + 1
        if next_index < len(questions()):
            await interaction.response.defer(ephemeral=True)
            await self.cog.ask(interaction, self.user_id, next_index, followup=True)
        else:
            await self.cog.submit(interaction, self.user_id, answers)


class ApplicationsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.pending: dict[int, dict[int, str]] = {}
        self.data: dict = self._load()
        self.panel_id: int | None = self.data.get("panel_id")
        self._posted = False

    @staticmethod
    def _load() -> dict:
        try:
            if STORE.exists():
                loaded = json.loads(STORE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    loaded.setdefault("panel_id", None)
                    loaded.setdefault("applications", {})
                    return loaded
        except (OSError, ValueError):
            LOG.exception("[CANDIDATURE] Impossibile caricare applications.json")
        return {"panel_id": None, "applications": {}}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("[CANDIDATURE] Impossibile salvare applications.json")

    async def cog_load(self) -> None:
        self.bot.add_view(ApplyView())

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._posted:
            return
        self._posted = True
        await self._post_panel()

    @property
    def panel_channel_id(self) -> int:
        return int(settings.get("channels.applications_panel", CHANNEL_ID))

    @property
    def review_channel_id(self) -> int:
        return int(settings.get("channels.applications_review", REVIEW_CHANNEL_ID))

    async def on_settings_changed(self) -> None:
        if self.panel_id:
            try:
                channel = await self._channel(self.panel_channel_id)
                if channel:
                    await channel.fetch_message(self.panel_id)
                    return
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass
        self.panel_id = None
        await self._post_panel()

    async def _channel(self, channel_id: int = CHANNEL_ID):
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("[CANDIDATURE] Canale %s non accessibile: %s", channel_id, exc)
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def _post_panel(self) -> None:
        channel = await self._channel(self.panel_channel_id)
        if channel is None:
            return
        if self.panel_id:
            try:
                await channel.fetch_message(self.panel_id)
                return
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass
        try:
            async for message in channel.history(limit=30):
                if (
                    message.author == self.bot.user
                    and message.embeds
                    and message.embeds[0].title == PANEL_TITLE
                ):
                    await message.edit(embed=PANEL_EMBED, view=ApplyView())
                    self.panel_id = message.id
                    self.data["panel_id"] = message.id
                    self._save()
                    return
            message = await channel.send(embed=PANEL_EMBED, view=ApplyView())
            self.panel_id = message.id
            self.data["panel_id"] = message.id
            self._save()
            LOG.info("[CANDIDATURE] Pannello pronto in #%s", channel.name)
        except discord.HTTPException as exc:
            LOG.warning("[CANDIDATURE] Impossibile pubblicare il pannello: %s", exc)

    async def ask(self, interaction: discord.Interaction, user_id: int, index: int, *, followup: bool = False) -> None:
        items = questions()
        content = f"**Domanda {index + 1} di {len(items)}**\n\n{items[index]}"
        view = QuestionView(self, user_id, index)
        if followup:
            await interaction.followup.send(content=content, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(content=content, view=view, ephemeral=True)

    async def start(self, interaction: discord.Interaction) -> None:
        user_id = interaction.user.id
        existing = self.data["applications"].get(str(user_id))
        if existing and existing.get("status") == "pending":
            await interaction.response.send_message(
                "⚓ Hai già una candidatura in valutazione.", ephemeral=True
            )
            return
        if user_id in self.pending:
            await interaction.response.send_message(
                "💙 Hai una candidatura in corso: rispondi all'ultima domanda per continuare.", ephemeral=True
            )
            return
        self.pending[user_id] = {}
        await self.ask(interaction, user_id, 0)

    async def submit(
        self, interaction: discord.Interaction, user_id: int, answers: dict[int, str]
    ) -> None:
        self.pending.pop(user_id, None)
        items = questions()
        if len(answers) < len(items):
            await interaction.response.send_message(
                "🌊 Mancano alcune risposte. Riprova a candidarti.", ephemeral=True
            )
            return

        member = interaction.user
        embed = Embed(
            title=f"⚓ Candidatura Staff • {member}",
            description=f"Inviata da {member.mention} (`{user_id}`)",
            color=NAVY,
        )
        for index, question in enumerate(items):
            embed.add_field(
                name=f"{index + 1}. {question[:200]}",
                value=answers.get(index, "—")[:1024] or "—",
                inline=False,
            )
        embed.set_footer(text="Navy • Candidature staff")

        channel = await self._channel(self.review_channel_id)
        target = channel or interaction.channel
        try:
            message = await target.send(embed=embed)  # type: ignore[union-attr]
        except discord.HTTPException as exc:
            LOG.warning("[CANDIDATURE] Invio candidatura fallito: %s", exc)
            await interaction.response.send_message(
                "🌊 Non sono riuscito a inviare la candidatura. Contatta lo staff.", ephemeral=True
            )
            return

        self.data["applications"][str(user_id)] = {"status": "pending", "message_id": message.id}
        self._save()
        LOG.info("[CANDIDATURE] Ricevuta da %s (%s)", member, user_id)
        await interaction.response.send_message(
            f"💙 Candidatura inviata: {message.jump_url}", ephemeral=True
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ApplicationsCog(bot))
