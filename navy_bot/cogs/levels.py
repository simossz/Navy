"""XP esponenziale, ruoli di livello con bonus, classifica e gara al livello massimo."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord import Embed
from discord.ext import commands

from navy_bot import settings
from navy_bot.utils import NAVY, command_allowed

LOG = logging.getLogger("navy.livelli")
STORE = Path(__file__).resolve().parents[2] / "data" / "levels.json"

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


def xp_params() -> tuple[int, int, int, int, float]:
    return (
        int(settings.get("levels.xp_per_message", 25)),
        int(settings.get("levels.cooldown", 20)),
        int(settings.get("levels.bonus_multiplier", 10)),
        int(settings.get("levels.max_xp", 100000)),
        float(settings.get("levels.growth", 1.05)),
    )


def build_thresholds(max_xp: int, growth: float) -> list[int]:
    values = [0] * (MAX_LEVEL + 1)
    base = max_xp * (growth - 1) / (growth ** (MAX_LEVEL - 1) - 1)
    for level in range(2, MAX_LEVEL + 1):
        values[level] = round(base * (growth ** (level - 1) - 1) / (growth - 1))
    values[MAX_LEVEL] = max_xp
    return values


def xp_for_level(level: int, max_xp: int | None = None, growth: float | None = None) -> int:
    if max_xp is None or growth is None:
        _, _, _, max_xp, growth = xp_params()
    if level <= 1:
        return 0
    if level >= MAX_LEVEL:
        return max_xp
    return build_thresholds(max_xp, growth)[level]


def level_from_xp(xp: int, max_xp: int | None = None, growth: float | None = None) -> int:
    if max_xp is None or growth is None:
        _, _, _, max_xp, growth = xp_params()
    values = build_thresholds(max_xp, growth)
    level = 1
    for candidate in range(1, MAX_LEVEL + 1):
        if xp >= values[candidate]:
            level = candidate
        else:
            break
    return level


def level_bonus(level: int, multiplier: int | None = None) -> int:
    if multiplier is None:
        multiplier = xp_params()[2]
    return multiplier * level


def xp_bar(xp: int, width: int = 12) -> tuple[str, int, int]:
    _, _, _, max_xp, growth = xp_params()
    level = level_from_xp(xp, max_xp, growth)
    if level >= MAX_LEVEL:
        return "█" * width, level, 100
    current = xp_for_level(level, max_xp, growth)
    nxt = xp_for_level(level + 1, max_xp, growth)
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
            LOG.exception("[LIVELLI] Impossibile caricare levels.json")
        return {"users": {}, "race": {"active": False, "winner_id": None, "channel_id": 0}}

    def _save(self) -> None:
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("[LIVELLI] Impossibile salvare levels.json")

    def _record(self, user_id: int) -> dict:
        return self.data["users"].setdefault(str(user_id), {"xp": 0, "level": 1, "messages": 0})

    async def _level_channel(self, fallback: discord.abc.Messageable) -> discord.abc.Messageable:
        channel_id = settings.get("channels.levels", 1584595939790688288)
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                LOG.warning("[LIVELLI] Canale %s non accessibile: %s", channel_id, exc)
                return fallback
        return channel

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        member = message.author
        tag_role_id = int(settings.get("roles.tag", 1584261273439445012))
        if not any(role.id == tag_role_id for role in member.roles):
            return

        xp_gain, cooldown, bonus_mult, max_xp, growth = xp_params()
        now = time.monotonic()
        if now - self.last_message.get(member.id, 0) < cooldown:
            return
        self.last_message[member.id] = now

        record = self._record(member.id)
        starting_level = int(record.get("level", 1))
        record["xp"] = int(record.get("xp", 0)) + xp_gain
        record["messages"] = int(record.get("messages", 0)) + 1

        awarded: set[int] = set()
        bonuses = 0
        while True:
            current_level = level_from_xp(record["xp"], max_xp, growth)
            if current_level <= starting_level or current_level in awarded:
                break
            awarded.add(current_level)
            bonus = level_bonus(current_level, bonus_mult)
            record["xp"] += bonus
            bonuses += bonus

        final_level = level_from_xp(record["xp"], max_xp, growth)
        record["level"] = final_level
        self._save()

        if final_level > starting_level:
            LOG.info(
                "[LIVELLI] %s (%s) livello %s -> %s | +%s XP bonus | totale %s",
                member, member.id, starting_level, final_level, bonuses, record["xp"],
            )
            await self._on_level_up(
                member, message.channel, record, starting_level, final_level, bonuses
            )

    async def _assign_level_role(self, member: discord.Member, level: int) -> None:
        role_ids = set(LEVEL_ROLES.values())
        to_remove = [
            role for role in member.roles
            if role.id in role_ids and role.id != LEVEL_ROLES.get(level)
        ]
        target = member.guild.get_role(LEVEL_ROLES.get(level, 0))
        try:
            if to_remove:
                await member.remove_roles(*to_remove, reason="Aumento di livello Navy")
            if target and target not in member.roles:
                await member.add_roles(target, reason=f"Livello Navy {level}")
        except discord.Forbidden:
            LOG.error("[LIVELLI] Impossibile gestire i ruoli di livello: sposta il mio ruolo sopra")
        except discord.HTTPException as exc:
            LOG.warning("[LIVELLI] Aggiornamento ruoli fallito: %s", exc)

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
            title="⚓ Livello sbloccato!",
            description=(
                f"{member.mention} ha raggiunto il **Livello {new_level}** — "
                f"{LEVEL_NAMES.get(new_level, 'Member')}!\n{role_mention}"
            ),
            color=NAVY,
        )
        embed.add_field(name="Barra XP", value=f"`{bar}` {percent}%", inline=False)
        if bonuses:
            embed.add_field(name="Bonus livello", value=f"+{bonuses:,} XP", inline=True)
        embed.add_field(name="XP totale", value=f"{int(record['xp']):,}", inline=True)
        embed.add_field(name="Messaggi", value=str(record.get("messages", 0)), inline=True)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Navy • Ogni livello dà un bonus")

        target = await self._level_channel(channel)
        try:
            await target.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=False),
            )
        except discord.HTTPException as exc:
            LOG.warning("[LIVELLI] Invio embed di livello fallito: %s", exc)

        await self._check_race(member, target, new_level)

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
            title="🏆 Gara vinta!",
            description=(
                f"{member.mention} è il primo a raggiungere il **Livello {MAX_LEVEL}** e vince la gara!\n"
                f"<@&{LEVEL_ROLES[MAX_LEVEL]}>"
            ),
            color=NAVY,
        )
        embed.add_field(name="XP totale", value=f"{int(self._record(member.id)['xp']):,}", inline=True)
        embed.set_footer(text="Navy • Complimenti!")
        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=False),
            )
            LOG.info("[LIVELLI] Gara vinta da %s (%s)", member, member.id)
        except discord.HTTPException as exc:
            LOG.warning("[LIVELLI] Annuncio vincitore fallito: %s", exc)

    def _leaderboard_embed(self) -> Embed:
        _, _, _, max_xp, _ = xp_params()
        users = sorted(
            self.data["users"].items(),
            key=lambda item: int(item[1].get("xp", 0)),
            reverse=True,
        )[:10]
        embed = Embed(title="⚓ Classifica di Navy", color=NAVY)
        if not users:
            embed.description = "Nessuna XP ancora. Inizia a chattare!"
        for rank, (user_id, record) in enumerate(users, 1):
            xp = int(record.get("xp", 0))
            bar, level, percent = xp_bar(xp)
            embed.add_field(
                name=f"{rank}. <@{user_id}> — Livello {level}",
                value=f"`{bar}` {xp:,} XP ({percent}%)",
                inline=False,
            )
        embed.set_footer(text=f"Navy • Livello massimo {MAX_LEVEL} = {max_xp:,} XP")
        return embed

    @app_commands.command(name="classifica", description="Mostra la classifica XP di Navy")
    @command_allowed("classifica")
    async def leaderboard(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=self._leaderboard_embed())

    @app_commands.command(name="livello", description="Controlla il tuo livello o quello di un altro membro")
    @command_allowed("livello")
    @app_commands.describe(member="Membro da controllare (default: tu)")
    async def level(self, interaction: discord.Interaction, member: discord.Member | None = None):
        _, _, _, max_xp, _ = xp_params()
        target = member or interaction.user
        record = self._record(target.id)
        xp = int(record.get("xp", 0))
        bar, current_level, percent = xp_bar(xp)
        embed = Embed(title=f"⚓ Livello • {target}", color=NAVY)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(
            name="Livello",
            value=f"{current_level} ({LEVEL_NAMES.get(current_level, 'Member')})",
            inline=True,
        )
        embed.add_field(name="XP", value=f"{xp:,} / {max_xp:,}", inline=True)
        embed.add_field(name="Progresso", value=f"`{bar}` {percent}%", inline=False)
        embed.add_field(name="Messaggi", value=str(record.get("messages", 0)), inline=True)
        embed.set_footer(text="Navy • Ogni livello dà un bonus")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="gara-livelli", description="Avvia la gara: il primo al livello massimo vince")
    @command_allowed("gara-livelli")
    async def level_race(self, interaction: discord.Interaction) -> None:
        race = self.data.get("race", {})
        if race.get("active"):
            await interaction.response.send_message("🏁 Una gara di livelli è già in corso.", ephemeral=True)
            return
        race.update({"active": True, "winner_id": None, "channel_id": interaction.channel.id})
        self._save()
        embed = Embed(
            title="🏁 Gara di livelli avviata",
            description=f"Il primo membro a raggiungere il **Livello {MAX_LEVEL}** vince! Buona fortuna.",
            color=NAVY,
        )
        embed.add_field(name="Premio", value="1 month of Discord Nitro (€10) + 3 free Nitro trials", inline=False)
        embed.add_field(name="Come partecipare", value="[Entra in Navy](https://discord.gg/wzCQRyBJRa) e chatta per guadagnare XP.", inline=False)
        embed.add_field(name="Livello massimo", value=f"{MAX_LEVEL} — <@&{LEVEL_ROLES[MAX_LEVEL]}>", inline=False)
        embed.set_footer(text="Navy • Il primo al Livello 100 vince")
        await interaction.response.send_message("🏁 Gara avviata.", ephemeral=True)
        target = await self._level_channel(interaction.channel)
        try:
            await target.send(embed=embed, allowed_mentions=discord.AllowedMentions(roles=False))
            LOG.info("[LIVELLI] Gara avviata da %s", interaction.user)
        except discord.HTTPException as exc:
            LOG.warning("[LIVELLI] Annuncio gara fallito: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(LevelsCog(bot))
