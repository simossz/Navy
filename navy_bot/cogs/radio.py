"""Lo-fi radio for 🎵・navy-radio and voice channel information."""

from __future__ import annotations

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY


class RadioCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.voice: discord.VoiceClient | None = None
        self.url = bot.cfg.get("radio_url", "")

    async def _channel(self):
        guild = self.bot.get_guild(self.bot.guild_id)
        return discord.utils.get(guild.voice_channels, name="🎵・navy-radio") if guild else None

    @commands.hybrid_command(name="radio-play", description="Start the Navy lo-fi radio")
    async def radio_play(self, ctx: commands.Context, url: str | None = None):
        channel = await self._channel()
        if channel is None:
            await ctx.send("🌊 I couldn't find the Navy Radio voice channel.", ephemeral=True)
            return
        stream = (url or self.url).strip()
        if not stream:
            await ctx.send(
                "⚓ No radio stream is configured. Add a direct audio stream URL to `radio_url` in config.json.",
                ephemeral=True,
            )
            return
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        try:
            if self.voice is None or not self.voice.is_connected():
                self.voice = await channel.connect()
            elif self.voice.channel != channel:
                await self.voice.move_to(channel)
            if self.voice.is_playing():
                self.voice.stop()
            source = discord.PCMVolumeTransformer(
                discord.FFmpegPCMAudio(
                    stream,
                    options="-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
                ),
                volume=0.6,
            )
            self.voice.play(source)
        except (discord.ClientException, OSError, discord.HTTPException) as exc:
            await ctx.send(f"🌊 I couldn't start the radio: {exc}", ephemeral=True)
            return
        await ctx.send(f"⚓ Radio is now playing in {channel.mention}.", ephemeral=True)

    @commands.hybrid_command(name="radio-stop", description="Stop the Navy radio")
    async def radio_stop(self, ctx: commands.Context):
        if self.voice and self.voice.is_playing():
            self.voice.stop()
            await ctx.send("⚓ Radio stopped.", ephemeral=True)
        else:
            await ctx.send("🌊 The radio is already stopped.", ephemeral=True)

    @commands.hybrid_command(name="radio-status", description="Show the Navy radio status")
    async def radio_status(self, ctx: commands.Context):
        playing = bool(self.voice and self.voice.is_playing())
        channel = self.voice.channel.mention if self.voice and self.voice.channel else "Not connected"
        embed = Embed(title="⚓ Navy Radio", color=NAVY)
        embed.add_field(name="🌊 Status", value="▶️ Playing" if playing else "⏹️ Stopped")
        embed.add_field(name="🔊 Voice channel", value=channel)
        embed.set_footer(text="💙 NAVY  •  LO-FI & CHILL")
        await ctx.send(embed=embed, ephemeral=True)

    @commands.hybrid_command(name="voice-channels", description="List Navy voice channels")
    async def voice_channels(self, ctx: commands.Context):
        guild = self.bot.get_guild(self.bot.guild_id)
        if guild is None:
            await ctx.send("🌊 I couldn't find the Navy server.", ephemeral=True)
            return
        embed = Embed(title="⚓ Navy Voice Channels", color=NAVY)
        for channel in guild.voice_channels:
            limit = f"{channel.user_limit} spots" if channel.user_limit else "No user limit"
            embed.add_field(name=channel.name, value=limit, inline=False)
        embed.set_footer(text="💙 NAVY  •  FIND YOUR SPACE")
        await ctx.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(RadioCog(bot))
