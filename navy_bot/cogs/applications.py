"""Staff applications: persistent Apply button, multi-page form, review embeds."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.applications")
CHANNEL_ID = 1584628677583577190
REVIEW_CHANNEL_ID = 1584628785699880980
STORE = Path(__file__).resolve().parents[2] / "data" / "applications.json"
PANEL_TITLE = "⚓ Staff Applications"
PAGE_SIZE = 5

QUESTIONS = [
    "Do you like the navy color? (Yes, I love it / It's fine / Not really — and why?)",
    "Why do you want to become a staff member on Navy?",
    "How long have you been in the server, and what made you stay?",
    "What moderation or staff experience do you have, if any?",
    "A member keeps breaking the rules after several warnings. What do you do?",
    "Two members start a heated argument in a public channel. What is your first step?",
    "How do you stay fair when a friend is the one who broke a rule?",
    'What does "respect" mean to you in an online community?',
    "How would you handle spam, a raid, or someone abusing ping roles?",
    "You see another staff member make a mistake in public. What do you do?",
    "How much time can you realistically give to the server each week?",
    "Are you comfortable using tickets, logs, and bot commands to handle reports?",
    "What is one thing you would improve about Navy?",
    "Do you agree to keep staff conversations and logs confidential?",
]
TOTAL_PAGES = (len(QUESTIONS) + PAGE_SIZE - 1) // PAGE_SIZE

PANEL_EMBED = Embed(
    title=PANEL_TITLE,
    description=(
        "Want to help run Navy? Tap **Apply for Staff** below to fill in the application.\n\n"
        "Answer honestly and in English. The team will review your answers and reply here."
    ),
    color=NAVY,
)


class ApplyView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Apply for Staff",
        emoji="⚓",
        style=discord.ButtonStyle.primary,
        custom_id="navy:apply:start",
    )
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog: ApplicationsCog | None = interaction.client.get_cog("ApplicationsCog")  # type: ignore[assignment]
        if cog is None:
            await interaction.response.send_message("🌊 Applications are unavailable.", ephemeral=True)
            return
        await cog.start(interaction)


class ContinueView(discord.ui.View):
    def __init__(self, cog: "ApplicationsCog", user_id: int, next_page: int) -> None:
        super().__init__(timeout=900)
        self.cog = cog
        self.user_id = user_id
        self.next_page = next_page

    @discord.ui.button(label="Continue", emoji="➡️", style=discord.ButtonStyle.primary)
    async def continue_cb(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("⚓ This form is not yours.", ephemeral=True)
            return
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        await interaction.response.edit_message(view=self)
        await interaction.followup.send_modal(
            ApplicationModal(self.cog, self.user_id, self.next_page)
        )

    async def on_timeout(self) -> None:
        self.cog.pending.pop(self.user_id, None)


class ApplicationModal(discord.ui.Modal, title="Navy Staff Application"):
    def __init__(self, cog: "ApplicationsCog", user_id: int, page: int) -> None:
        super().__init__(title=f"⚓ Application • Part {page + 1}/{TOTAL_PAGES}")
        self.cog = cog
        self.user_id = user_id
        self.page = page
        start = page * PAGE_SIZE
        for offset, question in enumerate(QUESTIONS[start:start + PAGE_SIZE]):
            index = start + offset
            self.add_item(
                discord.ui.TextInput(
                    label=f"Question {index + 1}",
                    placeholder=question[:100],
                    custom_id=f"navy:apply:q:{index}",
                    max_length=1000,
                    required=True,
                )
            )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        answers = self.cog.pending.setdefault(self.user_id, {})
        for child in self.children:
            if isinstance(child, discord.ui.TextInput):
                index = int(child.custom_id.rsplit(":", 1)[1])
                answers[index] = str(child.value).strip()

        if self.page + 1 < TOTAL_PAGES:
            await interaction.response.send_message(
                f"💙 Part {self.page + 1} of {TOTAL_PAGES} saved. Continue when ready.",
                view=ContinueView(self.cog, self.user_id, self.page + 1),
                ephemeral=True,
            )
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
            LOG.exception("Could not load applications.json")
        return {"panel_id": None, "applications": {}}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("Could not save applications.json")

    async def cog_load(self) -> None:
        self.bot.add_view(ApplyView())

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._posted:
            return
        self._posted = True
        await self._post_panel()

    async def _channel(self, channel_id: int = CHANNEL_ID):
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("Could not access channel %s: %s", channel_id, exc)
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def _post_panel(self) -> None:
        channel = await self._channel()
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
        except discord.HTTPException as exc:
            LOG.warning("Could not post applications panel: %s", exc)

    async def start(self, interaction: discord.Interaction) -> None:
        user_id = interaction.user.id
        existing = self.data["applications"].get(str(user_id))
        if existing and existing.get("status") == "pending":
            await interaction.response.send_message(
                "⚓ You already have an application under review.", ephemeral=True
            )
            return
        if user_id in self.pending:
            await interaction.response.send_message(
                "💙 You have a form in progress — check your DMs to continue.", ephemeral=True
            )
            return
        self.pending[user_id] = {}
        await interaction.response.send_modal(ApplicationModal(self, user_id, 0))

    async def submit(
        self, interaction: discord.Interaction, user_id: int, answers: dict[int, str]
    ) -> None:
        self.pending.pop(user_id, None)
        if len(answers) < len(QUESTIONS):
            await interaction.response.send_message(
                "🌊 Some answers are missing. Please apply again.", ephemeral=True
            )
            return

        member = interaction.user
        embed = Embed(
            title=f"⚓ Staff Application • {member}",
            description=f"Submitted by {member.mention} (`{user_id}`)",
            color=NAVY,
        )
        for index, question in enumerate(QUESTIONS):
            value = answers.get(index, "—")
            embed.add_field(name=f"{index + 1}. {question[:200]}", value=value[:1024] or "—", inline=False)
        embed.set_footer(text="Navy • Staff applications")

        channel = await self._channel(REVIEW_CHANNEL_ID)
        target = channel or interaction.channel
        try:
            message = await target.send(embed=embed)  # type: ignore[union-attr]
        except discord.HTTPException as exc:
            LOG.warning("Could not post application: %s", exc)
            await interaction.response.send_message(
                "🌗 I couldn't submit your application. Please contact staff.", ephemeral=True
            )
            return

        self.data["applications"][str(user_id)] = {
            "status": "pending",
            "message_id": message.id,
        }
        self._save()
        await interaction.response.send_message(
            f"💙 Application submitted: {message.jump_url}", ephemeral=True
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ApplicationsCog(bot))
