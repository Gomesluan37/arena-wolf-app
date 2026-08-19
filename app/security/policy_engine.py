from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Any

from app.security.config import PolicyTarget, WOLF_SECURITY_POLICY_VERSION
from app.security.registry_policy import RegistryValue, read_value, restore_value, set_value
from app.security.windows_identity import get_policy_target, get_user_sid


class PolicyError(RuntimeError):
    pass


@dataclass(frozen=True)
class PolicyResult:
    name: str
    applied: bool
    detail: str


class BasePolicy:
    name = "base"

    def apply(self, target: PolicyTarget) -> PolicyResult:
        raise NotImplementedError

    def rollback(self, target: PolicyTarget) -> PolicyResult:
        raise NotImplementedError

    def check(self, target: PolicyTarget) -> PolicyResult:
        raise NotImplementedError


class RegistryPolicy(BasePolicy):
    def __init__(self, name: str, values: list[RegistryValue]):
        self.name = name
        self.values = values

    def apply(self, target: PolicyTarget) -> PolicyResult:
        for value in self.values:
            set_value(value)
        return PolicyResult(self.name, True, "applied")

    def rollback(self, target: PolicyTarget) -> PolicyResult:
        for value in self.values:
            restore_value(value)
        return PolicyResult(self.name, True, "rolled_back")

    def check(self, target: PolicyTarget) -> PolicyResult:
        for value in self.values:
            current = read_value(value)
            if current != value.value:
                return PolicyResult(self.name, False, f"{value.name}={current!r}")
        return PolicyResult(self.name, True, "active")


def _user_path(target: PolicyTarget, suffix: str) -> str:
    if not target.active_user_sid:
        raise PolicyError(f"SID nao encontrado para usuario {target.active_user}.")
    return f"{target.active_user_sid}\\{suffix}"


def _client_user_policies(target: PolicyTarget) -> list[BasePolicy]:
    explorer = _user_path(target, r"Software\Microsoft\Windows\CurrentVersion\Policies\Explorer")
    system = _user_path(target, r"Software\Microsoft\Windows\CurrentVersion\Policies\System")
    win_system = _user_path(target, r"Software\Policies\Microsoft\Windows\System")
    network = _user_path(target, r"Software\Microsoft\Windows\CurrentVersion\Policies\Network")
    disallow = explorer + r"\DisallowRun"

    blocked_apps = [
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "powershell_ise.exe",
        "wt.exe",
        "regedit.exe",
        "mmc.exe",
    ]
    disallow_values = [
        RegistryValue("HKU", disallow, str(index), exe, "REG_SZ")
        for index, exe in enumerate(blocked_apps, start=1)
    ]

    return [
        RegistryPolicy("task_manager", [RegistryValue("HKU", system, "DisableTaskMgr", 1)]),
        RegistryPolicy("cmd", [RegistryValue("HKU", win_system, "DisableCMD", 2)]),
        RegistryPolicy(
            "admin_tools",
            [RegistryValue("HKU", explorer, "DisallowRun", 1)] + disallow_values,
        ),
        RegistryPolicy(
            "settings_control_panel",
            [RegistryValue("HKU", explorer, "NoControlPanel", 1)],
        ),
        RegistryPolicy("run_dialog", [RegistryValue("HKU", explorer, "NoRun", 1)]),
        RegistryPolicy(
            "network_settings",
            [
                RegistryValue("HKU", network, "NC_LanProperties", 1),
                RegistryValue("HKU", network, "NC_EnableAdminProhibits", 1),
            ],
        ),
    ]


def _machine_policies() -> list[BasePolicy]:
    return [
        RegistryPolicy(
            "usb_mass_storage",
            [RegistryValue("HKLM", r"SYSTEM\CurrentControlSet\Services\USBSTOR", "Start", 4)],
        )
    ]


def _policies_for_target(target: PolicyTarget, *, include_usb: bool = True) -> list[BasePolicy]:
    policies = _client_user_policies(target) if target.active_user_sid else []
    if include_usb:
        policies.extend(_machine_policies())
    return policies


def _restart_explorer() -> dict[str, Any]:
    if os.name != "nt":
        raise PolicyError("restart_explorer disponivel apenas no Windows.")
    subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], check=False, capture_output=True, text=True)
    subprocess.Popen(["explorer.exe"])
    return {"restarted": True}


def _restart_pc() -> dict[str, Any]:
    if os.name != "nt":
        raise PolicyError("restart_pc disponivel apenas no Windows.")
    subprocess.Popen(["shutdown", "/r", "/t", "10", "/c", "Arena Wolf maintenance restart"])
    return {"restart_scheduled": True}


