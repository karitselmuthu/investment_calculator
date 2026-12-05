"""Persistent, on-disk store for the user's own LIC policies.

The portfolio needs the same set of LIC policies every session, so rather than
re-typing them each time they are saved to a small local JSON file and loaded
automatically on startup. This is the user's *own* holdings (plan name, sum
assured, maturity year, income) — no policy numbers or other identifiers are
required, and the file lives under a git-ignored ``user_data/`` directory so it
is never committed or sent anywhere.

Rows use the shared ``PORTFOLIO_COLUMNS`` schema from ``lic_engine.holdings``, so
what is saved here drops straight into the Portfolio data-editor and the
``policy_from_row`` parser. The path can be overridden with ``LIC_STORE_PATH``.
"""

import json
import os
import shutil

from .holdings import PORTFOLIO_COLUMNS, is_blank_row

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_STORE = os.path.join(_PROJECT_ROOT, "user_data", "lic_policies.json")
STORE_PATH = os.environ.get("LIC_STORE_PATH", DEFAULT_STORE)


def _clean(v):
    """Turn NaN (which pandas' data-editor produces for empty cells) into None,
    so the JSON stays valid (`null`, not the non-standard `NaN`) and downstream
    truthiness checks behave (NaN is otherwise truthy)."""
    if isinstance(v, float) and v != v:  # NaN
        return None
    return v


def _normalise(row: dict) -> dict:
    """Keep only the known columns, in canonical order, filling any missing."""
    return {col: _clean(row.get(col)) for col in PORTFOLIO_COLUMNS}


def load_policies(path: str | None = None) -> list[dict]:
    """Return the saved policy rows, or ``[]`` if none/unreadable."""
    path = path or STORE_PATH
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    return [_normalise(r) for r in data if isinstance(r, dict) and not is_blank_row(r)]


LOCAL_DETAILS_PATH = os.environ.get(
    "LIC_DETAILS_PATH", os.path.join(_PROJECT_ROOT, "policy_details.local.json"))


def load_local_details(path: str | None = None) -> list[dict]:
    """Rows typed in from the user's own policy statements (git-ignored
    ``policy_details.local.json``), keyed like ``PORTFOLIO_COLUMNS``. ``[]`` if the
    file is missing or unreadable; keys that aren't table columns (e.g. ``_source``)
    are dropped."""
    path = path or LOCAL_DETAILS_PATH
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    return [{c: r[c] for c in PORTFOLIO_COLUMNS if c in r} for r in data if isinstance(r, dict)]


def _mtime(path: str | None = None) -> float:
    path = path or STORE_PATH
    return os.path.getmtime(path) if os.path.exists(path) else 0.0


def session_rows(ss, key: str = "lic_policies", reset_keys: tuple = ()) -> list[dict]:
    """This session's copy of the saved rows, shared by every page under ``key``.

    The copy is re-read from disk whenever the file changed since this session
    last read or wrote it (another page, another tab, a clean-up), so a stale
    in-memory copy can never be written back over a newer file. ``reset_keys``
    are widget keys (e.g. a data editor's) whose edit state belongs to the old copy.
    """
    if key not in ss or ss.get(key + "_mtime") != _mtime():
        ss[key] = load_policies()
        ss[key + "_mtime"] = _mtime()
        for k in reset_keys:
            ss.pop(k, None)
    return ss[key]


def save_session(ss, rows: list[dict], key: str = "lic_policies") -> None:
    """Save ``rows`` to disk and record it as this session's copy."""
    save_policies(rows)
    ss[key] = rows
    ss[key + "_mtime"] = _mtime()


def backup_policies(path: str | None = None) -> str | None:
    """Copy the saved file to ``<path>.bak`` (replacing an older backup). Returns
    the backup path, or ``None`` if there was nothing to back up."""
    path = path or STORE_PATH
    if not os.path.exists(path):
        return None
    shutil.copy2(path, path + ".bak")
    return path + ".bak"


def save_policies(rows: list[dict], path: str | None = None) -> None:
    """Persist ``rows`` (a list of PORTFOLIO_COLUMNS dicts) to disk."""
    path = path or STORE_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([_normalise(r) for r in rows if not is_blank_row(r)], f, indent=2, ensure_ascii=False)
