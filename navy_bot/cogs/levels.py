"""XP, level roles, XP bars, leaderboard, and a race to max level."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, can_use_commands

LOG = logging.getLogger("navy.levels")
STORE = Path(__file__).resolve().parents[2] / "data" / "levels.json"

XP_PER_MESSAGE = 25
MESSAGE_COOLDOWN = 20
MAX_LEVEL = 100

# Level threshold -> role ID (from the Navy server).
LEVEL_ROLES = {
    1: 1584245428919074977,    # Member
    5: 1584245414746398833,    # Mist
    10: 1584245399781384413,   # Silverline
    15: 1584245384421712042,   # Starlight
    25: 1584245369775198371,   # Horizon
    35: 1584245354503872684,   # Dusk
    50: 1584245328775876638,   # Twilight
    75: 1584245286472130652,   # Midnight
    100: 1584245095891210410,  # Eclipse
}
LEVEL_NAMES = {
    1: "Member", 5: "Mist", 10: "Silverline", 15: "Starlight",
    25: "Horizon", 35: "Dusk", 50: "Twilight", 75: "Midnight", 100: "Eclipse",
}


def xp_for_level(level: int) -> int:
    """Cumulative XP needed to reach `level`."""
    if level <= 1:
        return 0
    steps = level - 1
    return 100 * steps + 10 * steps * (steps - 1) // 2


def level_from_xp(xp: int) -> int:
    level = 1
    for candidate in range(1, MAX_LEVEL + 1):
        if xp >= xp_for_level(candidate):
            level = candidate
        else:
            break
    return level


def xp_bar(xp: int, width: int = 12) -> tuple[str, int, int, int]:
    """Return (bar, current level, current threshold, next threshold)."""
    level = level_from_xp(xp)
    current = xp_for_level(level)
    if level >= MAX_LEVEL:
        return "█" * width, level, current, current
    nxt = xp_for_level(level + 1)
    span = max(1, nxt - current)
    filled = max(0, min(width, round((xp - current) / span * width)))
    percent = round((xp - current) / span * 100)
    return "█" * filled + "░" * (width - filled), level, current, percent


class LevelsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.data: dict = self._load()
        self.last_message: dict[int, float] = {}

    @staticmethod
    def _load() -> dict:
        try:
            if STORE.exists():
                loaded = json.loads(STORE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    loaded.setdefault("users", {})
                    loaded.setdefault("race", {"active": False, "winner_id": None, "channel_id": 0})
                    return loaded
        except (OSError, ValueError):
            LOG.exception("Could not load levels.json")
        return {"users": {}, "race": {"active": False, "winner_id": None, "channel_id": 0}}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("Could not save levels.json")

    def _record(self, user_id: int) -> dict:
        return self.data["users"].setdefault(str(user_id), {"xp": 0, "level": 1, "messages": 0})

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        member = message.author
        now = time.monotonic()
        if now - self.last_message.get(member.id, 0) < MESSAGE_COOLDOWN:
            return
        self.last_message[member.id] = now

        record = self._record(member.id)
        old_level = int(record.get("level", 1))
        record["xp"] = int(record.get("xp", 0)) + XP_PER_MESSAGE
        record["messages"] = int(record.get("messages", 0)) + 1
        new_level = level_from_xp(record["xp"])

        if new_level == old_level:
            self._save()
            return

        record["level"] = new_level
        self._save()
        await self._on_level_up(member, message.channel, record, old_level, new_level)

    async def _assign_level_role(self, member: discord.Member, level: int) -> None:
        role_ids = set(LEVEL_ROLES.values())
        to_remove = [role for role in member.roles if role.id in role_ids and role.id != LEVEL_ROLES.get(level)]
        target = member.guild.get_role(LEVEL_ROLES.get(level, 0))
        try:
            if to_remove:
                await member.remove_roles(*to_remove, reason="Navy level up")
            if target and target not in member.roles:
                await member.add_roles(target, reason=f"Navy level {level}")
        except discord.Forbidden:
            LOG.error("Cannot manage level roles — move my role above them")
        except discord.HTTPException as exc:
            LOG.warning("Could not update level roles: %s", exc)

    async def _on_level_up(
        self,
        member: discord.Member,
        channel: discord.abc.Messageable,
        record: dict,
        old_level: int,
        new_level: int,
    ) -> None:
        await self._assign_level_role(member, new_level)

        bar, _, _, percent = xp_bar(int(record["xp"]))
        role_mention = f"<@&{LEVEL_ROLES[new_level]}>" if new_level in LEVEL_ROLES else "—"
        embed = Embed(
            title="⚓ Level Up!",
            description=(
                f"{member.mention} reached **Level {new_level}** — "
                f"{LEVEL_NAMES.get(new_level, 'Member')}!\n"
                f"{role_mention}"
            ),
            color=NAVY,
        )
        embed.add_field(name="XP", value=f"`{bar}` {percent}% to next level", inline=False)
        embed.add_field(name="Total XP", value=str(record["xp"]), inline=True)
        embed.add_field(name="Level", value=str(new_level), inline=True)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Navy • Keep chatting to earn more XP")

        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=False),
            )
        except discord.HTTPException as exc:
            LOG.warning("Could not send level-up embed: %s", exc)

        await self._check_race(member, channel, new_level)

    async def _check_race(
        self,
        member: discord.Member,
        channel: discord.abc.Messageable,
        new_level: int,
    ) -> None:
        race = self.data.get("race", {})
        if not race.get("active") or race.get("winner_id") or new_level < MAX_LEVEL:
            return
        race["winner_id"] = member.id
        race["active"] = False
        self._save()

        embed = Embed(
            title="🏆 Level Race Won!",
            description=(
                f"{member.mention} is the first to reach **Level {MAX_LEVEL}** and wins the race!\n"
                f"<@&{LEVEL_ROLES[MAX_LEVEL]}>"
            ),
            color=NAVY,
        )
        embed.add_field(name="Total XP", value=str(self._record(member.id)["xp"]), inline=True)
        embed.set_footer(text="Navy • Congratulations!")
        target = self.bot.get_channel(race.get("channel_id", 0)) or channel
        try:
            await target.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=False),
            )
        except discord.HTTPException as exc:
            LOG.warning("Could not announce race winner: %s", exc)

    def _leaderboard_embed(self) -> Embed:
        users = sorted(
            self.data["users"].items(),
            key=lambda item: int(item[1].get("xp", 0)),
            reverse=True,
        )[:10]
        embed = Embed(title="⚓ Navy Leaderboard", color=NAVY)
        if not users:
            embed.description = "No XP has been earned yet. Start chatting!"
        for rank, (user_id, record) in enumerate(users, 1):
            xp = int(record.get("xp", 0))
            bar, level, _, percent = xp_bar(xp)
            embed.add_field(
                name=f"{rank}. <@{user_id}> — Level {level}",
                value=f"`{bar}` {xp:,} XP ({percent}%)",
                inline=False,
            )
        embed.set_footer(text="Navy • Earn XP by chatting")
        return embed

    @app_commands.command(name="leaderboard", description="Show the Navy XP leaderboard")
    async def leaderboard(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=self._leaderboard_embed())

    @app_commands.command(name="level", description="Check your level or another member's level")
    @app_commands.describe(member="Member to check (defaults to you)")
    async def level(self, interaction: discord.Interaction, member: discord.Member | None = None):
        target = member or interaction.user
        record = self._record(target.id)
        xp = int(record.get("xp", 0))
        bar, current_level, _, percent = xp_bar(xp)
        embed = Embed(title=f"⚓ Level • {target}", color=NAVY)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Level", value=f"{current_level} ({LEVEL_NAMES.get(current_level, 'Member')})", inline=True)
        embed.add_field(name="XP", value=f"{xp:,}", inline=True)
        embed.add_field(name="Progress", value=f"`{bar}` {percent}%", inline=False)
        embed.add_field(name="Messages", value=str(record.get("messages", 0)), inline=True)
        embed.set_footer(text="Navy • Chat to earn more XP")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="level-race", description="Start a race: first to max level wins")
    @can_use_commands()
    async def level_race(self, interaction: discord.Interaction) -> None:
        race = self.data.get("race", {})
        if race.get("active"):
            await interaction.response.send_message("🏁 A level race is already running.", ephemeral=True)
            return
        race.update({"active": True, "winner_id": None, "channel_id": interaction.channel.id})
        self._save()
        embed = Embed(
            title="🏁 Level Race Started",
            description=f"The first member to reach **Level {MAX_LEVEL}** wins! Good luck.",
            color=NAVY,
        )
        embed.add_field(name="Max level", value=f"{MAX_LEVEL} — <@&{LEVEL_ROLES[MAX_LEVEL]}>", inline=False)
        embed.set_footer(text="Navy • Earn XP by chatting")
        await interaction.response.send_message(
            f"🏁 Race announced in {interaction.channel.mention}.", ephemeral=True
        )
        try:
            await interaction.channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(roles=False),
            )
        except discord.HTTPException as exc:
            LOG.warning("Could not announce level race: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(LevelsCog(bot))
