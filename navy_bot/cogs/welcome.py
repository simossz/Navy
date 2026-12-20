"""Member welcome and departure messages with optional auto-role."""

from __future__ import annotations

import logging

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, find_channel

LOG = logging.getLogger("navy.welcome")


class WelcomeCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _channel(self):
        key = self.bot.cfg.get("welcome_channel", "general")
        return find_channel(self.bot.get_guild(self.bot.guild_id), key)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        channel = self._channel()
        roles = find_channel(member.guild, "roles")
        rules = find_channel(member.guild, "rules")
        if channel:
            embed = Embed(
                title="⚓ Welcome aboard Navy!",
                description=(
                    f"Welcome, {member.mention}! Start with our community rules, then visit "
                    f"{roles.mention if roles else '#roles'} to choose your roles."
                ),
                color=NAVY,
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            if rules:
                embed.add_field(name="🌊 First stop", value=f"[Read the rules]({rules.jump_url})", inline=False)
            embed.set_footer(text="💙 NAVY  •  GLAD TO HAVE YOU HERE")
            await channel.send(embed=embed)

        role_name = str(self.bot.cfg.get("welcome_role", "")).strip()
        if role_name:
            role = discord.utils.get(member.guild.roles, name=role_name)
            if role:
                try:
                    await member.add_roles(role, reason="Navy welcome auto-role")
                except discord.HTTPException as exc:
                    LOG.warning("Welcome auto-role failed: %s", exc)

        try:
            description = "Read the community rules, choose your roles, and make yourself at home."
            if rules:
                description += f"\n\n[Read the rules]({rules.jump_url})"
            await member.send(embed=Embed(
                title="⚓ Welcome to Navy",
                description=description,
                color=NAVY,
            ).set_footer(text="💙 NAVY  •  WELCOME ABOARD"))
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        channel = self._channel()
        if channel:
            await channel.send(embed=Embed(
                title="🌊 Farewell",
                description=f"**{member}** has left Navy. Wishing them all the best.",
                color=NAVY,
            ).set_footer(text="⚓ NAVY  •  UNTIL NEXT TIME"))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(WelcomeCog(bot))
