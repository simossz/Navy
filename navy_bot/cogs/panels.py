"""Navy-branded verification, rules, and self-role panels."""

from __future__ import annotations

import logging

import discord
from discord import Embed
from discord.ext import commands

from navy_bot.cogs.roles import PANEL_EMBED as ROLES_EMBED, RolePanelView
from navy_bot.utils import NAVY, find_channel, is_staff

LOG = logging.getLogger("navy.panels")

VERIFY_EMBED = Embed(
    title="⚓ Welcome aboard Navy",
    description=(
        "Before joining the conversation, please confirm that you have read our rules.\n\n"
        "Tap **Verify** below to unlock the server and receive your member role."
    ),
    color=NAVY,
)
VERIFY_EMBED.add_field(
    name="🌊 A quick check",
    value="Be respectful, keep the community safe, and follow Discord's Terms of Service.",
    inline=False,
)
VERIFY_EMBED.set_footer(text="💙 NAVY  •  COMMUNITY VERIFICATION")

RULES_EMBED = Embed(
    title="⚓ Navy • Community Rules",
    description=(
        "Welcome to Navy. Help us keep this a friendly, safe, and enjoyable place for everyone.\n"
        "By staying in the server, you agree to follow these rules."
    ),
    color=NAVY,
)
RULES_EMBED.add_field(
    name="01  •  Be respectful",
    value="Treat everyone with kindness. Harassment, hate speech, discrimination, and personal attacks are not allowed.",
    inline=False,
)
RULES_EMBED.add_field(
    name="02  •  Use the right channels",
    value="Keep conversations in their relevant channels and use **#bot-commands** for bot commands.",
    inline=False,
)
RULES_EMBED.add_field(
    name="03  •  No spam or unsolicited ads",
    value="Avoid message flooding, disruptive content, and advertising without staff approval.",
    inline=False,
)
RULES_EMBED.add_field(
    name="04  •  Keep it safe for work",
    value="NSFW, graphic, or otherwise inappropriate content is not allowed.",
    inline=False,
)
RULES_EMBED.add_field(
    name="05  •  Use pings thoughtfully",
    value="Ping roles only when your message is relevant to the people receiving it.",
    inline=False,
)
RULES_EMBED.add_field(
    name="06  •  Follow staff guidance",
    value="Staff decisions help keep Navy welcoming. If you have a concern, contact a moderator.",
    inline=False,
)
RULES_EMBED.set_footer(text="💙 NAVY  •  RESPECT THE CREW")


class VerifyView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Verify",
        emoji="⚓",
        style=discord.ButtonStyle.primary,
        custom_id="navy:verify:confirm",
    )
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        member = interaction.user
        if guild is None or not isinstance(member, discord.Member):
            await interaction.response.send_message(
                "⚓ Please use this button in the Navy server.", ephemeral=True
            )
            return

        role_name = str(interaction.client.cfg.get("verify_role", "Verified")).strip()
        role = discord.utils.get(guild.roles, name=role_name)
        if role is None:
            await interaction.response.send_message(
                f"🌊 Verification is not configured yet. Please contact the staff (missing role: `{role_name}`).",
                ephemeral=True,
            )
            return
        if role in member.roles:
            await interaction.response.send_message(
                "💙 You're already verified. Welcome aboard!", ephemeral=True
            )
            return

        try:
            await member.add_roles(role, reason="Navy server verification")
        except discord.Forbidden:
            await interaction.response.send_message(
                "⚓ I can't assign the verification role. Please ask the staff to move my role above it.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            "💙 Verification complete — welcome aboard Navy!", ephemeral=True
        )


class PanelsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(VerifyView())

    async def _post(self, channel, embed: Embed, view=None) -> None:
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            async for message in channel.history(limit=30):
                if (
                    message.author == self.bot.user
                    and message.embeds
                    and message.embeds[0].title == embed.title
                ):
                    await message.edit(embed=embed, view=view)
                    return
            await channel.send(embed=embed, view=view)
        except discord.HTTPException as exc:
            LOG.warning("Could not post panel in %s: %s", channel.name, exc)

    @commands.hybrid_group(name="navy", description="Manage Navy server panels")
    async def navy(self, ctx: commands.Context) -> None:
        if ctx.invoked_subcommand is None:
            await ctx.send("Use `/navy init` to post or refresh the server panels.", ephemeral=True)

    @navy.command(name="init", description="Post or refresh the verification, rules, and roles panels")
    @is_staff()
    async def navy_init(self, ctx: commands.Context) -> None:
        guild = ctx.guild
        if guild is None:
            message = "⚓ Please use this command in the Navy server."
            if ctx.interaction:
                await ctx.send(message, ephemeral=True)
            else:
                await ctx.send(message)
            return
        if ctx.interaction:
            await ctx.defer(ephemeral=True)

        await self._post(find_channel(guild, "rules"), RULES_EMBED)
        await self._post(find_channel(guild, "rules"), VERIFY_EMBED, view=VerifyView())
        await self._post(find_channel(guild, "roles"), ROLES_EMBED, view=RolePanelView())

        try:
            invites = await guild.invites()
            invite = next((item for item in invites if item.max_age == 0 and item.max_uses == 0), None)
            if invite is None:
                target = find_channel(guild, "general")
                if isinstance(target, discord.TextChannel):
                    invite = await target.create_invite(
                        max_age=0, max_uses=0, reason="Create Navy permanent invite"
                    )
            if invite:
                await self._post(
                    find_channel(guild, "invite"),
                    Embed(
                        title="⚓ Your way back to Navy",
                        description=f"[Join the community]({invite.url})",
                        color=NAVY,
                    ).set_footer(text="💙 NAVY  •  PERMANENT INVITE"),
                )
        except discord.HTTPException as exc:
            LOG.warning("Could not create or fetch invite: %s", exc)

        banner = self.bot.base_dir / "assets" / "banner.png"
        if banner.exists():
            try:
                await guild.edit(banner=banner.read_bytes(), reason="Set Navy server banner")
            except discord.HTTPException as exc:
                LOG.warning("Could not set server banner: %s", exc)

        message = "💙 Navy verification, rules, and roles panels are ready."
        if ctx.interaction:
            await ctx.send(message, ephemeral=True)
        else:
            await ctx.send(message)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PanelsCog(bot))
