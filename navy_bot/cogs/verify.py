"""Messaggio di verifica con reaction role: assegna e rimuove il ruolo Verificato."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import discord
from discord import Embed
from discord.ext import commands

from navy_bot import settings
from navy_bot.utils import NAVY

LOG = logging.getLogger("navy.verifica")
STATE_PATH = Path(__file__).resolve().parents[2] / "data" / "verify.json"
LEGACY_CHANNEL_IDS = (1584595177165819934, 1584256028659421346, 1584602868248485908)


class VerifyCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.message_id: int | None = None
        self._posted = False
        self._signature: tuple = ()

    @property
    def config(self) -> tuple[int, int, str, str, str]:
        return (
            int(settings.get("channels.verify", 1584602868248485908)),
            int(settings.get("roles.verified", 1584244912503787721)),
            str(settings.get("verify.title", "⚓ Verifica il tuo account")),
            str(settings.get("verify.message", "Reagisci con ⚓ per verificarti e sbloccare il resto di Navy.")),
            str(settings.get("verify.emoji", "⚓")),
        )

    def _load_state(self) -> int | None:
        try:
            if STATE_PATH.exists():
                data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
                value = data.get("message_id")
                return int(value) if value else None
        except (OSError, ValueError, TypeError):
            LOG.warning("[VERIFICA] Could not read saved message ID")
        return None

    def _save_state(self) -> None:
        try:
            STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            STATE_PATH.write_text(json.dumps({"message_id": self.message_id}, indent=2), encoding="utf-8")
        except OSError:
            LOG.warning("[VERIFICA] Could not save message ID")

    async def cog_load(self) -> None:
        # Set up settings-driven refresh after the bot connects.
        pass

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._posted:
            return
        self._posted = True
        await self.refresh()

    async def on_settings_changed(self) -> None:
        await self.refresh()

    async def _channel(self, channel_id: int):
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("[VERIFICA] Channel %s unavailable: %s", channel_id, exc)
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def _cleanup_legacy(self, active_channel_id: int, title: str) -> None:
        for channel_id in set(LEGACY_CHANNEL_IDS) - {active_channel_id}:
            channel = await self._channel(channel_id)
            if channel is None:
                continue
            try:
                async for message in channel.history(limit=30):
                    if (
                        message.author == self.bot.user
                        and message.embeds
                        and message.embeds[0].title == title
                    ):
                        await message.delete()
            except discord.HTTPException as exc:
                LOG.warning("[VERIFICA] Cleanup failed in %s: %s", channel_id, exc)

    async def refresh(self) -> None:
        channel_id, _, title, description, emoji = self.config
        signature = self.config
        if signature == self._signature and self.message_id is not None:
            return
        self._signature = signature

        channel = await self._channel(channel_id)
        if channel is None:
            return
        await self._cleanup_legacy(channel_id, title)
        embed = Embed(title=title, description=description, color=NAVY)

        target = None
        saved_id = self._load_state() if self.message_id is None else self.message_id
        if saved_id:
            try:
                target = await channel.fetch_message(saved_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                target = None
        if target is None:
            try:
                async for message in channel.history(limit=30):
                    if message.author == self.bot.user and message.embeds and message.embeds[0].title == title:
                        target = message
                        break
            except discord.HTTPException as exc:
                LOG.warning("[VERIFICA] Could not scan channel: %s", exc)

        try:
            if target is None:
                target = await channel.send(embed=embed)
            else:
                await target.edit(embed=embed)
            if emoji and not any(str(r.emoji) == emoji and r.me for r in target.reactions):
                await target.add_reaction(emoji)
            self.message_id = target.id
            self._save_state()
            LOG.info("[VERIFICA] Panel ready in #%s (message %s)", channel.name, target.id)
        except discord.HTTPException as exc:
            LOG.error("[VERIFICA] Could not post panel: %s", exc)

    def _is_verify_reaction(self, payload: discord.RawReactionActionEvent) -> bool:
        return (
            self.message_id is not None
            and payload.message_id == self.message_id
            and str(payload.emoji) == self.config[4]
            and payload.user_id != self.bot.user.id
        )

    def _target(self, payload: discord.RawReactionActionEvent):
        guild = self.bot.get_guild(self.bot.guild_id) if self.bot.guild_id else None
        if guild is None:
            return None, None
        return guild.get_member(payload.user_id), guild.get_role(self.config[1])

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if not self._is_verify_reaction(payload):
            return
        member, role = self._target(payload)
        if member is None or role is None:
            LOG.warning("[VERIFICA] Role or member missing: member=%s role=%s", member, role)
            return
        if role in member.roles:
            return
        try:
            await member.add_roles(role, reason="Verifica Navy tramite reazione")
            LOG.info("[VERIFICA] Verified %s (%s)", member, member.id)
        except discord.Forbidden:
            LOG.error("[VERIFICA] Cannot assign role — move my role above it")
        except discord.HTTPException as exc:
            LOG.warning("[VERIFICA] Could not assign role: %s", exc)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        if not self._is_verify_reaction(payload):
            return
        member, role = self._target(payload)
        if member is None or role is None or role not in member.roles:
            return
        try:
            await member.remove_roles(role, reason="Verifica Navy rimossa tramite reazione")
            LOG.info("[VERIFICA] Unverified %s (%s)", member, member.id)
        except discord.Forbidden:
            LOG.error("[VERIFICA] Cannot remove role — move my role above it")
        except discord.HTTPException as exc:
            LOG.warning("[VERIFICA] Could not remove role: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VerifyCog(bot))
