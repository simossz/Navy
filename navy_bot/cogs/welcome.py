"""Automatic Navy welcome embeds for new members."""

from __future__ import annotations

import logging

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.welcome")
WELCOME_CHANNEL_ID = 1584595177165819934
RULES_CHANNEL_URL = "https://discord.com/channels/1584242140387483739/1584255901584597042"
ROLES_CHANNEL_URL = "https://discord.com/channels/1584242140387483739/1584255972300562482"
UPDATES_CHANNEL_URL = "https://discord.com/channels/1584242140387483739/1584255979602845927"
SUPPORT_CHANNEL_URL = "https://discord.com/channels/1584242140387483739/1584595177165819934"


class WelcomeCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        channel = self.bot.get_channel(WELCOME_CHANNEL_ID)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(WELCOME_CHANNEL_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("Could not find or access the welcome channel: %s", exc)
                return

        if not isinstance(channel, discord.TextChannel):
            LOG.error("Configured welcome channel %s is not a text channel", WELCOME_CHANNEL_ID)
            return

        embed = Embed(
            title="⚓ Welcome aboard Navy!",
            description=(
                f"A warm welcome to {member.mention}! 💙\n\n"
                "We’re glad you’ve joined the crew. Take a moment to explore the community and make yourself at home."
            ),
            color=NAVY,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_author(name="NAVY  •  WELCOME ABOARD")
        if member.guild.icon:
            embed.set_author(name="NAVY  •  WELCOME ABOARD", icon_url=member.guild.icon.url)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(
            name="🌊 Start here",
            value=(
                f"[📜 Read the server rules]({RULES_CHANNEL_URL})\n"
                f"[🎭 Choose your roles]({ROLES_CHANNEL_URL})\n"
                f"[📢 Check the latest updates]({UPDATES_CHANNEL_URL})"
            ),
            inline=False,
        )
        embed.add_field(
            name="🆘 Need support?",
            value=f"[Visit the support channel]({SUPPORT_CHANNEL_URL}) and the team will help you.",
            inline=False,
        )
        embed.set_footer(text="💙 NAVY  •  BE KIND, HAVE FUN, STAY AWHILE")

        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=False, everyone=False),
            )
        except discord.HTTPException as exc:
            LOG.warning("Could not send welcome message for %s: %s", member.id, exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(WelcomeCog(bot))
