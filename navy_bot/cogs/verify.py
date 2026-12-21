"""One simple reaction-role message that assigns the Verified role."""

from __future__ import annotations

import logging

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.verify")

# Replace these with the correct IDs from the user.
VERIFY_ROLE_ID = 1584244912503787721
VERIFY_CHANNEL_ID = 1584602868248485908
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

    async def _post_message(self) -> None:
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
        embed.set_footer(text="React with ⚓ to verify")

        try:
            async for message in channel.history(limit=30):
                if message.author == self.bot.user and message.embeds and message.embeds[0].title == embed.title:
                    await message.clear_reactions()
                    await message.add_reaction(VERIFY_EMOJI)
                    self.message_id = message.id
                    return
            message = await channel.send(embed=embed)
            await message.add_reaction(VERIFY_EMOJI)
            self.message_id = message.id
        except discord.HTTPException as exc:
            LOG.warning("Could not post verification message: %s", exc)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if self.message_id is None or payload.message_id != self.message_id:
            return
        if str(payload.emoji) != VERIFY_EMOJI:
            return
        if payload.user_id == self.bot.user.id:
            return

        guild = self.bot.get_guild(self.bot.guild_id) if self.bot.guild_id else None
        if guild is None:
            return
        member = guild.get_member(payload.user_id)
        role = guild.get_role(VERIFY_ROLE_ID)
        if member is None or role is None:
            LOG.warning("Verification role/member missing: role=%s member=%s", role, member)
            return
        if role in member.roles:
            return
        try:
            await member.add_roles(role, reason="Navy verification reaction")
        except discord.Forbidden:
            LOG.error("Cannot assign Verified role — move my role above it")
        except discord.HTTPException as exc:
            LOG.warning("Could not assign Verified role: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VerifyCog(bot))
