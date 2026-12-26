"""Sistema ticket di Navy, configurabile dalla dashboard."""

from __future__ import annotations

import io
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

import discord
import discord.app_commands as app_commands
from discord import Embed, File, PermissionOverwrite
from discord.ext import commands

from navy_bot import settings
from navy_bot.utils import NAVY, command_allowed

LOG = logging.getLogger("navy.ticket")


def over(**flags: bool) -> PermissionOverwrite:
    return PermissionOverwrite(**flags)


STORE = Path(__file__).resolve().parents[2] / "data" / "tickets.json"


def _color() -> discord.Color:
    raw = str(settings.get("tickets.color", "#172C53")).lstrip("#")
    try:
        return discord.Color(int(raw, 16))
    except ValueError:
        return NAVY


def _find_channel(guild: discord.Guild, value: str):
    if not value:
        return None
    if value.isdigit():
        channel = guild.get_channel(int(value))
        if channel:
            return channel
    return discord.utils.get(guild.text_channels, name=value)


def _support_ids() -> set[int]:
    return {int(x) for x in settings.get("tickets.support_role_ids", [])}


class TicketModal(discord.ui.Modal, title="Apri un ticket"):
    oggetto = discord.ui.TextInput(
        label="Oggetto", placeholder="Di cosa hai bisogno?", min_length=3, max_length=80
    )
    dettagli = discord.ui.TextInput(
        label="Dettagli", style=discord.TextStyle.paragraph,
        placeholder="Descrivi la tua richiesta…", min_length=5, max_length=800,
    )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("TicketsCog")
        if cog is None:
            await interaction.response.send_message("🌊 Il sistema ticket non è disponibile.", ephemeral=True)
            return
        await cog.create_ticket(
            interaction, str(self.oggetto.value).strip(), str(self.dettagli.value).strip()
        )


class TicketOpenView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Apri ticket", emoji="⚓", style=discord.ButtonStyle.primary,
        custom_id="navy:ticket:open",
    )
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog = interaction.client.get_cog("TicketsCog")
        if cog is None:
            await interaction.response.send_message("🌊 Il sistema ticket non è disponibile.", ephemeral=True)
            return
        if not settings.get("commands.ticket.enabled", True):
            await interaction.response.send_message("⚓ I ticket sono disattivati al momento.", ephemeral=True)
            return
        await interaction.response.send_modal(TicketModal())


class TicketControlsView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Prendi in carico", emoji="🙋", style=discord.ButtonStyle.secondary,
        custom_id="navy:ticket:claim",
    )
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog = interaction.client.get_cog("TicketsCog")
        if cog is None or not isinstance(interaction.channel, discord.TextChannel):
            return
        await cog.claim_ticket(interaction, interaction.channel)

    @discord.ui.button(
        label="Chiudi ticket", emoji="🔒", style=discord.ButtonStyle.danger,
        custom_id="navy:ticket:close",
    )
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog = interaction.client.get_cog("TicketsCog")
        if cog is None or not isinstance(interaction.channel, discord.TextChannel):
            return
        await cog.close_ticket(interaction, interaction.channel)


class TicketsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.data: dict = self._load()
        self.open_tickets: set[int] = set(self.data.get("open_tickets", []))
        self.panel_id: int | None = self.data.get("panel_id")
        self._posted = False

    # ---- Persistenza ----

    @staticmethod
    def _load() -> dict:
        try:
            if STORE.exists():
                loaded = json.loads(STORE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    loaded.setdefault("open_tickets", [])
                    loaded.setdefault("panel_id", None)
                    return loaded
        except (OSError, ValueError):
            LOG.exception("[TICKET] Impossibile caricare tickets.json")
        return {"open_tickets": [], "panel_id": None}

    def _save(self) -> None:
        self.data["open_tickets"] = sorted(self.open_tickets)
        self.data["panel_id"] = self.panel_id
        try:
            STORE.parent.mkdir(parents=True, exist_ok=True)
            STORE.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            LOG.exception("[TICKET] Impossibile salvare tickets.json")

    # ---- Helper ----

    def _guild(self):
        if self.bot.guild_id:
            return self.bot.get_guild(self.bot.guild_id)
        return self.bot.guilds[0] if self.bot.guilds else None

    def _panel_embed(self) -> Embed:
        return Embed(
            title=str(settings.get("tickets.panel_title", "⚓ Assistenza Navy")),
            description=str(settings.get("tickets.panel_message", "Apri un ticket per ricevere assistenza.")),
            color=_color(),
        )

    async def _find_channel(self, key: str):
        guild = self._guild()
        if guild is None:
            return None
        channel = _find_channel(guild, str(settings.get(key, "")))
        if channel:
            return channel
        try:
            return await self.bot.fetch_channel(int(settings.get(key, 0)))
        except (TypeError, ValueError, discord.NotFound, discord.Forbidden, discord.HTTPException):
            return None

    async def _category(self, guild: discord.Guild) -> discord.CategoryChannel | None:
        name = str(settings.get("tickets.category_name", "Tickets"))
        cat = discord.utils.get(guild.categories, name=name)
        support = [r for r in (guild.get_role(rid) for rid in _support_ids()) if r]
        overwrites: dict = {
            guild.default_role: over(view_channel=False),
            guild.me: over(view_channel=True, send_messages=True, manage_channels=True),
            **{r: over(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True) for r in support},
        }
        if cat is None:
            cat = await guild.create_category(name, overwrites=overwrites, reason="Categoria ticket Navy")
            LOG.info("[TICKET] Categoria creata: %s", name)
        else:
            await cat.edit(overwrites=overwrites, reason="Aggiornamento permessi ticket")
        return cat

    def _is_support(self, member: discord.Member) -> bool:
        return member.guild_permissions.administrator or any(r.id in _support_ids() for r in member.roles)

    async def _log_channel(self):
        return await self._find_channel("tickets.log_channel_name")

    @staticmethod
    def _safe_name(value: str) -> str:
        return (re.sub(r"[^a-z0-9\-_]", "-", value.lower()).strip("-") or "utente")[:24]

    async def _transcript(self, channel: discord.TextChannel, closer: discord.Member) -> tuple[File, int]:
        lines = [
            f"=== TRASCRIZIONE TICKET #{channel.name} ===",
            f"Chiuso da: {closer}",
            f"Data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            "=" * 48,
            "",
        ]
        history = [m async for m in channel.history(limit=1000)]
        for m in reversed(history):
            when = m.created_at.strftime("%Y-%m-%d %H:%M")
            body = m.content or "[nessun testo]"
            files = " ".join(f"[allegato: {a.filename}]" for a in m.attachments)
            lines.append(f"[{when}] {m.author}: {body} {files}".rstrip())
        return File(io.BytesIO("\n".join(lines).encode("utf-8")), filename=f"transcript-{channel.name}.txt"), len(history)

    # ---- Pannello ----

    async def cog_load(self) -> None:
        self.bot.add_view(TicketOpenView())
        self.bot.add_view(TicketControlsView())

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._posted:
            return
        self._posted = True
        await self._post_panel()

    async def on_settings_changed(self) -> None:
        self.bot.add_view(TicketOpenView())
        self.bot.add_view(TicketControlsView())
        await self._post_panel()

    async def _post_panel(self) -> None:
        channel = await self._find_channel("tickets.channel_name")
        if not isinstance(channel, discord.TextChannel):
            LOG.warning("[TICKET] Canale pannello non trovato")
            return
        embed = self._panel_embed()
        view = TicketOpenView()
        view.children[0].label = str(settings.get("tickets.button_label", "Apri ticket"))
        controls = TicketControlsView()
        controls.children[1].label = str(settings.get("tickets.close_label", "Chiudi ticket"))
        self.bot.add_view(controls)

        target = None
        if self.panel_id:
            try:
                target = await channel.fetch_message(self.panel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                target = None
        if target is None:
            try:
                async for message in channel.history(limit=30):
                    if message.author == self.bot.user and message.embeds and message.embeds[0].title == embed.title:
                        target = message
                        break
            except discord.HTTPException:
                pass
        try:
            if target is None:
                target = await channel.send(embed=embed, view=view)
            else:
                await target.edit(embed=embed, view=view)
            self.panel_id = target.id
            self._save()
            LOG.info("[TICKET] Pannello pronto in #%s (messaggio %s)", channel.name, target.id)
        except discord.HTTPException as exc:
            LOG.error("[TICKET] Impossibile pubblicare il pannello: %s", exc)

    # ---- Azioni ----

    async def create_ticket(self, interaction: discord.Interaction, oggetto: str, dettagli: str) -> None:
        guild = interaction.guild
        user = interaction.user
        if guild is None or not isinstance(user, discord.Member):
            await interaction.response.send_message("⚓ Apri il ticket nel server.", ephemeral=True)
            return
        cat = await self._category(guild)
        if cat is None:
            await interaction.response.send_message("🌊 Categoria ticket non disponibile.", ephemeral=True)
            return

        index = sum(1 for c in guild.text_channels if c.name.startswith("ticket-")) + 1
        name = f"ticket-{self._safe_name(user.name)}-{index}"[:90]
        support = [r for r in (guild.get_role(rid) for rid in _support_ids()) if r]
        overwrites: dict = {
            guild.default_role: over(view_channel=False),
            user: over(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
            guild.me: over(view_channel=True, send_messages=True, manage_channels=True),
            **{r: over(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True) for r in support},
        }
        channel = await guild.create_text_channel(name, category=cat, overwrites=overwrites, reason=f"Ticket di {user}")
        self.open_tickets.add(channel.id)
        self._save()

        embed = Embed(
            title="🎫 Ticket aperto",
            description=f"Autore: {user.mention}\n\n**{oggetto}**\n\n{dettagli}",
            color=_color(),
        )
        controls = TicketControlsView()
        controls.children[1].label = str(settings.get("tickets.close_label", "Chiudi ticket"))
        support_ids = sorted(_support_ids())
        ping = " ".join(f"<@&{rid}>" for rid in support_ids)
        await channel.send(
            content=" ".join(part for part in (user.mention, ping) if part),
            embed=embed,
            view=controls,
            allowed_mentions=discord.AllowedMentions(
                users=[user],
                roles=[discord.Object(id=rid) for rid in support_ids],
            ),
        )
        await interaction.response.send_message(f"💙 Ticket creato: {channel.mention}", ephemeral=True)

        log_channel = await self._log_channel()
        if log_channel:
            try:
                await log_channel.send(embed=Embed(
                    title="🎫 Nuovo ticket",
                    description=f"**{oggetto}**\n\nAutore: {user} (`{user.id}`)\nCanale: {channel.mention}",
                    color=_color(),
                ))
            except discord.HTTPException as exc:
                LOG.warning("[TICKET] Log apertura fallito: %s", exc)
        LOG.info("[TICKET] Aperto da %s (%s) -> #%s", user, user.id, channel.name)

    async def claim_ticket(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        member = interaction.user
        if not isinstance(member, discord.Member) or not self._is_support(member):
            await interaction.response.send_message("⛔ Solo lo staff può prendere in carico il ticket.", ephemeral=True)
            return
        await channel.set_permissions(
            member, view_channel=True, send_messages=True, read_message_history=True,
            reason="Ticket preso in carico",
        )
        await interaction.response.send_message(f"🙋 {member.mention} ha preso in carico il ticket.")
        LOG.info("[TICKET] Preso in carico da %s in #%s", member, channel.name)

    async def close_ticket(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        if channel.id not in self.open_tickets:
            await interaction.response.send_message("❌ Questo non è un ticket aperto.", ephemeral=True)
            return
        member = interaction.user
        first = None
        async for message in channel.history(limit=100, oldest_first=True):
            if message.author == self.bot.user:
                first = message
                break
        is_author = isinstance(member, discord.Member) and bool(first and any(u.id == member.id for u in first.mentions))
        is_staff = isinstance(member, discord.Member) and self._is_support(member)
        if not is_author and not is_staff:
            await interaction.response.send_message("⛔ Solo l'autore o lo staff può chiudere il ticket.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        transcript, count = await self._transcript(channel, member)
        log_channel = await self._log_channel()
        if log_channel:
            try:
                await log_channel.send(embed=Embed(
                    title="🔒 Ticket chiuso",
                    description=f"**Canale:** `{channel.name}`\n**Chiuso da:** {member}\n**Messaggi:** {count}",
                    color=_color(),
                ), file=transcript)
            except discord.HTTPException as exc:
                LOG.warning("[TICKET] Trascrizione non inviata: %s", exc)

        if first and first.mentions:
            try:
                await first.mentions[0].send(embed=Embed(
                    title="🎫 Ticket chiuso",
                    description=f"Il tuo ticket `{channel.name}` è stato chiuso. La trascrizione è stata salvata dallo staff.",
                    color=_color(),
                ))
            except discord.HTTPException:
                pass

        self.open_tickets.discard(channel.id)
        self._save()
        await channel.delete(reason=f"Ticket chiuso da {member}")
        await interaction.edit_original_response(content="🔒 Ticket chiuso e trascritto.")
        LOG.info("[TICKET] Chiuso da %s -> #%s (%d messaggi)", member, channel.name, count)

    @app_commands.command(name="ticket", description="Apri un ticket con lo staff")
    @command_allowed("ticket")
    async def ticket_cmd(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(TicketModal())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketsCog(bot))
