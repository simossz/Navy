"""Persistent self-role menus for colors, notifications, interests, and regions."""

from __future__ import annotations

import discord
import discord.app_commands as app_commands
from discord import Embed
from discord.ext import commands

from navy_bot.utils import NAVY, SELFROLE_GROUPS, find_channel, is_staff

PANEL_EMBED = Embed(
    title="⚓ Navy • Choose Your Roles",
    description=(
        "Personalize your place in the community. Choose from the menus below; "
        "selecting a role you already have will remove it.\n\n"
        "🌊 **Colors**  ·  🔔 **Notifications**  ·  ⭐ **Interests**  ·  🌍 **Regions**"
    ),
    color=NAVY,
)
PANEL_EMBED.set_footer(text="💙 NAVY  •  SELF-ROLES")


class RolePanelView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        for group, label, options in SELFROLE_GROUPS:
            select = discord.ui.Select(
                custom_id=f"navy:roles:{group}",
                placeholder=label,
                min_values=1,
                max_values=min(10, len(options)),
                options=[
                    discord.SelectOption(label=name, value=name, description=description)
                    for name, description in options.items()
                ],
            )
            select.callback = self._callback(group)
            self.add_item(select)

    @staticmethod
    def _callback(group: str):
        async def callback(interaction: discord.Interaction) -> None:
            guild = interaction.guild
            member = interaction.user
            if guild is None or not isinstance(member, discord.Member):
                await interaction.response.send_message(
                    "⚓ Please use this menu in the Navy server.", ephemeral=True
                )
                return

            names = list(interaction.data.get("values", []))
            roles = [role for role in (discord.utils.get(guild.roles, name=name) for name in names) if role]
            if not roles:
                await interaction.response.send_message(
                    "🌊 I couldn't find those roles. Please let the staff know.", ephemeral=True
                )
                return

            added, removed = [], []
            for role in roles:
                if role in member.roles:
                    await member.remove_roles(role, reason=f"Navy self-role: {group}")
                    removed.append(role.name)
                else:
                    await member.add_roles(role, reason=f"Navy self-role: {group}")
                    added.append(role.name)

            changes = []
            if added:
                changes.append("➕ Added: " + ", ".join(added))
            if removed:
                changes.append("➖ Removed: " + ", ".join(removed))
            await interaction.response.send_message(
                "⚓ Roles updated — " + " · ".join(changes), ephemeral=True
            )

        return callback


class RolesCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(RolePanelView())

    @app_commands.command(name="roles-panel", description="Post the Navy self-role panel in #roles")
    @is_staff()
    async def roles_panel(self, interaction: discord.Interaction) -> None:
        channel = find_channel(interaction.guild, "roles")
        if channel is None:
            await interaction.response.send_message(
                "⚓ I couldn't find the roles channel.", ephemeral=True
            )
            return
        await channel.send(embed=PANEL_EMBED, view=RolePanelView())
        await interaction.response.send_message(
            f"💙 Role panel posted in {channel.mention}.", ephemeral=True
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(RolesCog(bot))
