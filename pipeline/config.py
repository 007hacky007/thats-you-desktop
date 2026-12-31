"""Local pipeline configuration (config/local.json, git-ignored)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = REPO_ROOT / "config" / "local.json"


class ConfigError(Exception):
    def __init__(self, key: str, message: str):
        super().__init__(f"config '{key}': {message}")
        self.key = key
        self.message = message


@dataclass(frozen=True)
class Config:
    base_dump: Path
    patch_dump: Path
    apk: Path | None  # None: built without the app (opt-in fallback, neutral phone page)
    work_dir: Path
    unity_editor: Path | None
    phone_page_url: str | None
    page_host: str = "url"  # "public": the ready-made page (default without phone_page_url); "tunnel": the game hosts it


def _required_dir(data: dict, key: str) -> Path:
    if not data.get(key):
        raise ConfigError(key, "missing")
    p = Path(data[key]).expanduser()
    if not p.is_dir():
        raise ConfigError(key, f"not a directory: {p}")
    return p


def config_path() -> Path:
    """config/local.json, or the file named by IWYK_CONFIG (the builder app writes its own)."""
    import os
    env = os.environ.get("IWYK_CONFIG")
    return Path(env) if env else DEFAULT_PATH


def load(path: Path | None = None) -> Config:
    path = Path(path) if path else config_path()
    if not path.is_file():
        raise ConfigError("config", f"file not found: {path} (copy config/local.example.json)")
    data = json.loads(path.read_text(encoding="utf-8"))

    base = _required_dir(data, "base_dump")
    if not (base / "eboot.bin").is_file():
        raise ConfigError("base_dump", f"no eboot.bin in {base}, not a base game dump")
    patch = _required_dir(data, "patch_dump")
    if patch.resolve() == base.resolve() or not (patch / "sce_sys" / "changeinfo").is_dir():
        raise ConfigError("patch_dump", f"{patch} is not a patch dump (no sce_sys/changeinfo)")
    apk = None
    if data.get("apk"):
        apk = Path(data["apk"]).expanduser()
        if not apk.is_file():
            raise ConfigError("apk", f"file not found: {apk}")

    work = Path(data["work_dir"]).expanduser() if data.get("work_dir") else REPO_ROOT / "work"
    unity = Path(data["unity_editor"]).expanduser() if data.get("unity_editor") else None
    url = data.get("phone_page_url") or None
    host = data.get("page_host") or ("url" if url else "public")
    if host not in ("public", "url", "tunnel"):
        raise ConfigError("page_host", f"must be \"public\", \"url\" or \"tunnel\", got {host!r}")
    return Config(base, patch, apk, work, unity, url, host)


def editor(c: Config) -> Path | None:
    """The Unity editor: the configured one, else the pinned version found in Unity Hub's folders."""
    if c.unity_editor:
        return c.unity_editor
    from pipeline import unity
    return unity.find_editor()
