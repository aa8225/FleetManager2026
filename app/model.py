# app/model.py
from __future__ import annotations
import json, os, shutil
from pathlib import Path
from datetime import date, datetime
from typing import Optional, List, Dict
import pandas as pd

# ============================================================
#  PERSISTENT, SAFE STORAGE LOCATION
# ============================================================

APP_NAME = "FleetManager"

def get_data_dir() -> Path:
    """
    Always store data in a safe writable directory.
    WINDOWS: %APPDATA%/FleetManager
    Can override via env var FLEET_DATA_DIR for OneDrive sync.
    """
    override = os.getenv("FLEET_DATA_DIR")
    if override:
        base = Path(override).expanduser()
    else:
        if os.name == "nt":
            base = Path(os.getenv("APPDATA", Path.home() / "AppData" / "Roaming"))
        else:
            base = Path.home() / ".local" / "share"
        base = base / APP_NAME

    base.mkdir(parents=True, exist_ok=True)
    return base

DATA_DIR = get_data_dir()

# File paths INSIDE the data directory
FLEET_DB_PATH   = DATA_DIR / "fleet_db.json"
ARCHIVE_DB_PATH = DATA_DIR / "archive_db.json"
VOR_DB_PATH     = DATA_DIR / "vor_db.json"
AUDITS_DB_PATH  = DATA_DIR / "audits_db.json"

# ============================================================
#  ONE-TIME MIGRATION OF LEGACY JSON FILES
# ============================================================

def _maybe_migrate_legacy_files():
    """
    If JSONs exist in the old project folder (next to main.py),
    migrate them to DATA_DIR only if the new ones do not exist yet.
    Prevents duplicate copies and avoids write permission issues.
    """
    legacy_names = [
        "fleet_db.json",
        "archive_db.json",
        "vor_db.json",
        "audits_db.json",
    ]
    for name in legacy_names:
        old = Path(name)         # old location (working directory)
        new = DATA_DIR / name    # new safe location
        if old.exists() and not new.exists():
            try:
                shutil.copy2(old, new)
            except Exception:
                pass  # Ignore migration failures — defaults are fine

_maybe_migrate_legacy_files()

# ============================================================
#  SAFE JSON READ/WRITE
# ============================================================

def atomic_write_text(path: Path, text: str):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)  # atomic replacement on NTFS

def load_json(path: Path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default

def save_json(path: Path, data):
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))

# ============================================================
#  DATE HELPERS
# ============================================================

def pad2(n: int) -> str:
    return str(n).zfill(2)

def to_iso(d: Optional[object]) -> str:
    if not d:
        return ""
    if isinstance(d, date):
        return f"{d.year}-{pad2(d.month)}-{pad2(d.day)}"
    try:
        dt = pd.to_datetime(d, dayfirst=True, errors='coerce')
        if pd.isna(dt): return ""
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return ""

def to_dmy_str(d: Optional[object]) -> str:
    if not d:
        return ""
    if isinstance(d, date):
        return f"{pad2(d.day)}/{pad2(d.month)}/{d.year}"
    try:
        dt = pd.to_datetime(d, dayfirst=True, errors='coerce')
        if pd.isna(dt): return ""
        return dt.strftime("%d/%m/%Y")
    except Exception:
        return ""

def parse_any_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        dt = pd.to_datetime(s, dayfirst=True, errors='coerce')
        if pd.isna(dt): return None
        return dt.date()
    except Exception:
        return None

def date_class(dt: Optional[date]) -> str:
    if not dt: return ""
    today = date.today()
    diff = (dt - today).days
    if diff <= 7:
        return "crit"
    if diff <= 14:
        return "warn"
    return ""

# ============================================================
#  APP STATE LOADING
# ============================================================

def load_all_state():
    fleet   = load_json(FLEET_DB_PATH,   [])
    archive = load_json(ARCHIVE_DB_PATH, [])
    vor     = load_json(VOR_DB_PATH,     [])
    audits  = load_json(AUDITS_DB_PATH,  [])
    return {
        "fleet": fleet,
        "archive": archive,
        "vor": vor,
        "audits": audits,
    }

def rebuild_index(fleet: List[Dict]) -> Dict[str, Dict]:
    return {
        (v.get("Vehicle Registration","") or "").upper(): v
        for v in fleet
    }

# ============================================================
#  ARCHIVING
# ============================================================

def archive_vehicle(state, reg: str) -> bool:
    reg = reg.upper()
    by_reg = rebuild_index(state["fleet"])
    v = by_reg.get(reg)
    if not v: return False

    snapshot = json.loads(json.dumps(v))
    snapshot["archivedAt"] = datetime.now().isoformat()

    state["archive"].append(snapshot)
    save_json(ARCHIVE_DB_PATH, state["archive"])

    # remove from fleet
    state["fleet"] = [
        x for x in state["fleet"]
        if (x.get("Vehicle Registration","").upper() != reg)
    ]
    save_json(FLEET_DB_PATH, state["fleet"])

    return True