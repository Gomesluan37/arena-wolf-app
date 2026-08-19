from __future__ import annotations

import os
from dataclasses import dataclass


WOLF_SECURITY_POLICY_VERSION = os.getenv("WOLF_SECURITY_POLICY_VERSION", "1.0.0")
TEST_MACHINE = os.getenv("WOLF_LOCK_TEST_MACHINE", "PC 01").strip()
WOLF_CLIENT_WINDOWS_USER = os.getenv("WOLF_CLIENT_WINDOWS_USER", "WOLF-CLIENTE").strip()
WOLF_ADMIN_WINDOWS_USER = os.getenv("WOLF_ADMIN_WINDOWS_USER", "WOLF-ADMIN").strip()
WOLF_AGENT_POLL_SECONDS = int(os.getenv("WOLF_AGENT_POLL_SECONDS", "10") or "10")

ALLOWED_APPS = [
    "Steam",
    "Riot Games",
    "Riot Vanguard",
    "VALORANT",
    "League of Legends",
    "Counter-Strike 2",
    "Epic Games Launcher",
    "EA App",
    "Battle.net",
    "Xbox",
    "Game Pass",
    "Discord",
    "Chrome",
    "Edge",
    "NVIDIA",
    "Arena Wolf",
]


@dataclass(frozen=True)
class PolicyTarget:
    computer_name: str
    active_user: str
    active_user_sid: str | None
    client_user: str = WOLF_CLIENT_WINDOWS_USER
    admin_user: str = WOLF_ADMIN_WINDOWS_USER

    @property
    def is_client_user(self) -> bool:
        return self.active_user.lower() == self.client_user.lower()

    @property
    def is_admin_user(self) -> bool:
        return self.active_user.lower() == self.admin_user.lower()

