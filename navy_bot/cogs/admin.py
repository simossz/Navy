"""Administrator-only message cleanup."""

from __future__ import annotations

import logging

import discord
import discord.app_commands as app_commands
from discord.ext import commands

from navy_bot.utils import is_admin

LOG = logging.getLogger("navy.admin")


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="clear", description="Delete recent messages from this channel")
    @app_commands.describe(amount="Number of messages to delete (1-100)")
    @is_admin()
    async def clear(
        self,
        interaction: discord.Interaction,
        amount: app_commands.Range[int, 1, 100] = 10,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.edit_original_response(content="🌊 Use this in a text channel.")
            return
        try:
            deleted = await interaction.channel.purge(limit=amount)
        except discord.Forbidden:
            await interaction.edit_original_response(content="🌊 I don't have permission to delete messages here.")
            return
        except discord.HTTPException as exc:
            LOG.warning("Could not clear messages: %s", exc)
            await interaction.edit_original_response(content="🌊 I couldn't delete those messages.")
            return
        await interaction.edit_original_response(content=f"⚓ Deleted {len(deleted)} messages.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
