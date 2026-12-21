"""One reaction-role message that adds and removes the Verified role.

The posted message ID is stored on disk so restarts do not re-post or edit it.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.verify")

VERIFY_CHANNEL_ID = 1584602868248485908
LEGACY_VERIFY_CHANNEL_IDS = (1584595177165819934, 1584256028659421346)
VERIFY_ROLE_ID = 1584244912503787721
VERIFY_EMOJI = "⚓"
VERIFY_MESSAGE = "React with ⚓ to get verified and unlock the rest of Navy."
VERIFY_TITLE = "⚓ Get Verified"
STATE_PATH = Path(__file__).resolve().parents[2] / "data" / "verify.json"


class VerifyCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.message_id: int | None = None
        self._posted = False

    def _load_state(self) -> int | None:
        try:
            if STATE_PATH.exists():
                data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
                value = data.get("message_id")
                return int(value) if value else None
        except (OSError, ValueError, TypeError):
            LOG.warning("Could not read saved verification message ID")
        return None

    def _save_state(self) -> None:
        try:
            STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            STATE_PATH.write_text(
                json.dumps({"message_id": self.message_id}, indent=2), encoding="utf-8"
            )
        except OSError:
            LOG.warning("Could not save verification message ID")

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._posted:
            return
        self._posted = True
        await self._post_message()

    async def _channel(self):
        channel = self.bot.get_channel(VERIFY_CHANNEL_ID)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(VERIFY_CHANNEL_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("Could not access verification channel: %s", exc)
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def _cleanup_legacy(self) -> None:
        for channel_id in LEGACY_VERIFY_CHANNEL_IDS:
            channel = self.bot.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(channel_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    continue
            if not isinstance(channel, discord.TextChannel):
                continue
            try:
                async for message in channel.history(limit=30):
                    if (
                        message.author == self.bot.user
                        and message.embeds
                        and message.embeds[0].title == VERIFY_TITLE
                    ):
                        await message.delete()
            except discord.HTTPException as exc:
                LOG.warning("Could not clean old verification message in %s: %s", channel_id, exc)

    async def _post_message(self) -> None:
        await self._cleanup_legacy()
        channel = await self._channel()
        if channel is None:
            return

        saved_id = self._load_state()
        if saved_id:
            try:
                await channel.fetch_message(saved_id)
                # The message still exists: leave it completely untouched.
                self.message_id = saved_id
                return
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

        embed = Embed(title=VERIFY_TITLE, description=VERIFY_MESSAGE, color=NAVY)

        # Adopt an existing message once and fix its embed, then remember it.
        try:
            async for message in channel.history(limit=30):
                if (
                    message.author == self.bot.user
                    and message.embeds
                    and message.embeds[0].title == VERIFY_TITLE
                ):
                    await message.edit(embed=embed)
                    if not any(
                        str(reaction.emoji) == VERIFY_EMOJI and reaction.me
                        for reaction in message.reactions
                    ):
                        await message.add_reaction(VERIFY_EMOJI)
                    self.message_id = message.id
                    self._save_state()
                    return
        except discord.HTTPException as exc:
            LOG.warning("Could not check existing verification message: %s", exc)

        try:
            message = await channel.send(embed=embed)
            await message.add_reaction(VERIFY_EMOJI)
            self.message_id = message.id
            self._save_state()
        except discord.HTTPException as exc:
            LOG.warning("Could not post verification message: %s", exc)

    def _is_verify_reaction(self, payload: discord.RawReactionActionEvent) -> bool:
        return (
            self.message_id is not None
            and payload.message_id == self.message_id
            and str(payload.emoji) == VERIFY_EMOJI
            and payload.user_id != self.bot.user.id
        )

    def _target(self, payload: discord.RawReactionActionEvent):
        guild = self.bot.get_guild(self.bot.guild_id) if self.bot.guild_id else None
        if guild is None:
            return None, None
        return guild.get_member(payload.user_id), guild.get_role(VERIFY_ROLE_ID)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if not self._is_verify_reaction(payload):
            return
        member, role = self._target(payload)
        if member is None or role is None:
            LOG.warning("Could not verify member: member=%s role=%s", member, role)
            return
        if role in member.roles:
            return
        try:
            await member.add_roles(role, reason="Navy verification reaction")
        except discord.Forbidden:
            LOG.error("Cannot assign Verified role — move my role above it")
        except discord.HTTPException as exc:
            LOG.warning("Could not assign Verified role: %s", exc)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        if not self._is_verify_reaction(payload):
            return
        member, role = self._target(payload)
        if member is None or role is None or role not in member.roles:
            return
        try:
            await member.remove_roles(role, reason="Navy verification reaction removed")
        except discord.Forbidden:
            LOG.error("Cannot remove Verified role — move my role above it")
        except discord.HTTPException as exc:
            LOG.warning("Could not remove Verified role: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VerifyCog(bot))
