"""Staff moderation commands and automatic logs in 📋・mod-logs."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord import AuditLogAction, Embed
from discord.ext import commands

from navy_bot.utils import NAVY, dt, find_channel, is_staff, log_embed

LOG = logging.getLogger("navy.moderation")
WARNINGS = Path(__file__).resolve().parents[2] / "data" / "warnings.json"


class ModerationCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.warnings: dict[str, list[dict]] = self._load()

    @staticmethod
    def _load() -> dict[str, list[dict]]:
        try:
            if WARNINGS.exists():
                return json.loads(WARNINGS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            LOG.warning("Could not read warnings.json")
        return {}

    def _save(self) -> None:
        try:
            WARNINGS.parent.mkdir(parents=True, exist_ok=True)
            WARNINGS.write_text(json.dumps(self.warnings, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            LOG.warning("Could not save warnings.json: %s", exc)

    def _log(self, embed: Embed) -> None:
        channel = find_channel(self.bot.get_guild(self.bot.guild_id), "mod_logs")
        if channel:
            self.bot.loop.create_task(channel.send(embed=embed))

    @staticmethod
    async def _audit(guild: discord.Guild, action: AuditLogAction, target_id: int):
        try:
            async for entry in guild.audit_logs(limit=15, action=action):
                if getattr(getattr(entry, "target", None), "id", None) == target_id:
                    return entry.user, entry.reason
        except (discord.HTTPException, discord.Forbidden):
            pass
        return None, None

    @app_commands.command(name="ban", description="Ban a member from Navy")
    @app_commands.describe(member="Member to ban", reason="Reason for the ban")
    @is_staff()
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await member.ban(reason=f"{reason} — {interaction.user}", delete_message_days=1)
        await interaction.response.send_message(f"⚓ {member} has been banned.", ephemeral=True)
        self._log(log_embed("⚓ Member banned", f"**Member:** {member} (`{member.id}`)\n**Staff:** {interaction.user}\n**Reason:** {reason}"))

    @app_commands.command(name="unban", description="Unban a user by ID")
    @app_commands.describe(user_id="User ID", reason="Reason for the unban")
    @is_staff()
    async def unban(self, interaction: discord.Interaction, user_id: str, reason: str = "No reason provided"):
        try:
            uid = int(user_id)
        except ValueError:
            await interaction.response.send_message("🌊 That user ID is not valid.", ephemeral=True)
            return
        try:
            await interaction.guild.unban(discord.Object(id=uid), reason=f"{reason} — {interaction.user}")  # type: ignore[union-attr]
        except discord.NotFound:
            await interaction.response.send_message("🌊 That user is not banned.", ephemeral=True)
            return
        await interaction.response.send_message(f"💙 <@{uid}> has been unbanned.", ephemeral=True)
        self._log(log_embed("💙 User unbanned", f"**User:** <@{uid}> (`{uid}`)\n**Staff:** {interaction.user}\n**Reason:** {reason}"))

    @app_commands.command(name="kick", description="Kick a member from Navy")
    @app_commands.describe(member="Member to kick", reason="Reason for the kick")
    @is_staff()
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await member.kick(reason=f"{reason} — {interaction.user}")
        await interaction.response.send_message(f"⚓ {member} has been kicked.", ephemeral=True)
        self._log(log_embed("⚓ Member kicked", f"**Member:** {member} (`{member.id}`)\n**Staff:** {interaction.user}\n**Reason:** {reason}"))

    @app_commands.command(name="timeout", description="Put a member in timeout")
    @app_commands.describe(member="Member to time out", minutes="Timeout duration", reason="Reason for the timeout")
    @app_commands.choices(minutes=[
        app_commands.Choice(name="5 minutes", value=5),
        app_commands.Choice(name="1 hour", value=60),
        app_commands.Choice(name="6 hours", value=360),
        app_commands.Choice(name="1 day", value=1440),
        app_commands.Choice(name="7 days", value=10080),
    ])
    @is_staff()
    async def timeout(self, interaction: discord.Interaction, member: discord.Member, minutes: int, reason: str = "No reason provided"):
        await member.timeout(datetime.now(timezone.utc) + timedelta(minutes=minutes), reason=f"{reason} — {interaction.user}")
        await interaction.response.send_message(f"⚓ {member} is in timeout for {minutes} minutes.", ephemeral=True)
        self._log(log_embed("⚓ Timeout issued", f"**Member:** {member} (`{member.id}`)\n**Staff:** {interaction.user}\n**Duration:** {minutes} minutes\n**Reason:** {reason}"))

    @app_commands.command(name="untimeout", description="Remove a member's timeout")
    @app_commands.describe(member="Member", reason="Reason for removing the timeout")
    @is_staff()
    async def untimeout(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        await member.timeout(None, reason=f"{reason} — {interaction.user}")
        await interaction.response.send_message(f"💙 Timeout removed for {member}.", ephemeral=True)
        self._log(log_embed("💙 Timeout removed", f"**Member:** {member} (`{member.id}`)\n**Staff:** {interaction.user}\n**Reason:** {reason}"))

    @app_commands.command(name="clear", description="Delete recent messages from this channel")
    @app_commands.describe(amount="Number of messages to delete (1–100)")
    @is_staff()
    async def clear(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 100] = 10):
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)  # type: ignore[union-attr]
        await interaction.edit_original_response(content=f"⚓ Deleted {len(deleted)} messages.")
        self._log(log_embed("⚓ Messages cleared", f"**Channel:** {interaction.channel.mention}\n**Staff:** {interaction.user}\n**Messages:** {len(deleted)}"))

    @app_commands.command(name="slowmode", description="Set this channel's slowmode (0 disables it)")
    @app_commands.describe(seconds="Delay in seconds (0–21600)")
    @is_staff()
    async def slowmode(self, interaction: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]):
        await interaction.channel.edit(slowmode_delay=seconds, reason=f"Slowmode set by {interaction.user}")  # type: ignore[union-attr]
        await interaction.response.send_message(f"🌊 Slowmode set to {seconds}s.", ephemeral=True)
        self._log(log_embed("🌊 Slowmode updated", f"**Channel:** {interaction.channel.mention}\n**Staff:** {interaction.user}\n**Delay:** {seconds}s"))

    @app_commands.command(name="warn", description="Issue a warning to a member")
    @app_commands.describe(member="Member to warn", reason="Reason for the warning")
    @is_staff()
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        entry = {
            "reason": reason,
            "moderator": str(interaction.user),
            "at": datetime.now(timezone.utc).isoformat(),
        }
        self.warnings.setdefault(str(member.id), []).append(entry)
        self._save()
        count = len(self.warnings[str(member.id)])
        try:
            await member.send(embed=Embed(
                title="⚓ Navy moderation notice",
                description=f"You have received a warning.\n\n**Reason:** {reason}\n**Staff member:** {interaction.user}\n**Warning:** #{count}",
                color=NAVY,
            ).set_footer(text="💙 NAVY  •  MODERATION"))
        except discord.HTTPException:
            pass
        await interaction.response.send_message(f"⚓ Warning issued to {member} ({count} total).", ephemeral=True)
        self._log(log_embed("⚓ Warning issued", f"**Member:** {member} (`{member.id}`)\n**Staff:** {interaction.user}\n**Reason:** {reason}\n**Total warnings:** {count}"))

    @app_commands.command(name="warnings", description="View a member's warning history")
    @app_commands.describe(member="Member")
    @is_staff()
    async def warnings(self, interaction: discord.Interaction, member: discord.Member):
        entries = self.warnings.get(str(member.id), [])
        embed = Embed(title=f"⚓ Warnings • {member}", color=NAVY)
        if not entries:
            embed.description = "💙 No warnings on record."
        for index, entry in enumerate(entries[-10:], 1):
            embed.add_field(
                name=f"Warning #{index} • {entry.get('at', '')[:16].replace('T', ' ')}",
                value=f"{entry.get('reason', '—')} — issued by {entry.get('moderator', 'unknown')}",
                inline=False,
            )
        embed.set_footer(text="💙 NAVY  •  MODERATION HISTORY")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # Automatic moderation logs
    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.abc.User):
        actor, reason = await self._audit(guild, AuditLogAction.ban, user.id)
        if actor == self.bot.user:
            return
        self._log(log_embed("⚓ Ban detected", f"**User:** {user} (`{user.id}`)\n**By:** {actor or 'Unknown'}\n**Reason:** {reason or '—'}"))

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        actor, reason = await self._audit(guild, AuditLogAction.unban, user.id)
        if actor == self.bot.user:
            return
        self._log(log_embed("💙 Unban detected", f"**User:** {user} (`{user.id}`)\n**By:** {actor or 'Unknown'}\n**Reason:** {reason or '—'}"))

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        actor, reason = await self._audit(member.guild, AuditLogAction.kick, member.id)
        if actor is None or actor == self.bot.user:
            return
        self._log(log_embed("⚓ Kick detected", f"**Member:** {member} (`{member.id}`)\n**By:** {actor}\n**Reason:** {reason or '—'}"))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.timed_out_until == after.timed_out_until:
            return
        actor, reason = await self._audit(after.guild, AuditLogAction.member_update, after.id)
        if actor == self.bot.user:
            return
        if after.timed_out_until:
            self._log(log_embed("⚓ Timeout detected", f"**Member:** {after} (`{after.id}`)\n**Until:** {dt(after.timed_out_until)}\n**By:** {actor or 'Unknown'}\n**Reason:** {reason or '—'}"))
        else:
            self._log(log_embed("💙 Timeout removed", f"**Member:** {after} (`{after.id}`)\n**By:** {actor or 'Unknown'}\n**Reason:** {reason or '—'}"))

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.author.bot or not isinstance(message.channel, discord.TextChannel):
            return
        if message.channel.name == "📋・mod-logs":
            return
        self._log(log_embed("🌊 Message deleted", f"**Author:** {message.author} (`{message.author.id}`)\n**Channel:** {message.channel.mention}\n**Content:** {message.content[:900] or 'No text'}"))

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if before.author.bot or before.content == after.content or not isinstance(before.channel, discord.TextChannel):
            return
        self._log(log_embed("🌊 Message edited", f"**Author:** {before.author} (`{before.author.id}`)\n**Channel:** {before.channel.mention}\n**Before:** {before.content[:450] or 'No text'}\n**After:** {after.content[:450] or 'No text'}"))

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]):
        if messages:
            channel = messages[0].channel
            self._log(log_embed("🌊 Bulk message deletion", f"**Channel:** {getattr(channel, 'mention', channel)}\n**Messages:** {len(messages)}"))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ModerationCog(bot))
