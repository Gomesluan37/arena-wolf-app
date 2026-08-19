from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from app.database import supabase
from app.security.config import TEST_MACHINE, WOLF_SECURITY_POLICY_VERSION
from app.services.schema_compat import utc_now_iso


VALID_COMMANDS = {
    "LOCK_CLIENT",
    "UNLOCK_CLIENT",
    "MAINTENANCE_MODE",
    "CLIENT_MODE",
    "ENABLE_USB_STORAGE",
    "DISABLE_USB_STORAGE",
    "APPLY_POLICIES",
    "GET_SECURITY_STATUS",
    "RESTART_EXPLORER",
    "RESTART_PC",
    "LOGOFF",
}


def _db_json(value: Any) -> Any:
    return value or {}


def _parse_json(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if not value:
        return {}
    try:
        return json.loads(value)
    except Exception:
        return {}


def _normalize_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value or "").strip().lower() in {"1", "true", "sim", "yes", "on"}


def _is_online(last_heartbeat: str | None) -> bool:
    if not last_heartbeat:
        return False
    normalized = last_heartbeat.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - parsed.astimezone(timezone.utc) <= timedelta(minutes=2)


def _find_security_row(computer_name: str) -> dict[str, Any] | None:
    result = (
        supabase.table("wolf_pc_security")
        .select("*")
        .eq("computer_name", computer_name)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
    )
    return (result.data or [None])[0]


def ensure_security_row(computer_name: str, machine_id: str | None = None) -> dict[str, Any]:
    current = _find_security_row(computer_name)
    if current:
        return current

    now = utc_now_iso()
    payload = {
        "computer_name": computer_name,
        "machine_id": machine_id,
        "mode": "unknown",
        "client_mode": False,
        "maintenance_mode": False,
        "usb_storage_enabled": False,
        "policy_version": WOLF_SECURITY_POLICY_VERSION,
        "installed_policy_version": None,
        "policy_status": "unknown",
        "protections_total": 0,
        "protections_active": 0,
        "status": "offline",
        "criado_em": now,
        "atualizado_em": now,
    }
    result = supabase.table("wolf_pc_security").insert(payload).execute()
    return (result.data or [payload])[0]


def listar_status_seguranca() -> list[dict[str, Any]]:
    rows = (
        supabase.table("wolf_pc_security")
        .select("*")
        .is_("deleted_at", "null")
        .order("computer_name")
        .execute()
    ).data or []
    normalized = []
    for row in rows:
        item = dict(row)
        online = _is_online(item.get("last_heartbeat"))
        item["status"] = "online" if online else "offline"
        item["client_mode"] = _normalize_bool(item.get("client_mode"))
        item["maintenance_mode"] = _normalize_bool(item.get("maintenance_mode"))
        item["usb_storage_enabled"] = _normalize_bool(item.get("usb_storage_enabled"))
        normalized.append(item)
    return normalized


def registrar_log_seguranca(
    *,
    computer_name: str,
    action: str,
    success: bool,
    current_user: str | None = None,
    origin: str | None = None,
    details: Any = None,
    error: str | None = None,
) -> None:
    now = utc_now_iso()
    supabase.table("wolf_pc_security_logs").insert(
        {
            "computer_name": computer_name,
            "current_user": current_user,
            "action": action,
            "origin": origin,
            "policy_version": WOLF_SECURITY_POLICY_VERSION,
            "success": success,
            "details": _db_json(details),
            "error": error,
            "criado_em": now,
            "atualizado_em": now,
        }
    ).execute()


