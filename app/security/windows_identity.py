from __future__ import annotations

import getpass
import os
import socket
import subprocess

from app.security.config import PolicyTarget, WOLF_ADMIN_WINDOWS_USER, WOLF_CLIENT_WINDOWS_USER


def get_computer_name() -> str:
    return (os.getenv("CLIENT_STATION_NAME") or socket.gethostname()).strip()


def get_active_username() -> str:
    env_user = (os.getenv("WOLF_LOCK_ACTIVE_USER") or "").strip()
    if env_user:
        return env_user

    try:
        output = subprocess.check_output(
            ["query", "user"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        for line in output.splitlines()[1:]:
            normalized = " ".join(line.replace(">", " ").split())
            if " active " in f" {normalized.lower()} ":
                return normalized.split()[0]
    except Exception:
        pass

    return getpass.getuser()


def get_user_sid(username: str) -> str | None:
    if os.name != "nt" or not username:
        return None

    try:
        output = subprocess.check_output(
            ["wmic", "useraccount", "where", f"name='{username}'", "get", "sid", "/value"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except Exception:
        return None

    for line in output.splitlines():
        line = line.strip()
        if line.lower().startswith("sid="):
            sid = line.split("=", 1)[1].strip()
            return sid or None
    return None


def get_policy_target() -> PolicyTarget:
    active_user = get_active_username()
    return PolicyTarget(
        computer_name=get_computer_name(),
        active_user=active_user,
        active_user_sid=get_user_sid(active_user),
        client_user=WOLF_CLIENT_WINDOWS_USER,
        admin_user=WOLF_ADMIN_WINDOWS_USER,
    )

