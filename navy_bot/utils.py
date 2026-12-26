"""Costanti del tema Navy e permessi dei comandi."""

from __future__ import annotations

import discord
import discord.app_commands as app_commands

from navy_bot import settings

NAVY = discord.Color(0x172C53)

# I membri devono avere almeno uno di questi ruoli per usare i comandi riservati.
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
    """Consente solo agli amministratori del server."""

    async def predicate(interaction: discord.Interaction) -> bool:
        member = interaction.user
        if not isinstance(member, discord.Member):
            raise app_commands.CheckFailure("Questo comando è utilizzabile solo nel server.")
        if not member.guild_permissions.administrator:
            raise app_commands.CheckFailure("Questo comando è riservato agli amministratori.")
        return True
    return app_commands.check(predicate)


def command_allowed(name: str):
    """Verifica che il comando sia attivo e che l'utente abbia i ruoli richiesti."""

    async def predicate(interaction: discord.Interaction) -> bool:
        cfg = settings.get(f"commands.{name}", {})
        if not cfg.get("enabled", True):
            raise app_commands.CheckFailure(f"`/{name}` è disattivato al momento.")
        member = interaction.user
        if not isinstance(member, discord.Member):
            raise app_commands.CheckFailure("Questo comando è utilizzabile solo nel server.")
        if cfg.get("admin_only", False):
            if member.guild_permissions.administrator:
                return True
            raise app_commands.CheckFailure("Questo comando è riservato agli amministratori.")
        allowed_ids = {int(value) for value in cfg.get("role_ids", [])}
        if not allowed_ids:
            return True
        if member.guild_permissions.administrator:
            return True
        if any(role.id in allowed_ids for role in member.roles):
            return True
        raise app_commands.CheckFailure("Non hai un ruolo che consente questo comando.")

    return app_commands.check(predicate)


def can_use_commands():
    """Consente agli amministratori o a chi ha uno dei ruoli COMMAND_ROLE_IDS."""

    async def predicate(interaction: discord.Interaction) -> bool:
        member = interaction.user
        if not isinstance(member, discord.Member):
            raise app_commands.CheckFailure("Questo comando è utilizzabile solo nel server.")
        if member.guild_permissions.administrator:
            return True
        if any(role.id in COMMAND_ROLE_IDS for role in member.roles):
            return True
        raise app_commands.CheckFailure("Non hai un ruolo che consente questo comando.")
    return app_commands.check(predicate)
