"""Pulizia messaggi riservata agli amministratori."""

from __future__ import annotations

import logging

import discord
import discord.app_commands as app_commands
from discord.ext import commands

from navy_bot.utils import command_allowed

LOG = logging.getLogger("navy.amministrazione")


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="pulisci", description="Elimina i messaggi recenti in questo canale")
    @app_commands.describe(amount="Numero di messaggi da eliminare (1-100)")
    @command_allowed("pulisci")
    async def clear(
        self,
        interaction: discord.Interaction,
        amount: app_commands.Range[int, 1, 100] = 10,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.edit_original_response(content="🌊 Usa questo comando in un canale testuale.")
            return
        try:
            deleted = await interaction.channel.purge(limit=amount)
        except discord.Forbidden:
            await interaction.edit_original_response(content="🌊 Non ho il permesso di eliminare messaggi qui.")
            return
        except discord.HTTPException as exc:
            LOG.warning("[PULIZIA] Eliminazione fallita: %s", exc)
            await interaction.edit_original_response(content="🌊 Non sono riuscito a eliminare quei messaggi.")
            return
        await interaction.edit_original_response(content=f"⚓ Eliminati {len(deleted)} messaggi.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
