"""Helpful community commands: ping, server info, rules, invite, and help."""

from __future__ import annotations

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, find_channel

HELP_TEXT = """
**⚓ Community**
`/ping` · `/server-info` · `/rules` · `/invite`

**🎭 Self-roles**
Use the menus in **#roles** · `/roles-panel` (staff)

**🛡️ Moderation — staff only**
`/ban` · `/unban` · `/kick` · `/timeout` · `/untimeout` · `/clear` · `/slowmode` · `/warn` · `/warnings`

**📊 Polls**
`/poll` · `/end-poll` (staff)

**📢 Announcements — staff only**
`/announcement`

**🎵 Radio**
`/radio-play` · `/radio-stop` · `/radio-status` · `/voice-channels`

**⚓ Server panels — staff only**
`/navy init` posts or refreshes verification, rules, and roles panels.
"""


class UtilityCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_command(name="ping", description="Show the bot's latency")
    async def ping(self, ctx: commands.Context):
        await ctx.send(f"⚓ Pong! `{round(self.bot.latency * 1000)} ms`", ephemeral=True)

    @commands.hybrid_command(name="server-info", description="Show information about Navy")
    async def server_info(self, ctx: commands.Context):
        guild = self.bot.get_guild(self.bot.guild_id)
        if guild is None:
            await ctx.send("🌊 I couldn't find the Navy server.", ephemeral=True)
            return
        embed = Embed(
            title=f"⚓ {guild.name}",
            description="A community built around good company and shared interests.",
            color=NAVY,
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.add_field(name="👥 Members", value=str(guild.member_count), inline=True)
        embed.add_field(name="🌊 Channels", value=str(len(guild.channels)), inline=True)
        embed.add_field(name="🎭 Roles", value=str(len(guild.roles)), inline=True)
        embed.add_field(name="📅 Created", value=discord.utils.format_dt(guild.created_at, "D"), inline=True)
        embed.add_field(name="👑 Owner", value=str(guild.owner) if guild.owner else "Unknown", inline=True)
        embed.set_footer(text="💙 NAVY  •  SERVER INFORMATION")
        await ctx.send(embed=embed, ephemeral=True)

    @commands.hybrid_command(name="rules", description="Get a link to the Navy rules")
    async def rules(self, ctx: commands.Context):
        channel = find_channel(self.bot.get_guild(self.bot.guild_id), "rules")
        if channel is None:
            await ctx.send("🌊 I couldn't find the rules channel.", ephemeral=True)
            return
        await ctx.send(f"⚓ Navy community rules: {channel.jump_url}", ephemeral=True)

    @commands.hybrid_command(name="invite", description="Get a permanent invite to Navy")
    async def invite(self, ctx: commands.Context):
        guild = self.bot.get_guild(self.bot.guild_id)
        if guild is None:
            await ctx.send("🌊 I couldn't find the Navy server.", ephemeral=True)
            return
        try:
            invites = await guild.invites()
            invite = next((item for item in invites if item.max_age == 0 and item.max_uses == 0), None)
            if invite is None:
                target = find_channel(guild, "general") or guild.text_channels[0]
                invite = await target.create_invite(max_age=0, max_uses=0, reason="Navy permanent invite")
            await ctx.send(f"⚓ Your permanent Navy invite: {invite.url}", ephemeral=True)
        except discord.HTTPException:
            await ctx.send("🌊 I couldn't create an invite. Please ask the staff.", ephemeral=True)

    @commands.hybrid_command(name="help", description="Show the Navy bot command guide")
    async def help_cmd(self, ctx: commands.Context):
        embed = Embed(
            title="⚓ Navy • Crew Guide",
            description=HELP_TEXT,
            color=NAVY,
        )
        embed.set_footer(text="💙 Your Navy community companion")
        await ctx.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(UtilityCog(bot))
