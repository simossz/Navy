"""Interactive polls in 📊・polls."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, find_channel, has_staff, is_staff

LOG = logging.getLogger("navy.polls")
STORE = Path(__file__).resolve().parents[2] / "data" / "polls.json"
EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣")


class PollModal(discord.ui.Modal, title="Create a poll"):
    question = discord.ui.TextInput(label="Question", min_length=5, max_length=200)
    option1 = discord.ui.TextInput(label="Option 1", max_length=100)
    option2 = discord.ui.TextInput(label="Option 2", max_length=100)
    option3 = discord.ui.TextInput(label="Option 3 (optional)", required=False, max_length=100)
    option4 = discord.ui.TextInput(label="Option 4 (optional)", required=False, max_length=100)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("PollsCog")
        if cog is None:
            await interaction.response.send_message("🌊 Polls are currently unavailable.", ephemeral=True)
            return
        options = [
            str(field.value).strip()
            for field in (self.option1, self.option2, self.option3, self.option4)
            if field.value and str(field.value).strip()
        ]
        await cog.create(interaction, str(self.question.value).strip(), options, None)


class PollView(discord.ui.View):
    def __init__(self, message_id: int, options: list[str], ended: bool = False) -> None:
        super().__init__(timeout=None)
        for index, label in enumerate(options):
            button = discord.ui.Button(
                label=label[:75], emoji=EMOJIS[index], style=discord.ButtonStyle.primary,
                custom_id=f"navy:poll:{message_id}:vote:{index}", disabled=ended, row=min(index // 2, 1),
            )

            async def vote_callback(interaction: discord.Interaction, choice=index):
                cog = interaction.client.get_cog("PollsCog")
                if cog:
                    await cog.vote(interaction, message_id, choice)

            button.callback = vote_callback
            self.add_item(button)

        end_button = discord.ui.Button(
            label="End poll", emoji="⚓", style=discord.ButtonStyle.secondary,
            custom_id=f"navy:poll:{message_id}:end", disabled=ended, row=2,
        )

        async def end_callback(interaction: discord.Interaction):
            cog = interaction.client.get_cog("PollsCog")
            if cog:
                await cog.finish(interaction, message_id)

        end_button.callback = end_callback
        self.add_item(end_button)


class PollsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.polls: dict[str, dict] = self._load()
        self.tasks: dict[int, asyncio.Task] = {}

    @staticmethod
    def _load() -> dict[str, dict]:
        try:
            if STORE.exists():
                return json.loads(STORE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            LOG.warning("Could not read polls.json")
        return {}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.polls, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            LOG.warning("Could not save polls.json: %s", exc)

    async def cog_load(self) -> None:
        for key, data in self.polls.items():
            message_id = int(key)
            ended = bool(data.get("ended"))
            self.bot.add_view(PollView(message_id, data["options"], ended), message_id=message_id)
            if not ended and data.get("end_at"):
                remaining = (datetime.fromisoformat(data["end_at"]) - datetime.now(timezone.utc)).total_seconds()
                self.tasks[message_id] = asyncio.create_task(self._auto_end(message_id, remaining))
        LOG.info("Loaded %d saved polls", len(self.polls))

    def _guild(self):
        return self.bot.get_guild(self.bot.guild_id)

    def _embed(self, data: dict, results: bool = False) -> Embed:
        votes = data.get("votes", {})
        counts: dict[int, int] = {}
        for choice in votes.values():
            counts[int(choice)] = counts.get(int(choice), 0) + 1
        lines = []
        for index, option in enumerate(data["options"]):
            if results:
                count = counts.get(index, 0)
                percent = round(count / len(votes) * 100) if votes else 0
                lines.append(f"{EMOJIS[index]} **{option}** — {count} vote(s) ({percent}%)")
            else:
                lines.append(f"{EMOJIS[index]} {option}")
        embed = Embed(
            title="⚓ Navy Community Poll",
            description=data["question"],
            color=NAVY,
        )
        embed.add_field(name="🌊 Choose an option", value="\n".join(lines), inline=False)
        embed.set_footer(
            text=f"💙 Poll ended • {len(votes)} vote(s)" if results else f"💙 {len(votes)} vote(s) • vote below"
        )
        return embed

    async def create(self, interaction: discord.Interaction, question: str, options: list[str], minutes: int | None) -> None:
        if len(options) < 2:
            await interaction.response.send_message("🌊 A poll needs at least two options.", ephemeral=True)
            return
        channel = find_channel(interaction.guild, "polls")
        if channel is None:
            await interaction.response.send_message("🌊 I couldn't find the polls channel.", ephemeral=True)
            return

        data = {
            "question": question,
            "options": options[:4],
            "votes": {},
            "author_id": interaction.user.id,
            "channel_id": channel.id,
            "ended": False,
            "end_at": (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat() if minutes else None,
        }
        message = await channel.send(embed=self._embed(data))
        self.polls[str(message.id)] = data
        self._save()
        view = PollView(message.id, data["options"])
        await message.edit(view=view)
        self.bot.add_view(view, message_id=message.id)
        if minutes:
            self.tasks[message.id] = asyncio.create_task(self._auto_end(message.id, minutes * 60))
        await interaction.response.send_message(f"⚓ Poll created: {message.jump_url}", ephemeral=True)

    async def vote(self, interaction: discord.Interaction, message_id: int, index: int) -> None:
        data = self.polls.get(str(message_id))
        if not data or data["ended"] or index >= len(data["options"]):
            await interaction.response.send_message("🌊 This poll is no longer available.", ephemeral=True)
            return
        previous = data["votes"].get(str(interaction.user.id))
        data["votes"][str(interaction.user.id)] = index
        self._save()
        label = data["options"][index]
        if previous == index:
            text = f"💙 Your vote for **{label}** is already recorded."
        elif previous is not None:
            text = f"⚓ Your vote has been changed to **{label}**."
        else:
            text = f"💙 Vote recorded: **{label}**."
        await interaction.response.send_message(text, ephemeral=True)

    async def finish(self, interaction: discord.Interaction, message_id: int) -> None:
        data = self.polls.get(str(message_id))
        if not data or data["ended"]:
            await interaction.response.send_message("🌊 This poll has already ended.", ephemeral=True)
            return
        member = interaction.user
        if not isinstance(member, discord.Member) or not (has_staff(member) or member.id == data["author_id"]):
            await interaction.response.send_message("⚓ Only the poll author or a staff member can end this poll.", ephemeral=True)
            return
        await self._finalize(message_id)
        await interaction.response.send_message("💙 Poll ended.", ephemeral=True)

    async def _auto_end(self, message_id: int, delay: float) -> None:
        try:
            await asyncio.sleep(max(1, delay))
            await self._finalize(message_id)
        except asyncio.CancelledError:
            pass
        except Exception:
            LOG.exception("Automatic poll end failed for %s", message_id)

    async def _finalize(self, message_id: int) -> None:
        data = self.polls.get(str(message_id))
        if not data or data["ended"]:
            return
        data["ended"] = True
        self._save()
        guild = self._guild()
        channel = guild.get_channel(data["channel_id"]) if guild else None
        if isinstance(channel, discord.TextChannel):
            try:
                message = await channel.fetch_message(message_id)
                await message.edit(
                    embed=self._embed(data, results=True),
                    view=PollView(message_id, data["options"], ended=True),
                )
            except discord.HTTPException as exc:
                LOG.warning("Could not update poll results: %s", exc)
        task = self.tasks.pop(message_id, None)
        if task and task is not asyncio.current_task():
            task.cancel()

    @app_commands.command(name="poll", description="Create a poll in #polls")
    async def poll(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(PollModal())

    @app_commands.command(name="end-poll", description="End a poll by its message ID")
    @app_commands.describe(message_id="Poll message ID")
    @is_staff()
    async def end_poll(self, interaction: discord.Interaction, message_id: str):
        try:
            poll_id = int(message_id)
        except ValueError:
            await interaction.response.send_message("🌊 That message ID is not valid.", ephemeral=True)
            return
        if str(poll_id) not in self.polls:
            await interaction.response.send_message("🌊 I couldn't find that poll.", ephemeral=True)
            return
        await self._finalize(poll_id)
        await interaction.response.send_message("💙 Poll ended.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PollsCog(bot))
