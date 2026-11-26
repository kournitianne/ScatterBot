from __future__ import annotations

import discord


def check_milestone(old_value: int, new_value: int) -> int:
    milestones = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 1500, 2000, 2500, 3000, 4000, 5000]
    for milestone in milestones:
        if old_value < milestone <= new_value:
            return milestone
    return 0


async def send_milestone_message(client, user_id: int, milestone_type: str, value: int, point_channel_id: int, detail: str = ""):
    channel = client.get_channel(point_channel_id)
    if channel is None:
        try:
            channel = await client.fetch_channel(point_channel_id)
        except Exception as exc:
            print(f"⚠️ Failed to fetch milestone channel {point_channel_id}: {exc}")
            return

    embed = discord.Embed(
        title="🎉 Milestone Achieved!",
        description=f"<@{user_id}> has reached a new milestone!",
        color=discord.Color.gold()
    )

    if detail:
        embed.add_field(name=milestone_type, value=f"**{value}** {detail}", inline=False)
    else:
        embed.add_field(name=milestone_type, value=f"**{value}**", inline=False)

    await channel.send(embed=embed)


def summarize_daily_stats(
    current_data,
    recent_datasets,
    get_point_user_fn,
    get_point_data_fn,
    color_options,
):
    total_points = 0
    contributors = set()
    villages_mapped = 0
    mapper_totals = {}
    village_totals = {}
    rarest_colors_by_day = []
    rarest_colors_by_village = {}

    def rarest_color_result(day_label, color_counts, has_snapshot):
        lowest_count = min(color_counts.values(), default=None) if has_snapshot else None
        colors = (
            [
                color.title()
                for color, count in color_counts.items()
                if count == lowest_count
            ]
            if lowest_count is not None
            else []
        )
        return {
            "label": day_label,
            "date": dataset_date.isoformat(),
            "count": lowest_count,
            "colors": colors,
            "color_counts": dict(color_counts) if has_snapshot else None,
        }

    for index, dated_dataset in enumerate(recent_datasets):
        dataset_date = dated_dataset["date"]
        dataset = dated_dataset["data"]
        day_label = (
            "Today" if index == 0
            else "Yesterday" if index == 1
            else dataset_date.strftime("%b %d")
        )
        color_counts = {color.casefold(): 0 for color in color_options}
        village_color_counts = {}
        if dataset is not None:
            for village, points in dataset.items():
                village_counts = {color.casefold(): 0 for color in color_options}
                for point in points:
                    _, _, color = get_point_data_fn(point)
                    normalized_color = str(color).strip().lower()
                    if normalized_color:
                        color_counts[normalized_color] = color_counts.get(normalized_color, 0) + 1
                        village_counts[normalized_color] = village_counts.get(normalized_color, 0) + 1
                village_color_counts[village] = village_counts

        rarest_colors_by_day.append(
            rarest_color_result(day_label, color_counts, dataset is not None)
        )
        villages = set(current_data)
        for dated_data in recent_datasets:
            if dated_data["data"] is not None:
                villages.update(dated_data["data"])
        for village in villages:
            counts = village_color_counts.get(
                village,
                {color.casefold(): 0 for color in color_options},
            )
            rarest_colors_by_village.setdefault(village, []).append(
                rarest_color_result(day_label, counts, dataset is not None)
            )

    for village, points in current_data.items():
        if points:
            villages_mapped += 1
            total_points += len(points)
        village_totals[village] = len(points)

        for point in points:
            user_id = get_point_user_fn(point)
            if user_id:
                contributors.add(user_id)
                mapper_villages = mapper_totals.setdefault(user_id, {})
                mapper_villages[village] = mapper_villages.get(village, 0) + 1

    return {
        "total_points": total_points,
        "contributors": len(contributors),
        "villages": villages_mapped,
        "mapper_breakdown": [
            {
                "user_id": user_id,
                "total": sum(villages.values()),
                "villages": villages,
            }
            for user_id, villages in sorted(
                mapper_totals.items(),
                key=lambda item: (-sum(item[1].values()), str(item[0]))
            )
        ],
        "village_breakdown": [
            {"village": village, "total": count}
            for village, count in sorted(
                (
                    (village, count)
                    for village, count in village_totals.items()
                    if count > 0
                ),
                key=lambda item: (
                    item[0].casefold() != "dogville",
                    -item[1],
                    item[0].casefold(),
                ),
            )
        ],
        "rarest_colors_by_village": rarest_colors_by_village,
        "unattributed_points": total_points - sum(
            sum(villages.values()) for villages in mapper_totals.values()
        ),
        "rarest_colors_by_day": rarest_colors_by_day,
    }


def clear_all_points(
    load_data_fn,
    save_data_fn,
    backup_points_fn,
    get_point_user_fn,
    get_point_data_fn,
    load_recent_points_fn,
    color_options,
    xp_module,
):
    current_data = load_data_fn()
    backup_points_fn(current_data)
    recent_datasets = load_recent_points_fn(current_data)

    goats = []
    for village, points in current_data.items():
        user_counts = {}
        for point in points:
            user_id = get_point_user_fn(point)
            if user_id:
                user_counts[user_id] = user_counts.get(user_id, 0) + 1

        for user_id, count in user_counts.items():
            if count >= 45:
                xp_module.add_stat(user_id, "goat_points", 1)
                is_incognito = xp_module.get_user_stat(user_id, "incognito") == 1
                if not is_incognito:
                    goats.append((user_id, count, village))

    daily_stats = summarize_daily_stats(
        current_data,
        recent_datasets,
        get_point_user_fn,
        get_point_data_fn,
        color_options,
    )

    for village in list(current_data.keys()):
        current_data[village] = []

    save_data_fn(current_data)
    return current_data, goats, daily_stats
