"""One reaction-role message that adds and removes the Verified role."""

from __future__ import annotations

import logging

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.verify")

VERIFY_ROLE_ID = 1584244912503787721
VERIFY_CHANNEL_ID = 1584595177165819934
LEGACY_VERIFY_CHANNEL_IDS = (1584602868248485908, 1584256028659421346)
VERIFY_EMOJI = "⚓"
VERIFY_MESSAGE = "React with ⚓ to get verified and unlock the rest of Navy."


class VerifyCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.message_id: int | None = None
        self._posted = False

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._posted:
            return
        self._posted = True
        await self._post_message()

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
                        and message.embeds[0].title == "⚓ Get Verified"
                    ):
                        await message.delete()
            except discord.HTTPException as exc:
                LOG.warning("Could not clean old verification message in %s: %s", channel_id, exc)

    async def _post_message(self) -> None:
        await self._cleanup_legacy()
        channel = self.bot.get_channel(VERIFY_CHANNEL_ID)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(VERIFY_CHANNEL_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("Could not access verification channel: %s", exc)
                return
        if not isinstance(channel, discord.TextChannel):
            LOG.error("Verification channel %s is not a text channel", VERIFY_CHANNEL_ID)
            return

        embed = Embed(
            title="⚓ Get Verified",
            description=VERIFY_MESSAGE,
            color=NAVY,
        )

        try:
            async for message in channel.history(limit=30):
                if (
                    message.author == self.bot.user
                    and message.embeds
                    and message.embeds[0].title == embed.title
                ):
                    # Refresh the embed so the old footer disappears.
                    await message.edit(embed=embed)
                    if not any(
                        str(reaction.emoji) == VERIFY_EMOJI and reaction.me
                        for reaction in message.reactions
                    ):
                        await message.add_reaction(VERIFY_EMOJI)
                    self.message_id = message.id
                    return
            message = await channel.send(embed=embed)
            await message.add_reaction(VERIFY_EMOJI)
            self.message_id = message.id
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
