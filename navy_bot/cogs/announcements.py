"""Staff announcements and server updates with optional role pings."""

from __future__ import annotations

import discord
import discord.app_commands as app_commands
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, find_channel, is_staff


class AnnouncementsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="announcement", description="Post an announcement or server update")
    @app_commands.describe(
        channel="Where to post", title="Embed title", text="Announcement content", ping="Mention the matching notification role"
    )
    @app_commands.choices(channel=[
        app_commands.Choice(name="📢 announcements", value="announcements"),
        app_commands.Choice(name="🔄 updates", value="updates"),
    ])
    @is_staff()
    async def announcement(
        self,
        interaction: discord.Interaction,
        channel: app_commands.Choice[str],
        title: str,
        text: str,
        ping: bool = False,
    ) -> None:
        target = find_channel(interaction.guild, channel.value)
        if target is None:
            await interaction.response.send_message("🌊 I couldn't find that channel.", ephemeral=True)
            return

        embed = Embed(title=f"⚓ {title}", description=text, color=NAVY)
        embed.set_author(name=str(interaction.user), icon_url=interaction.user.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()
        embed.set_footer(text="💙 NAVY  •  COMMUNITY UPDATE")

        content, allowed = None, discord.AllowedMentions.none()
        if ping and interaction.guild:
            role_name = "Announcements Ping" if channel.value == "announcements" else "Updates Ping"
            role = discord.utils.get(interaction.guild.roles, name=role_name)
            if role:
                content = f"⚓ {role.mention}"
                allowed = discord.AllowedMentions(roles=[role])

        await target.send(content=content, embed=embed, allowed_mentions=allowed)
        await interaction.response.send_message(
            f"💙 Announcement posted in {target.mention}.", ephemeral=True
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AnnouncementsCog(bot))
