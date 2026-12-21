"""One public slash command for customizable, interactive Navy polls."""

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

from navy_bot.utils import NAVY, can_use_commands

LOG = logging.getLogger("navy.polls")
STORE = Path(__file__).resolve().parents[2] / "data" / "polls.json"
EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣")


class PollView(discord.ui.View):
    """Persistent vote buttons for one poll message."""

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
                        "🌊 Polls are temporarily unavailable. Please try again shortly.",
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
            LOG.exception("Could not load saved polls")
        return {}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.polls, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("Could not save poll data")

    async def cog_load(self) -> None:
        for key, data in self.polls.items():
            try:
                message_id = int(key)
                data.setdefault("title", "Navy Community Poll")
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
                LOG.warning("Skipping invalid saved poll %s", key)
        LOG.info("Restored %d polls", len(self.polls))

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
            title=f"⚓ {data.get('title', 'Navy Community Poll')}",
            description=data["question"],
            color=color,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_author(name="NAVY  •  COMMUNITY POLL")

        for index, option in enumerate(data["options"]):
            count = counts[index]
            percent = round(count / total * 100) if total else 0
            embed.add_field(
                name=f"{EMOJIS[index]}  {option}",
                value=f"`{self._bar(percent)}` **{percent}%**  ·  {count} vote{'s' if count != 1 else ''}",
                inline=False,
            )

        if is_ended:
            footer = f"💙 POLL CLOSED  •  {total} vote{'s' if total != 1 else ''}"
        else:
            end_at = data.get("end_at")
            closing = f"  •  Closes <t:{int(datetime.fromisoformat(end_at).timestamp())}:R>" if end_at else ""
            footer = f"💙 {total} vote{'s' if total != 1 else ''}{closing}  •  Click an option to vote"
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
            await interaction.edit_original_response(content="🌊 Polls can only be created inside a server.")
            return
        if len(title) > 200 or len(question) > 1000 or any(len(option) > 80 for option in options):
            await interaction.edit_original_response(
                content="🌊 Keep the title under 200 characters, the question under 1,000, and each option under 80."
            )
            return

        color = self._color(color_hex)
        if color is None:
            await interaction.edit_original_response(
                content="🌊 Enter a valid hex color, such as `#172C53`."
            )
            return

        options = [option.strip() for option in options if option and option.strip()]
        if len(options) < 2:
            await interaction.edit_original_response(content="🌊 A poll needs at least two non-empty options.")
            return
        if len(set(option.casefold() for option in options)) != len(options):
            await interaction.edit_original_response(content="🌊 Please make each poll option unique.")
            return

        channel = await self._poll_channel(interaction)
        if not isinstance(channel, discord.TextChannel):
            await interaction.edit_original_response(
                content="🌊 I couldn't find a text channel for this poll. Run `/poll` in a text channel or set `poll_channel_id`."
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
            LOG.warning("Could not create poll: %s", exc)
            await interaction.edit_original_response(
                content="🌊 I couldn't post the poll. Check that I can view and send messages in the channel."
            )
            return

        self.tasks[message.id] = asyncio.create_task(
            self._auto_end(message.id, duration_hours * 3600)
        )
        await interaction.edit_original_response(
            content=f"💙 Your poll is live in {channel.mention}: {message.jump_url}"
        )

    async def cast_vote(self, interaction: discord.Interaction, message_id: int, choice: int) -> None:
        data = self.polls.get(str(message_id))
        if data is None or data.get("ended"):
            await interaction.response.send_message("🌊 This poll has ended or is unavailable.", ephemeral=True)
            return
        if choice < 0 or choice >= len(data["options"]):
            await interaction.response.send_message("🌊 That poll option is no longer available.", ephemeral=True)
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
            LOG.warning("Could not refresh poll after a vote: %s", exc)

        if previous == choice:
            reply = f"💙 Your vote for **{data['options'][choice]}** is already counted."
        elif previous is not None:
            reply = f"⚓ Your vote has been changed to **{data['options'][choice]}**."
        else:
            reply = f"💙 Vote counted: **{data['options'][choice]}**."
        await interaction.followup.send(reply, ephemeral=True)

    async def _auto_end(self, message_id: int, delay: float) -> None:
        try:
            await asyncio.sleep(max(1, delay))
            await self._finish_poll(message_id)
        except asyncio.CancelledError:
            pass
        except Exception:
            LOG.exception("Could not automatically close poll %s", message_id)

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
            LOG.warning("Could not close poll %s: %s", message_id, exc)

        task = self.tasks.pop(message_id, None)
        if task and task is not asyncio.current_task():
            task.cancel()

    @app_commands.command(name="poll", description="Create a customizable Navy poll embed")
    @can_use_commands()
    @app_commands.describe(
        title="Title shown at the top of the poll embed",
        question="The question or description for your poll",
        option_one="First choice",
        option_two="Second choice",
        option_three="Optional third choice",
        option_four="Optional fourth choice",
        duration_hours="How long voting stays open (1–168 hours)",
        color_hex="Embed accent color in hex, for example #172C53",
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