def enfileirar_comando_seguranca(
    computer_name: str,
    command: str,
    *,
    requested_by: str = "Sistema",
    payload: dict[str, Any] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    normalized_command = command.strip().upper()
    if normalized_command not in VALID_COMMANDS:
        raise ValueError(f"Comando Wolf Lock invalido: {command}")

    target = computer_name.strip()
    if not target:
        raise ValueError("Informe o nome do PC.")

    if not force and TEST_MACHINE and target.lower() != TEST_MACHINE.lower():
        raise ValueError(f"Rollout bloqueado: Fase 1 permite comandos somente para {TEST_MACHINE}.")

    ensure_security_row(target)
    now = utc_now_iso()
    result = supabase.table("wolf_pc_security_commands").insert(
        {
            "computer_name": target,
            "command": normalized_command,
            "status": "pending",
            "requested_by": requested_by,
            "requested_at": now,
            "payload": _db_json(payload or {}),
            "criado_em": now,
            "atualizado_em": now,
        }
    ).execute()
    command_row = (result.data or [{}])[0]
    registrar_log_seguranca(
        computer_name=target,
        action=normalized_command,
        success=True,
        origin=f"admin:{requested_by}",
        details={"queued": True, "command_id": command_row.get("id")},
    )
    return command_row


def registrar_heartbeat_agente(status_payload: dict[str, Any]) -> dict[str, Any]:
    computer_name = (status_payload.get("computer_name") or "").strip()
    if not computer_name:
        raise ValueError("Heartbeat sem computer_name.")

    ensure_security_row(computer_name)
    mode = "client" if status_payload.get("status") == "complete" else "incomplete"
    if status_payload.get("status") == "admin_user_unrestricted":
        mode = "maintenance"

    now = utc_now_iso()
    payload = {
        "current_user": status_payload.get("current_user"),
        "mode": mode,
        "client_mode": mode == "client",
        "maintenance_mode": mode == "maintenance",
        "policy_version": WOLF_SECURITY_POLICY_VERSION,
        "installed_policy_version": status_payload.get("policy_version"),
        "policy_status": status_payload.get("status") or "unknown",
        "protections_total": int(status_payload.get("protections_total") or 0),
        "protections_active": int(status_payload.get("protections_active") or 0),
        "last_security_check": now,
        "last_heartbeat": now,
        "status": "online",
        "last_error": None,
    }
    result = (
        supabase.table("wolf_pc_security")
        .update(payload)
        .eq("computer_name", computer_name)
        .is_("deleted_at", "null")
        .execute()
    )
    return (result.data or [payload])[0]


def obter_proximo_comando_agente(computer_name: str) -> dict[str, Any] | None:
    rows = (
        supabase.table("wolf_pc_security_commands")
        .select("*")
        .eq("computer_name", computer_name)
        .eq("status", "pending")
        .is_("deleted_at", "null")
        .order("requested_at")
        .limit(1)
        .execute()
    ).data or []
    if not rows:
        return None

    command = rows[0]
    now = utc_now_iso()
    (
        supabase.table("wolf_pc_security_commands")
        .update({"status": "running", "started_at": now})
        .eq("id", command["id"])
        .execute()
    )
    command["status"] = "running"
    command["started_at"] = now
    command["payload"] = _parse_json(command.get("payload"))
    return command


def registrar_resultado_comando_agente(
    *,
    computer_name: str,
    command_id: str,
    status: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    if status not in {"success", "error"}:
        raise ValueError("Status de comando invalido.")

    now = utc_now_iso()
    payload = {
        "status": status,
        "finished_at": now,
        "result": _db_json(result or {}),
        "error": error,
    }
    updated = (
        supabase.table("wolf_pc_security_commands")
        .update(payload)
        .eq("id", command_id)
        .execute()
    ).data or []

    command = updated[0] if updated else {"command": "UNKNOWN"}
    command_name = command.get("command") or "UNKNOWN"
    mode_update: dict[str, Any] = {
        "last_policy_apply": now,
        "last_error": error,
    }

    if status == "success":
        if command_name in {"CLIENT_MODE", "LOCK_CLIENT", "APPLY_POLICIES"}:
            mode_update.update({"mode": "client", "client_mode": True, "maintenance_mode": False})
        elif command_name in {"MAINTENANCE_MODE", "UNLOCK_CLIENT"}:
            mode_update.update({"mode": "maintenance", "client_mode": False, "maintenance_mode": True})
        elif command_name == "ENABLE_USB_STORAGE":
            mode_update["usb_storage_enabled"] = True
        elif command_name == "DISABLE_USB_STORAGE":
            mode_update["usb_storage_enabled"] = False

    (
        supabase.table("wolf_pc_security")
        .update(mode_update)
        .eq("computer_name", computer_name)
        .is_("deleted_at", "null")
        .execute()
    )
    registrar_log_seguranca(
        computer_name=computer_name,
        action=command_name,
        success=status == "success",
        current_user=(result or {}).get("current_user"),
        origin="wolf_agent",
        details=result or {},
        error=error,
    )
    return command


def validar_agent_token(token: str | None) -> None:
    expected = (os.getenv("WOLF_AGENT_TOKEN") or "").strip()
    if not expected:
        raise PermissionError("WOLF_AGENT_TOKEN nao esta configurado no backend.")
    if not token or token.strip() != expected:
        raise PermissionError("Token do Wolf Agent invalido.")


def validar_admin_api_token(token: str | None) -> None:
    expected = (os.getenv("WOLF_ADMIN_API_TOKEN") or "").strip()
    if not expected:
        raise PermissionError("WOLF_ADMIN_API_TOKEN nao esta configurado no backend.")
    if not token or token.strip() != expected:
        raise PermissionError("Token administrativo Wolf Lock invalido.")
