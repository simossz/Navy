"""Exponential XP, level roles with bonuses, leaderboard, and max-level race."""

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
REQUIRED_TAG_ROLE_ID = 1584261273439445012  # "Navy" tag role
LEVEL_CHANNEL_ID = 1584595939790688288
MAX_LEVEL = 100
MAX_XP = 100_000
GROWTH = 1.05
LEVEL_BONUS_MULTIPLIER = 100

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


def _build_thresholds() -> list[int]:
    """Exponential curve: 0 XP at level 1, exactly MAX_XP at level 100."""
    values = [0] * (MAX_LEVEL + 1)
    base = MAX_XP * (GROWTH - 1) / (GROWTH ** (MAX_LEVEL - 1) - 1)
    for level in range(2, MAX_LEVEL + 1):
        values[level] = round(base * (GROWTH ** (level - 1) - 1) / (GROWTH - 1))
    values[MAX_LEVEL] = MAX_XP
    return values


LEVEL_XP = _build_thresholds()


def xp_for_level(level: int) -> int:
    if level <= 1:
        return 0
    if level >= MAX_LEVEL:
        return MAX_XP
    return LEVEL_XP[level]


def level_from_xp(xp: int) -> int:
    level = 1
    for candidate in range(1, MAX_LEVEL + 1):
        if xp >= xp_for_level(candidate):
            level = candidate
        else:
            break
    return level


def level_bonus(level: int) -> int:
    return LEVEL_BONUS_MULTIPLIER * level


def xp_bar(xp: int, width: int = 12) -> tuple[str, int, int]:
    """Return (bar, current level, percent toward next level)."""
    level = level_from_xp(xp)
    if level >= MAX_LEVEL:
        return "█" * width, level, 100
    current = xp_for_level(level)
    nxt = xp_for_level(level + 1)
    span = max(1, nxt - current)
    filled = max(0, min(width, round((xp - current) / span * width)))
    percent = round((xp - current) / span * 100)
    return "█" * filled + "░" * (width - filled), level, percent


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

    async def _level_channel(self, fallback: discord.abc.Messageable) -> discord.abc.Messageable:
        channel = self.bot.get_channel(LEVEL_CHANNEL_ID)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(LEVEL_CHANNEL_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("Could not access the level channel: %s", exc)
                return fallback
        return channel

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        member = message.author
        if not any(role.id == REQUIRED_TAG_ROLE_ID for role in member.roles):
            return
        now = time.monotonic()
        if now - self.last_message.get(member.id, 0) < MESSAGE_COOLDOWN:
            return
        self.last_message[member.id] = now

        record = self._record(member.id)
        starting_level = int(record.get("level", 1))
        record["xp"] = int(record.get("xp", 0)) + XP_PER_MESSAGE
        record["messages"] = int(record.get("messages", 0)) + 1

        awarded: set[int] = set()
        bonuses = 0
        while True:
            current_level = level_from_xp(record["xp"])
            if current_level <= starting_level or current_level in awarded:
                break
            awarded.add(current_level)
            bonus = level_bonus(current_level)
            record["xp"] += bonus
            bonuses += bonus

        final_level = level_from_xp(record["xp"])
        record["level"] = final_level
        self._save()

        if final_level > starting_level:
            await self._on_level_up(
                member, message.channel, record, starting_level, final_level, bonuses
            )

    async def _assign_level_role(self, member: discord.Member, level: int) -> None:
        role_ids = set(LEVEL_ROLES.values())
        # Remove the previous level role (and any older ones); level 1 has none.
        to_remove = [
            role for role in member.roles
            if role.id in role_ids and role.id != LEVEL_ROLES.get(level)
        ]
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
        bonuses: int,
    ) -> None:
        await self._assign_level_role(member, new_level)

        bar, _, percent = xp_bar(int(record["xp"]))
        role_mention = f"<@&{LEVEL_ROLES[new_level]}>" if new_level in LEVEL_ROLES else "—"
        embed = Embed(
            title="⚓ Level Up!",
            description=(
                f"{member.mention} reached **Level {new_level}** — "
                f"{LEVEL_NAMES.get(new_level, 'Member')}!\n{role_mention}"
            ),
            color=NAVY,
        )
        embed.add_field(name="XP bar", value=f"`{bar}` {percent}%", inline=False)
        if bonuses:
            embed.add_field(name="Level bonus", value=f"+{bonuses:,} XP", inline=True)
        embed.add_field(name="Total XP", value=f"{int(record['xp']):,}", inline=True)
        embed.add_field(name="Messages", value=str(record.get("messages", 0)), inline=True)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Navy • Every level comes with a bonus")

        target = await self._level_channel(channel)
        try:
            await target.send(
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
        embed.add_field(name="Total XP", value=f"{int(self._record(member.id)['xp']):,}", inline=True)
        embed.set_footer(text="Navy • Congratulations!")
        target = await self._level_channel(channel)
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
            embed.description = "No XP yet. Start chatting!"
        for rank, (user_id, record) in enumerate(users, 1):
            xp = int(record.get("xp", 0))
            bar, level, percent = xp_bar(xp)
            embed.add_field(
                name=f"{rank}. <@{user_id}> — Level {level}",
                value=f"`{bar}` {xp:,} XP ({percent}%)",
                inline=False,
            )
        embed.set_footer(text=f"Navy • Max level {MAX_LEVEL} = {MAX_XP:,} XP")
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
        bar, current_level, percent = xp_bar(xp)
        embed = Embed(title=f"⚓ Level • {target}", color=NAVY)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(
            name="Level",
            value=f"{current_level} ({LEVEL_NAMES.get(current_level, 'Member')})",
            inline=True,
        )
        embed.add_field(name="XP", value=f"{xp:,} / {MAX_XP:,}", inline=True)
        embed.add_field(name="Progress", value=f"`{bar}` {percent}%", inline=False)
        embed.add_field(name="Messages", value=str(record.get("messages", 0)), inline=True)
        embed.set_footer(text="Navy • Every level comes with a bonus")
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
        embed.add_field(
            name="Prize",
            value="1 month of Discord Nitro (€10) + 3 free Nitro trials",
            inline=False,
        )
        embed.add_field(
            name="How to join",
            value="[Join Navy](https://discord.gg/wzCQRyBJRa) and chat to earn XP.",
            inline=False,
        )
        embed.add_field(
            name="Max level",
            value=f"{MAX_LEVEL} — <@&{LEVEL_ROLES[MAX_LEVEL]}>",
            inline=False,
        )
        embed.set_footer(text="Navy • First to Level 100 wins")
        await interaction.response.send_message(
            f"🏁 Race announced in {interaction.channel.mention}.", ephemeral=True
        )
        target = await self._level_channel(interaction.channel)
        try:
            await target.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(roles=False),
            )
        except discord.HTTPException as exc:
            LOG.warning("Could not announce level race: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(LevelsCog(bot))
