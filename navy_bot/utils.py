"""Shared Navy theme constants and command permissions."""

from __future__ import annotations

import discord
import discord.app_commands as app_commands

NAVY = discord.Color(0x172C53)

# Members need at least one of these roles to use the bot's slash commands.
COMMAND_ROLE_IDS = {
    1584243538630279309,
    1584243798228209754,
    1584243915962322984,
    1584243978268581909,
    1584244209127399465,
    1584244262332268615,
    1584244307047612537,
    1584244356083093645,
    1584244398701412514,
}


def is_admin():
    """Allow only server administrators."""

    async def predicate(interaction: discord.Interaction) -> bool:
        member = interaction.user
        if not isinstance(member, discord.Member):
            raise app_commands.CheckFailure("This command can only be used in the server.")
        if not member.guild_permissions.administrator:
            raise app_commands.CheckFailure("This command is for administrators only.")
        return True
    return app_commands.check(predicate)


def can_use_commands():
    """Allow administrators or members holding one of COMMAND_ROLE_IDS."""

    async def predicate(interaction: discord.Interaction) -> bool:
        member = interaction.user
        if not isinstance(member, discord.Member):
            raise app_commands.CheckFailure("This command can only be used in the server.")
        if member.guild_permissions.administrator:
            return True
        if any(role.id in COMMAND_ROLE_IDS for role in member.roles):
            return True
        raise app_commands.CheckFailure("You don't have a role that allows this command.")
    return app_commands.check(predicate)
