"""Ringraziamento automatico e reazione cuore per i boost di Navy."""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from navy_bot import settings

LOG = logging.getLogger("navy.boost")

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
        channel_id = settings.get("channels.boost", 1584601586582163627)
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("[BOOST] Canale %s non accessibile: %s", channel_id, exc)
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def _react_to_boost_message(self, channel: discord.TextChannel, member: discord.Member) -> None:
        emoji = settings.get("boost.emoji", "❤️")
        if not emoji:
            return
        names = {member.name.casefold(), member.display_name.casefold()}
        try:
            async for message in channel.history(limit=30):
                if message.type not in BOOST_TYPES:
                    continue
                content = message.content.casefold()
                if any(name in content for name in names if name):
                    await message.add_reaction(emoji)
                    return
        except discord.HTTPException as exc:
            LOG.warning("[BOOST] Reazione al messaggio di boost fallita: %s", exc)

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

        text = settings.get("boost.message", "⚓ Grazie per il boost, {user}! 💙")
        content = text.replace("{user}", after.mention)
        try:
            await channel.send(
                content,
                allowed_mentions=discord.AllowedMentions(users=[after], roles=False, everyone=False),
            )
            LOG.info("[BOOST] Ringraziato %s (%s) in #%s", after, after.id, channel.name)
        except discord.HTTPException as exc:
            LOG.warning("[BOOST] Invio del ringraziamento fallito: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(BoostCog(bot))
