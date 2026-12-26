"""Messaggio di benvenuto semplice per i nuovi membri di Navy."""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from navy_bot import settings

LOG = logging.getLogger("navy.welcome")


class WelcomeCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        channel_id = settings.get("channels.welcome", 1584595177165819934)
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.error("[BENVENUTO] Canale %s non accessibile: %s", channel_id, exc)
                return

        if not isinstance(channel, discord.TextChannel):
            LOG.error("[BENVENUTO] Il canale %s non è un canale testuale", channel_id)
            return

        text = settings.get("welcome.message", "Benvenuto, {user}!")
        content = text.replace("{user}", member.mention)
        emoji = settings.get("welcome.emoji", "⚓")
        image_path = self.bot.base_dir / "assets" / "welcome.png"
        use_image = bool(settings.get("welcome.image", True)) and image_path.exists()
        file = discord.File(image_path, filename="welcome.png") if use_image else None

        try:
            message = await channel.send(
                content,
                file=file,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=False, everyone=False),
            )
        except discord.HTTPException as exc:
            LOG.error("[BENVENUTO] Invio fallito per %s (%s): %s", member, member.id, exc)
            return

        if emoji:
            try:
                await message.add_reaction(emoji)
            except discord.HTTPException as exc:
                LOG.warning("[BENVENUTO] Reazione non aggiunta al messaggio %s: %s", message.id, exc)

        LOG.info(
            "[BENVENUTO] %s (%s) -> #%s | immagine=%s | reazione=%s",
            member, member.id, channel.name, "si" if file else "no", emoji or "nessuna",
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(WelcomeCog(bot))
