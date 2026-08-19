from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if os.name == "nt":
    import winreg
else:  # pragma: no cover - non-Windows validation path
    winreg = None  # type: ignore[assignment]


BACKUP_PATH = Path(os.getenv("WOLF_LOCK_BACKUP_PATH") or r"C:\ProgramData\ArenaWolf\WolfLock\registry-backup.json")
MISSING = {"missing": True}


class RegistryPolicyError(RuntimeError):
    pass


@dataclass(frozen=True)
class RegistryValue:
    root: str
    path: str
    name: str
    value: Any
    value_type: str = "REG_DWORD"

    @property
    def key(self) -> str:
        return f"{self.root}\\{self.path}\\{self.name}"


def _require_windows() -> None:
    if os.name != "nt" or winreg is None:
        raise RegistryPolicyError("Wolf Lock so aplica policies Windows em Windows 10/11.")


def _root_handle(root: str):
    _require_windows()
    roots = {
        "HKLM": winreg.HKEY_LOCAL_MACHINE,
        "HKCU": winreg.HKEY_CURRENT_USER,
        "HKU": winreg.HKEY_USERS,
    }
    if root not in roots:
        raise RegistryPolicyError(f"Registry root nao suportado: {root}")
    return roots[root]


def _value_type(value_type: str):
    _require_windows()
    mapping = {
        "REG_DWORD": winreg.REG_DWORD,
        "REG_SZ": winreg.REG_SZ,
    }
    return mapping[value_type]


def _load_backup() -> dict[str, Any]:
    if not BACKUP_PATH.exists():
        return {}
    try:
        return json.loads(BACKUP_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_backup(data: dict[str, Any]) -> None:
    BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
    BACKUP_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def read_value(item: RegistryValue) -> Any:
    _require_windows()
    try:
        with winreg.OpenKey(_root_handle(item.root), item.path, 0, winreg.KEY_READ) as key:
            value, _type = winreg.QueryValueEx(key, item.name)
            return value
    except FileNotFoundError:
        return MISSING


def backup_value(item: RegistryValue) -> None:
    backup = _load_backup()
    if item.key in backup:
        return
    backup[item.key] = read_value(item)
    _save_backup(backup)


def set_value(item: RegistryValue) -> None:
    _require_windows()
    backup_value(item)
    with winreg.CreateKeyEx(_root_handle(item.root), item.path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, item.name, 0, _value_type(item.value_type), item.value)


def restore_value(item: RegistryValue) -> None:
    _require_windows()
    backup = _load_backup()
    if item.key not in backup:
        delete_value(item)
        return

    previous = backup[item.key]
    if isinstance(previous, dict) and previous.get("missing"):
        delete_value(item)
        return

    with winreg.CreateKeyEx(_root_handle(item.root), item.path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, item.name, 0, _value_type(item.value_type), previous)


def delete_value(item: RegistryValue) -> None:
    _require_windows()
    try:
        with winreg.OpenKey(_root_handle(item.root), item.path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, item.name)
    except FileNotFoundError:
        return

