from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path


def backup_points(data, backup_dir: str = "backups") -> None:
    os.makedirs(backup_dir, exist_ok=True)
    date_key = datetime.utcnow().strftime("%Y-%m-%d")
    path = os.path.join(backup_dir, f"{date_key}.json")
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def load_yesterdays_points(backup_dir: str = "backups") -> dict:
    yesterday = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")
    path = os.path.join(backup_dir, f"{yesterday}.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    return {}


def load_recent_points(current_data: dict, backup_dir: str = "backups", days: int = 7) -> list[dict]:
    today = datetime.utcnow().date()
    datasets = [{"date": today, "data": current_data}]
    for offset in range(1, days):
        date = today - timedelta(days=offset)
        date_key = date.strftime("%Y-%m-%d")
        path = os.path.join(backup_dir, f"{date_key}.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as file:
                datasets.append({"date": date, "data": json.load(file)})
        else:
            datasets.append({"date": date, "data": None})
    return datasets


def load_test_daily_stats_fixtures(
    fixture_dir: str = "test_fixtures/daily_stats",
    days: int = 7,
) -> tuple[dict, list[dict]]:
    fixture_paths = sorted(Path(fixture_dir).glob("????-??-??.json"))
    if len(fixture_paths) < min(days, 7):
        raise FileNotFoundError(
            f"Expected at least {min(days, 7)} dated test JSON files in {fixture_dir}, "
            f"found {len(fixture_paths)}."
        )

    fixture_data = {}
    for path in fixture_paths:
        with path.open("r", encoding="utf-8") as file:
            fixture_data[datetime.strptime(path.stem, "%Y-%m-%d").date()] = json.load(file)

    latest_date = max(fixture_data)
    datasets = [
        {
            "date": latest_date - timedelta(days=offset),
            "data": fixture_data.get(latest_date - timedelta(days=offset)),
        }
        for offset in range(days)
    ]
    return datasets[0]["data"], datasets
