# SPDX-License-Identifier: MIT
"""The data rooms this Bridge knows (infra/data-rooms/, docs/data-rooms.md), read for the cockpit and for
scripts/data-rooms.py.

Reading opens files of this Bridge and nothing else: no room is contacted. An entry that would lead somewhere
its schema forbids (no https, a user name or a query in the address) is left out and named in the warnings,
so a click never opens it.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

FOLDER = Path("infra") / "data-rooms"
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
URL_RE = re.compile(r"https://[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?")
AUDIENCES = ("team", "customer", "project", "partner", "household", "owner")
SIGN_IN = ("sso", "mail-code", "password", "passkey")
STATUSES = ("active", "planned", "retired")
SCOPES = ("org", "user", "private")


def _entry(stem: str, data: object) -> tuple[dict | None, str | None]:
    """One entry as the readers get it, or why it is left out."""
    if not isinstance(data, dict):
        return None, "not a mapping"
    text = {k: data[k].strip() if isinstance(data.get(k), str) else "" for k in ("name", "title", "summary", "url", "skill")}
    if text["name"] != stem or not NAME_RE.fullmatch(stem):
        return None, "name must be a slug and equal the filename"
    if not text["title"] or len(text["title"]) > 60:
        return None, "title is missing or longer than 60 characters"
    if len(text["url"]) > 300 or not URL_RE.fullmatch(text["url"]):
        return None, "url must be https without a user name, query or fragment"
    status = data.get("status", "active")
    for key, value, known in (("scope", data.get("scope"), SCOPES), ("audience", data.get("audience"), AUDIENCES), ("status", status, STATUSES)):
        if value not in known:
            return None, f"{key} must be one of {', '.join(known)}"
    sign_in = data.get("sign_in") or []
    if not isinstance(sign_in, list) or any(x not in SIGN_IN for x in sign_in):
        return None, f"sign_in must list only {', '.join(SIGN_IN)}"
    return {"id": stem, "title": text["title"], "summary": text["summary"][:200] or None, "url": text["url"],
            "host": urlsplit(text["url"]).netloc, "audience": data["audience"], "sign_in": sign_in,
            "status": status, "scope": data["scope"], "skill": text["skill"] or None}, None


def read(root: Path) -> dict:
    """{"rooms": [...], "warnings": [...]}: the rooms by title, retired ones left out."""
    import yaml
    rooms, warnings = [], []
    folder = Path(root) / FOLDER
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        if path.name.startswith("_"):
            continue
        try:
            entry, why = _entry(path.stem, yaml.safe_load(path.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            entry, why = None, "cannot be read as YAML"
        if entry is None:
            warnings.append(f"{path.name}: {why}")
        elif entry["status"] != "retired":
            rooms.append(entry)
    rooms.sort(key=lambda r: (r["title"].casefold(), r["id"]))
    return {"rooms": rooms, "warnings": warnings}
