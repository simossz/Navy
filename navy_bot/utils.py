"""Shared constants and helpers for Navy cogs."""

from __future__ import annotations

from datetime import datetime, timezone

import discord
import discord.app_commands as app_commands
from discord import Color, Embed, PermissionOverwrite

NAVY = Color(0x172C53)
STAFF_ROLES = ("Staff", "Moderator", "Admin")

CHANNELS = {
    "rules": "📜・rules",
    "announcements": "📢・announcements",
    "updates": "🔄・updates",
    "roles": "🎭・roles",
    "invite": "🔗・invite",
    "general": "💬・general",
    "media": "📸・media",
    "music": "🎵・music",
    "late_night": "💭・late-night",
    "polls": "📊・polls",
    "bot_commands": "🤖・bot-commands",
    "gaming": "🎮・gaming",
    "movies_and_anime": "🎬・movies-and-anime",
    "art_and_design": "🎨・art-and-design",
    "study_lounge": "📚・study-lounge",
    "staff_chat": "💬・staff-chat",
    "staff_announcements": "📣・staff-announcements",
    "mod_logs": "📋・mod-logs",
    "navy_radio": "🎵・navy-radio",
    "afk": "💤・afk",
}

SELFROLE_GROUPS = [
    ("colors", "🎨 Colors", {
        "Sky": "Light sky blue", "Azure": "Azure blue", "Cobalt": "Cobalt blue",
        "Midnight": "Navy blue", "Slate": "Light slate gray", "Steel": "Steel gray",
    }),
    ("notifications", "🔔 Notifications", {
        "Announcements Ping": "Important announcements",
        "Updates Ping": "Server updates",
        "Events Ping": "Events and activities",
        "Giveaways Ping": "Giveaways",
        "Polls Ping": "Community polls",
        "VC & Music Ping": "Voice chat and music",
        "Late Night Ping": "Late-night chat",
        "Revive Chat Ping": "Bring the chat back to life",
    }),
    ("interests", "⭐ Interests", {
        "Music": "Music", "Gaming": "Video games", "Movies & Series": "Movies and TV shows",
        "Anime & Manga": "Anime and manga", "Art & Design": "Art and design",
        "Photography": "Photography", "Coding & Tech": "Coding and technology",
        "Reading": "Reading", "Sports": "Sports", "Study & Focus": "Study and focus",
    }),
    ("regions", "🌍 Regions", {
        "Europe": "Europe", "North America": "North America", "South America": "South America",
        "Asia": "Asia", "Africa": "Africa", "Oceania": "Oceania",
    }),
]


def over(**flags: bool) -> PermissionOverwrite:
    return PermissionOverwrite(**flags)


def find_channel(guild: discord.Guild | None, key: str):
    """Find a text channel by symbolic key or literal name."""
    if guild is None:
        return None
    return discord.utils.get(guild.text_channels, name=CHANNELS.get(key, key))


def has_staff(member: discord.Member) -> bool:
    return member.guild_permissions.administrator or any(r.name in STAFF_ROLES for r in member.roles)


def is_staff():
    """Slash-command check for staff-only actions."""

    async def predicate(interaction: discord.Interaction) -> bool:
        member = interaction.user
        if not isinstance(member, discord.Member):
            raise app_commands.CheckFailure("This command can only be used in the server.")
        if not has_staff(member):
            raise app_commands.CheckFailure("You need a Staff, Moderator, or Admin role.")
        return True

    return app_commands.check(predicate)


def log_embed(title: str, description: str) -> Embed:
    embed = Embed(title=title, description=description, color=NAVY)
    embed.set_footer(text="NAVY  •  MODERATION LOGS")
    embed.timestamp = datetime.now(timezone.utc)
    return embed


def dt(value: datetime | None) -> str:
    return f"<t:{int(value.timestamp())}:f>" if value else "—"
