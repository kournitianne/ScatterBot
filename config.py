import os
from typing import Optional
from dotenv import load_dotenv
# Load environment variables
load_dotenv()
ENV = os.getenv("ENV", "DEV")

def _require_str(name: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        raise ValueError(f"Missing required environment variable: {name}")
    return value.strip()


def _require_int(name: str) -> int:
    raw = _require_str(name)
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got: {raw!r}") from exc


def _optional_int(name: str) -> Optional[int]:
    value = os.getenv(name)
    if value is None or not value.strip():
        return None
    try:
        return int(value.strip())
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got: {value!r}") from exc


ADMIN_USER_IDS = [
    int(x)
    for x in os.getenv("ADMIN_USER_IDS", "").split(",")
    if x.strip()
]

TOKEN = _require_str("DISCORD_TOKEN")
LOG_CHANNEL_ID = _require_int("LOG_CHANNEL_ID")
POINT_CHANNEL_ID = _require_int("POINT_CHANNEL_ID")
PLOT_CHANNEL_ID = _require_int("PLOT_CHANNEL_ID")
PEARL_MAPS_CHANNEL_ID = 1490508199072366783
PEARL_HUNTER_CHANNEL_ID = 1490508198338363491
BOTPROFILE_CHANNEL_IDS = (
    PEARL_HUNTER_CHANNEL_ID,
    1490508198346756209,
)
COOK_CHANNEL_IDS = (
    POINT_CHANNEL_ID,
    PLOT_CHANNEL_ID,
    PEARL_MAPS_CHANNEL_ID,
    1490508199202394162,
)
PEARL_PING_ROLES = {
    f"dogville_{threshold}": {
        "label": f"Dogville Hunters · {threshold} pearls",
        "village": "Dogville",
        "threshold": threshold,
        "role_id": _optional_int(f"DOGVILLE_PING_{threshold}_ROLE_ID"),
    }
    for threshold in (10, 20, 33, 55)
}
PEARL_PING_ROLES.update({
    f"capital_{threshold}": {
        "label": f"Capital Hunters · {threshold} pearls",
        "village": "An Bread Capital",
        "threshold": threshold,
        "role_id": _optional_int(f"CAPITAL_PING_{threshold}_ROLE_ID"),
    }
    for threshold in (10, 20, 33, 55)
})
PEARL_PING_ROLES.update({
    f"all_{threshold}": {
        "label": f"All villages · {threshold} pearls",
        "village": None,
        "threshold": threshold,
        "role_id": _optional_int(f"ALL_PING_{threshold}_ROLE_ID"),
    }
    for threshold in (20, 33, 55, 70, 85, 100, 115, 130)
})
PEARL_REFILLER_ROLE_ID = _optional_int("PEARL_REFILLER_ROLE_ID")
GUILD_ID = _require_int("GUILD_ID")
RESIDENT_ROLE_ID = _require_int("RESIDENT_ROLE_ID")
PEARL_ROLE_ID = _require_int("PEARL_ROLE_ID")

DATA_FILE = "points.json"

# Village options - can be overridden via VILLAGES env var (comma-separated)
DEFAULT_VILLAGES = [
    "Dogville",
    "Wheat Street",
    "An Bread Capital",
    "Honey Wheat Hallow",
    "Yeastopia",
    "Harvesta",
    "Kitsune Ville",
    "Samurai Village",
    "Rosemary Road",
    "Little Lamb Loaves",
    "Croissant Creek"
]

# Load villages from environment or use defaults
villages_env = os.getenv("VILLAGES")
if villages_env:
    VILLAGE_OPTIONS = [v.strip() for v in villages_env.split(",") if v.strip()]
else:
    VILLAGE_OPTIONS = DEFAULT_VILLAGES

COLOR_OPTIONS = ["Black", "Blue", "Cyan", "Green", "Magenta", "Red", "White", "Yellow"]
PLOT_COLORS = {
    "green": "#26fa74"}