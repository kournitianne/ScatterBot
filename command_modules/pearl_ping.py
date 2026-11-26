from __future__ import annotations

import logging

import discord
from discord import ui


logger = logging.getLogger(__name__)


class PearlPingView(ui.View):
    def __init__(self, role_settings: dict[str, dict], member: discord.Member):
        super().__init__(timeout=300)
        self.role_settings = role_settings
        member_role_ids = {member_role.id for member_role in member.roles}
        self.selected_keys = [
            key
            for key, setting in role_settings.items()
            if setting["role_id"] in member_role_ids
        ]
        options = []
        for key, setting in role_settings.items():
            role_id = setting["role_id"]
            role = member.guild.get_role(role_id) if role_id else None
            if role is None:
                if role_id:
                    logger.warning(
                        "Pearl ping role %s (%s) is configured but missing from guild %s",
                        setting["label"],
                        role_id,
                        member.guild.id,
                    )
                continue
            options.append(
                discord.SelectOption(
                    label=setting["label"][:100],
                    value=key,
                    default=role_id in member_role_ids,
                )
            )

        self.role_select = ui.Select(
            placeholder="Choose one or more pearl ping roles",
            min_values=0,
            max_values=max(1, len(options)),
            options=options or [
                discord.SelectOption(
                    label="No ping roles configured",
                    value="not_configured",
                    default=True,
                )
            ],
            disabled=not options,
        )
        self.role_select.callback = self.select_roles
        self.add_item(self.role_select)

    async def select_roles(self, interaction: discord.Interaction) -> None:
        self.selected_keys = [
            key for key in self.role_select.values
            if key in self.role_settings
        ]
        await interaction.response.defer(ephemeral=True)

    async def update_roles(self, interaction: discord.Interaction, *, add: bool) -> None:
        if not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "❌ I couldn't find your server member record.",
                ephemeral=True,
            )
            return
        if not self.selected_keys:
            await interaction.response.send_message(
                "Choose at least one role from the menu first.",
                ephemeral=True,
            )
            return

        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "❌ This command can only be used in a server.",
                ephemeral=True,
            )
            return

        roles = []
        unavailable = []
        for key in self.selected_keys:
            setting = self.role_settings[key]
            role = guild.get_role(setting["role_id"]) if setting["role_id"] else None
            if role is None:
                unavailable.append(setting["label"])
            else:
                roles.append(role)

        if unavailable:
            await interaction.response.send_message(
                "❌ These roles are not configured or no longer exist: "
                + ", ".join(unavailable),
                ephemeral=True,
            )
            return

        try:
            if add:
                await interaction.user.add_roles(*roles, reason="Pearl ping opt-in")
                action = "Added"
            else:
                await interaction.user.remove_roles(*roles, reason="Pearl ping opt-out")
                action = "Removed"
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ I can't update your roles. The bot needs Manage Roles, and its role "
                "must be above the pearl ping roles.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as exc:
            await interaction.response.send_message(
                f"❌ Discord couldn't update your roles (HTTP {exc.status}).",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"{action} {len(roles)} pearl ping role(s).",
            ephemeral=True,
        )

    @ui.button(label="Add selected", style=discord.ButtonStyle.success)
    async def add_selected(self, interaction: discord.Interaction, button: ui.Button):
        await self.update_roles(interaction, add=True)

    @ui.button(label="Remove selected", style=discord.ButtonStyle.danger)
    async def remove_selected(self, interaction: discord.Interaction, button: ui.Button):
        await self.update_roles(interaction, add=False)


async def handle_pearlping(
    interaction: discord.Interaction,
    role_settings: dict[str, dict],
) -> None:
    if not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message(
            "❌ This command can only be used in a server.",
            ephemeral=True,
        )
        return

    view = PearlPingView(role_settings, interaction.user)
    missing_count = sum(
        1 for setting in role_settings.values() if setting["role_id"] is None
    )
    description = (
        "Choose the pearl milestones you want to be notified about, then add or remove "
        "the selected roles. You can choose multiple roles."
    )
    if missing_count:
        description += (
            f"\n{missing_count} milestone role(s) still need role IDs configured."
        )
    if not any(option.value != "not_configured" for option in view.role_select.options):
        description += "\nNo milestone ping roles are currently available to select."

    await interaction.response.send_message(
        description,
        view=view,
        ephemeral=True,
    )


async def send_crossed_milestones(
    interaction: discord.Interaction,
    *,
    village: str,
    old_village_count: int,
    new_village_count: int,
    old_total: int,
    new_total: int,
    role_settings: dict[str, dict],
) -> None:
    crossed = []
    for setting in role_settings.values():
        if setting["role_id"] is None:
            continue
        if setting["village"] is not None and setting["village"] != village:
            continue

        old_count, new_count = (
            (old_total, new_total)
            if setting["village"] is None
            else (old_village_count, new_village_count)
        )
        threshold = setting["threshold"]
        if old_count < threshold <= new_count:
            role = interaction.guild.get_role(setting["role_id"]) if interaction.guild else None
            if role is not None:
                crossed.append((role, setting["label"], threshold))
            else:
                logger.warning(
                    "Pearl ping role %s (%s) is configured but missing from guild",
                    setting["label"],
                    setting["role_id"],
                )

    if not crossed:
        return

    channel = interaction.channel
    if channel is None:
        raise RuntimeError("The point submission channel is unavailable for milestone pings.")

    role_mentions = " ".join(role.mention for role, _, _ in crossed)
    details = "\n".join(
        f"**{label}** — {threshold} pearls plotted."
        for _, label, threshold in crossed
    )
    await channel.send(
        content=f"{role_mentions}\n{details}",
        allowed_mentions=discord.AllowedMentions(
            everyone=False,
            users=False,
            roles=[role for role, _, _ in crossed],
            replied_user=False,
        ),
    )