def enable_client_mode() -> dict[str, Any]:
    target = get_policy_target()
    if target.is_admin_user:
        raise PolicyError("Fail-safe: nao aplicar Modo Cliente na conta WOLF-ADMIN.")
    if not target.is_client_user:
        raise PolicyError(
            f"Usuario ativo '{target.active_user}' nao e {target.client_user}; policy nao aplicada."
        )
    if not target.active_user_sid:
        raise PolicyError(f"SID nao encontrado para usuario {target.active_user}.")

    results = [policy.apply(target).__dict__ for policy in _policies_for_target(target)]
    return {
        "mode": "client",
        "computer_name": target.computer_name,
        "current_user": target.active_user,
        "policy_version": WOLF_SECURITY_POLICY_VERSION,
        "results": results,
    }


def enable_maintenance_mode() -> dict[str, Any]:
    target = get_policy_target()
    if not target.is_client_user:
        target = PolicyTarget(
            computer_name=target.computer_name,
            active_user=target.client_user,
            active_user_sid=get_user_sid(target.client_user),
            client_user=target.client_user,
            admin_user=target.admin_user,
        )
    results = [policy.rollback(target).__dict__ for policy in _policies_for_target(target)]
    return {
        "mode": "maintenance",
        "computer_name": target.computer_name,
        "current_user": target.active_user,
        "policy_version": WOLF_SECURITY_POLICY_VERSION,
        "results": results,
    }


def enable_usb_storage() -> dict[str, Any]:
    target = get_policy_target()
    results = [policy.rollback(target).__dict__ for policy in _machine_policies()]
    return {"usb_storage_enabled": True, "results": results}


def disable_usb_storage() -> dict[str, Any]:
    target = get_policy_target()
    results = [policy.apply(target).__dict__ for policy in _machine_policies()]
    return {"usb_storage_enabled": False, "results": results}


def diagnose_security() -> dict[str, Any]:
    target = get_policy_target()
    if target.is_admin_user:
        return {
            "computer_name": target.computer_name,
            "current_user": target.active_user,
            "policy_version": WOLF_SECURITY_POLICY_VERSION,
            "status": "admin_user_unrestricted",
            "protections_total": 0,
            "protections_active": 0,
            "checks": [],
        }
    if not target.is_client_user:
        return {
            "computer_name": target.computer_name,
            "current_user": target.active_user,
            "policy_version": WOLF_SECURITY_POLICY_VERSION,
            "status": "wrong_user",
            "protections_total": 0,
            "protections_active": 0,
            "checks": [],
        }
    if not target.active_user_sid:
        return {
            "computer_name": target.computer_name,
            "current_user": target.active_user,
            "policy_version": WOLF_SECURITY_POLICY_VERSION,
            "status": "missing_sid",
            "protections_total": 0,
            "protections_active": 0,
            "checks": [],
        }

    checks = [policy.check(target).__dict__ for policy in _policies_for_target(target)]
    active = sum(1 for item in checks if item.get("applied"))
    total = len(checks)
    return {
        "computer_name": target.computer_name,
        "current_user": target.active_user,
        "policy_version": WOLF_SECURITY_POLICY_VERSION,
        "status": "complete" if total and active == total else "incomplete",
        "protections_total": total,
        "protections_active": active,
        "checks": checks,
    }


def execute_wolf_lock_command(command: str) -> dict[str, Any]:
    normalized = command.strip().upper()
    if normalized in {"CLIENT_MODE", "LOCK_CLIENT", "APPLY_POLICIES"}:
        return enable_client_mode()
    if normalized in {"MAINTENANCE_MODE", "UNLOCK_CLIENT"}:
        return enable_maintenance_mode()
    if normalized == "ENABLE_USB_STORAGE":
        return enable_usb_storage()
    if normalized == "DISABLE_USB_STORAGE":
        return disable_usb_storage()
    if normalized == "GET_SECURITY_STATUS":
        return diagnose_security()
    if normalized == "RESTART_EXPLORER":
        return _restart_explorer()
    if normalized == "RESTART_PC":
        return _restart_pc()
    if normalized == "LOGOFF":
        if os.name != "nt":
            raise PolicyError("logoff disponivel apenas no Windows.")
        subprocess.Popen(["shutdown", "/l"])
        return {"logoff_started": True}
    raise PolicyError(f"Comando Wolf Lock desconhecido: {command}")
