"""Automatic thank-you and heart reaction when a member boosts Navy."""

from __future__ import annotations

import logging

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.boost")
BOOST_CHANNEL_ID = 1584601586582163627
HEART = "❤️"

BOOST_TYPES = {
    discord.MessageType.premium_guild_subscription,
    discord.MessageType.premium_guild_tier_1,
    discord.MessageType.premium_guild_tier_2,
    discord.MessageType.premium_guild_tier_3,
}


class BoostCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.thanks_sent: set[tuple[int, str]] = set()

    async def _channel(self):
        channel = self.bot.get_channel(BOOST_CHANNEL_ID)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(BOOST_CHANNEL_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("Could not access the boost channel: %s", exc)
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def _react_to_boost_message(self, channel: discord.TextChannel, member: discord.Member) -> None:
        names = {member.name.casefold(), member.display_name.casefold()}
        try:
            async for message in channel.history(limit=30):
                if message.type not in BOOST_TYPES:
                    continue
                content = message.content.casefold()
                if any(name in content for name in names if name):
                    await message.add_reaction(HEART)
                    return
        except discord.HTTPException as exc:
            LOG.warning("Could not react to the boost message: %s", exc)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.premium_since is not None or after.premium_since is None:
            return

        key = (after.id, str(after.premium_since))
        if key in self.thanks_sent:
            return
        self.thanks_sent.add(key)

        channel = await self._channel()
        if channel is None:
            return

        await self._react_to_boost_message(channel, after)

        embed = Embed(
            title="Thank you for the boost",
            description=f"Thank you for the boost, {after.mention}! 💙",
            color=NAVY,
        )
        embed.set_footer(text="Navy • We appreciate the support")
        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=[after], roles=False, everyone=False),
            )
        except discord.HTTPException as exc:
            LOG.warning("Could not send boost thank-you: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(BoostCog(bot))
