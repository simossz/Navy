"""Applica la palette sfumata ai ruoli Colori di Navy.

Esegui sul tuo host (dove DISCORD_TOKEN è impostato):
    python update_colors.py
"""

from __future__ import annotations

import asyncio
import logging
import os

import discord

logging.basicConfig(
    level=logging.INFO,
    datefmt="%Y-%m-%d %H:%M:%S",
    format="%(asctime)s | %(levelname)-7s | %(name)-18s | %(message)s",
)
LOG = logging.getLogger("navy.colori")

GUILD_ID = 1584242140387483739

# (ID ruolo, nome italiano, colore) — dal più chiaro al più scuro
PALETTE = [
    (1584245748411932712, "Ghiaccio Puro", 0xF0F9FF),
    (1584245776194732093, "Brina", 0xC5E8FC),
    (1584251967193219152, "Cielo", 0x97D4F7),
    (1584252898962051312, "Azzurro", 0x69BDEC),
    (1584254315772776600, "Acciaio", 0x648BB9),
    (1584253893401903174, "Cobalto", 0x2563C1),
    (1584254236831518751, "Blu Scuro", 0x184599),
    (1584245286472130652, "Blu Notte", 0x172C53),
]


async def main() -> None:
    token = os.getenv("DISCORD_TOKEN") or os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        raise SystemExit("Imposta DISCORD_TOKEN prima di avviare lo script.")

    async with discord.Client(intents=discord.Intents.default()) as client:
        await client.login(token)
        guild = client.get_guild(GUILD_ID) or await client.fetch_guild(GUILD_ID)
        roles = await guild.fetch_roles()
        by_id = {role.id: role for role in roles}
        by_name = {role.name.casefold(): role for role in roles}

        for role_id, name, color in PALETTE:
            role = by_id.get(role_id) or by_name.get(name.casefold())
            if role is None:
                role = await guild.create_role(
                    name=name, color=discord.Color(color), reason="Ripristino ruolo colore Navy"
                )
                LOG.info("[CREATO] %s (#%06X) -> %s", name, color, role.id)
                continue
            # Per il Blu Scuro aggiorno solo il colore, lasciando il nome scelto sul server.
            kwargs = {"reason": "Palette colori Navy", "color": discord.Color(color)}
            if role_id != 1584254236831518751:
                kwargs["name"] = name
            await role.edit(**kwargs)
            LOG.info("[AGGIORNATO] %s (#%06X) -> %s", role.name, color, role.id)

        LOG.info("[FINE] Palette applicata: %d ruoli", len(PALETTE))


asyncio.run(main())
