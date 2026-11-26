from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date, timedelta

import discord
from discord import ui


class DailyStatsView(ui.View):
    RANGE_LABELS = {
        "7": "Past 7 days",
        "14": "Past 14 days",
        "month": "This month",
        "previous_month": "Previous month",
    }

    def __init__(self, daily_stats: dict, *, title: str, note: str):
        super().__init__(timeout=7 * 24 * 60 * 60)
        self.daily_stats = daily_stats
        self.overall_title = title
        self.note = note
        self.mappers = daily_stats.get("mapper_breakdown", [])
        self.village_totals = daily_stats.get("village_breakdown", [])
        self.villages = [entry["village"] for entry in self.village_totals]
        if not self.villages:
            fallback_totals = {}
            for mapper in self.mappers:
                for village, count in mapper["villages"].items():
                    fallback_totals[village] = fallback_totals.get(village, 0) + count
            self.villages = sorted(
                fallback_totals,
                key=lambda village: (
                    village.casefold() != "dogville",
                    -fallback_totals[village],
                    village.casefold(),
                ),
            )
        self.mode = "overall"
        self.page = 0
        self.range_mode = "7"
        if len(self.villages) <= 1:
            self.remove_item(self.village_button)
        self.update_buttons()

    def total_pages(self) -> int:
        if self.mode == "village":
            return max(1, len(self.villages))
        return max(1, (len(self.mappers) - 1) // 20 + 1)

    def selected_daily_colors(self) -> list[dict]:
        if self.mode == "village":
            daily_colors = self.daily_stats.get(
                "rarest_colors_by_village", {}
            ).get(self.villages[self.page], [])
        else:
            daily_colors = self.daily_stats.get("rarest_colors_by_day", [])

        if self.range_mode in ("7", "14"):
            return daily_colors[: int(self.range_mode)]
        if not daily_colors:
            return []

        latest_date = date.fromisoformat(daily_colors[0]["date"])
        if self.range_mode == "month":
            return [
                day for day in daily_colors
                if date.fromisoformat(day["date"]).year == latest_date.year
                and date.fromisoformat(day["date"]).month == latest_date.month
            ]

        previous_month = (latest_date.replace(day=1) - timedelta(days=1))
        return [
            day for day in daily_colors
            if date.fromisoformat(day["date"]).year == previous_month.year
            and date.fromisoformat(day["date"]).month == previous_month.month
        ]

    @staticmethod
    def top_color_lines(daily_colors: list[dict]) -> list[str]:
        counts = defaultdict(int)
        total = 0
        for day in daily_colors:
            day_counts = day.get("color_counts")
            if day_counts is None:
                continue
            for color, count in day_counts.items():
                counts[color] += count
                total += count

        grouped = defaultdict(list)
        for color, count in counts.items():
            grouped[count].append(color.title())

        ranked_counts = sorted(grouped, reverse=True)[:8]
        if not ranked_counts:
            return ["No snapshots available for this period."]

        lines = []
        for rank, count in enumerate(ranked_counts, start=1):
            colors = ", ".join(sorted(grouped[count], key=str.casefold))
            percentage = count / total * 100 if total else 0
            lines.append(f"#{rank} {count}: {colors} · {percentage:.1f}%")
        return lines

    @staticmethod
    def current_rare_streak(daily_colors: list[dict]) -> list[str]:
        if not daily_colors or daily_colors[0].get("count") is None:
            return []

        current_rare_colors = daily_colors[0]["colors"]
        lines = []
        for color in current_rare_colors:
            streak = 0
            for day in daily_colors:
                if (
                    day.get("color_counts") is None
                    or color not in day.get("colors", [])
                ):
                    break
                streak += 1
            lines.append(
                f"How long has the **{color}** pearl been rare? "
                f"**{streak} day{'s' if streak != 1 else ''}**"
            )
        return lines

    def make_embed(self) -> discord.Embed:
        if self.mode == "village":
            village = self.villages[self.page]
            village_mappers = sorted(
                (
                    (mapper["user_id"], mapper["villages"][village])
                    for mapper in self.mappers
                    if mapper["villages"].get(village, 0)
                ),
                key=lambda item: (-item[1], str(item[0])),
            )
            lines = [
                f"#{rank} **{count}** · <@{user_id}>"
                f"{' 🎉' if rank <= 3 else ''}"
                for rank, (user_id, count) in enumerate(village_mappers[:20], start=1)
            ]
            if len(village_mappers) > 20:
                lines.append(
                    f"...and {len(village_mappers) - 20} more mappers (see the CSV)."
                )
            description = "\n".join(lines) or "No mapped pearls with recorded mappers."
            title = f"Pearls by mapper · {village[:220]}"
            village_total = next(
                (
                    entry["total"]
                    for entry in self.village_totals
                    if entry["village"] == village
                ),
                sum(count for _, count in village_mappers),
            )
        else:
            start = self.page * 20
            page_mappers = self.mappers[start : start + 20]
            lines = [
                f"#{start + rank} **{mapper['total']}** · <@{mapper['user_id']}>"
                f"{' 🏆 🎊' if start + rank == 1 else ''}"
                f"{' 🎉' if start + rank <= 3 else ''}"
                for rank, mapper in enumerate(page_mappers, start=1)
            ]
            description = "\n".join(lines) or "No mapper IDs were recorded."
            title = self.overall_title
            village = None
            village_total = self.daily_stats["total_points"]

        embed = discord.Embed(
            title=title,
            color=discord.Color.gold(),
        )
        if self.mode == "village":
            rarity_title = (
                f"Rarest colors in {village} · "
                f"{self.RANGE_LABELS[self.range_mode].lower()}"
            )
        else:
            rarity_title = (
                f"Rarest pearl color · "
                f"{self.RANGE_LABELS[self.range_mode].lower()}"
            )
        all_daily_colors = (
            self.daily_stats.get("rarest_colors_by_village", {}).get(village, [])
            if self.mode == "village"
            else self.daily_stats.get("rarest_colors_by_day", [])
        )
        daily_colors = self.selected_daily_colors()
        embed.add_field(
            name="Pearls mapped",
            value=f"**{village_total}**",
            inline=False,
        )
        if daily_colors:
            color_lines = [
                f"**{daily_color['label']}:** "
                f"{daily_color['count']}: {', '.join(daily_color['colors'])}"
                if daily_color["colors"]
                else f"**{daily_color['label']}:** No snapshot"
                for daily_color in daily_colors
            ]
            chunks = []
            chunk = []
            chunk_length = 0
            for line in color_lines:
                if chunk and chunk_length + len(line) + 1 > 950:
                    chunks.append(chunk)
                    chunk = []
                    chunk_length = 0
                chunk.append(line)
                chunk_length += len(line) + 1
            if chunk:
                chunks.append(chunk)
            embed.add_field(
                name=rarity_title,
                value="\n".join(chunks[0]),
                inline=True,
            )
            embed.add_field(
                name=f"Top colors · {self.RANGE_LABELS[self.range_mode]}",
                value="\n".join(self.top_color_lines(daily_colors)),
                inline=True,
            )
            for lines in chunks[1:]:
                embed.add_field(
                    name=f"{rarity_title} · continued",
                    value="\n".join(lines),
                    inline=False,
                )
            rare_streak = self.current_rare_streak(all_daily_colors)
            if rare_streak:
                embed.add_field(
                    name="Current rare-color duration",
                    value="\n".join(rare_streak),
                    inline=False,
                )
        if self.mode == "overall" and len(self.villages) <= 1:
            embed.add_field(
                name="By village",
                value="No other villages listed.",
                inline=False,
            )
        embed.add_field(
            name="Leaderboard" if self.mode == "overall" else f"Leaderboard · {village}",
            value=description,
            inline=False,
        )
        unattributed = self.daily_stats.get("unattributed_points", 0)
        if unattributed:
            embed.add_field(
                name="Unattributed",
                value=f"{unattributed} pearls have no recorded mapper.",
                inline=False,
            )
        embed.set_footer(
            text=(
                f"{self.note} • {self.RANGE_LABELS[self.range_mode]} • "
                f"Page {self.page + 1}/{self.total_pages()}"
            )
        )
        return embed

    def update_buttons(self) -> None:
        self.overall_button.disabled = self.mode == "overall"
        self.village_button.disabled = self.mode == "village"
        self.previous_button.disabled = self.page == 0
        self.next_button.disabled = (
            not self.villages
            if self.mode == "overall"
            else self.page >= len(self.villages) - 1
        )
        self.previous_button.label = (
            f"Previous: {self.villages[self.page - 1][:60]}"
            if self.mode == "village" and self.page > 0
            else "Previous"
        )
        self.next_button.label = (
            f"Next: {self.villages[self.page + 1][:60]}"
            if self.mode == "village" and self.page < len(self.villages) - 1
            else f"Next: {self.villages[0][:60]}"
            if self.mode == "overall" and self.villages
            else "Next"
        )
        self.seven_days_button.disabled = self.range_mode == "7"
        self.fourteen_days_button.disabled = self.range_mode == "14"
        self.this_month_button.disabled = self.range_mode == "month"
        self.previous_month_button.disabled = self.range_mode == "previous_month"

    async def show_private_page(
        self,
        interaction: discord.Interaction,
        mode: str,
        page: int,
        range_mode: str | None = None,
    ) -> None:
        message = interaction.message
        is_ephemeral_message = bool(
            message and getattr(message.flags, "ephemeral", False)
        )
        if is_ephemeral_message:
            target_view = self
        else:
            target_view = DailyStatsView(
                self.daily_stats,
                title=self.overall_title,
                note=self.note,
            )

        target_view.mode = mode
        target_view.page = page
        target_view.range_mode = range_mode or self.range_mode
        target_view.update_buttons()
        if is_ephemeral_message:
            await interaction.response.edit_message(
                embed=target_view.make_embed(),
                view=target_view,
            )
        else:
            await interaction.response.send_message(
                embed=target_view.make_embed(),
                view=target_view,
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )

    @ui.button(label="Pearl totals", style=discord.ButtonStyle.primary)
    async def overall_button(self, interaction: discord.Interaction, button: ui.Button):
        await self.show_private_page(interaction, "overall", 0)

    @ui.button(label="By village", style=discord.ButtonStyle.secondary)
    async def village_button(self, interaction: discord.Interaction, button: ui.Button):
        await self.show_private_page(interaction, "village", 0)

    @ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous_button(self, interaction: discord.Interaction, button: ui.Button):
        await self.show_private_page(interaction, self.mode, max(0, self.page - 1))

    @ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next_button(self, interaction: discord.Interaction, button: ui.Button):
        if self.mode == "overall":
            mode, page = "village", 0
        else:
            mode, page = self.mode, min(self.page + 1, len(self.villages) - 1)
        await self.show_private_page(interaction, mode, page)

    @ui.button(label="Download CSV", style=discord.ButtonStyle.success)
    async def download_csv_button(self, interaction: discord.Interaction, button: ui.Button):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("Mapper ID", "Village", "Pearls"))
        for mapper in self.mappers:
            for village, count in sorted(mapper["villages"].items(), key=lambda item: item[0].casefold()):
                writer.writerow((mapper["user_id"], village, count))
        unattributed = self.daily_stats.get("unattributed_points", 0)
        if unattributed:
            writer.writerow(("Unknown / legacy data", "", unattributed))

        file = discord.File(
            io.BytesIO(output.getvalue().encode("utf-8")),
            filename="daily-pearl-mappers.csv",
        )
        await interaction.response.send_message(
            "Here is the complete mapper breakdown.",
            file=file,
            ephemeral=True,
        )

    @ui.button(label="7 days", style=discord.ButtonStyle.secondary, row=2)
    async def seven_days_button(self, interaction: discord.Interaction, button: ui.Button):
        await self.show_private_page(interaction, self.mode, self.page, "7")

    @ui.button(label="14 days", style=discord.ButtonStyle.secondary, row=2)
    async def fourteen_days_button(self, interaction: discord.Interaction, button: ui.Button):
        await self.show_private_page(interaction, self.mode, self.page, "14")

    @ui.button(label="This month", style=discord.ButtonStyle.secondary, row=2)
    async def this_month_button(self, interaction: discord.Interaction, button: ui.Button):
        await self.show_private_page(interaction, self.mode, self.page, "month")

    @ui.button(label="Last month", style=discord.ButtonStyle.secondary, row=2)
    async def previous_month_button(self, interaction: discord.Interaction, button: ui.Button):
        await self.show_private_page(interaction, self.mode, self.page, "previous_month")


def create_daily_stats_view(
    daily_stats: dict,
    *,
    title: str = "Yesterday's Mapper Leaderboard",
    note: str = "Pearls mapped",
) -> DailyStatsView:
    return DailyStatsView(daily_stats, title=title, note=note)
