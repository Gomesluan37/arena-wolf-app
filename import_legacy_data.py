from __future__ import annotations

import argparse
import json
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.database import supabase
from app.services.cliente_service import normalizar_nome_cliente, normalizar_telefone
from app.services.schema_compat import resolve_funcionario_id


LEGACY_TIMEZONE = ZoneInfo("America/Sao_Paulo")


@dataclass
class ImportStats:
    clients_created: int = 0
    clients_skipped: int = 0
    rentals_created: int = 0
    rentals_skipped: int = 0
    financial_entries_created: int = 0
    machine_unmapped: int = 0
    parse_errors: int = 0


@dataclass
class RuntimeContext:
    clients_index: dict[str, dict[str, Any]]
    machines_index: dict[str, dict[str, Any]]
    database_available: bool
    warnings: list[str]


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa dados legados de data.json para o schema atual.")
    parser.add_argument("--file", required=True, help="Caminho para o data.json legado.")
    parser.add_argument(
        "--mode",
        choices=["clients", "full"],
        default="clients",
        help="clients = importa apenas clientes; full = importa clientes e alugueis historicos.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Executa a importacao de verdade. Sem essa flag, roda em dry-run.",
    )
    args = parser.parse_args()

    legacy_path = Path(args.file).expanduser()
    if not legacy_path.exists():
        raise SystemExit(f"Arquivo nao encontrado: {legacy_path}")

    legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
    stats = ImportStats()

    runtime = _build_runtime_context(apply=args.apply, mode=args.mode)
    if args.mode == "full" and not runtime.machines_index:
        runtime.machines_index = _build_offline_machine_index(legacy)
        if runtime.machines_index and not runtime.database_available:
            runtime.warnings.append(
                "foi usado um mapeamento offline de maquinas no dry-run full; "
                "confirme os nomes reais no banco antes do --apply."
            )

    print(f"Arquivo legado: {legacy_path}")
    print(f"Modo: {args.mode}")
    print(f"Execucao real: {'sim' if args.apply else 'nao (dry-run)'}")
    print(f"Banco disponivel: {'sim' if runtime.database_available else 'nao'}")
    print("")

    for warning in runtime.warnings:
        print(f"Aviso: {warning}")
    if runtime.warnings:
        print("")

    for client in legacy.get("clientes", []):
        _import_client(
            client,
            apply=args.apply,
            stats=stats,
            clients_index=runtime.clients_index,
        )

    if args.mode == "full":
        for rental in legacy.get("alugueis", []):
            _import_rental(
                rental,
                apply=args.apply,
                stats=stats,
                clients_index=runtime.clients_index,
                machines_index=runtime.machines_index,
                database_available=runtime.database_available,
            )

    print("")
    print("Resumo:")
    print(f"- clientes criados: {stats.clients_created}")
    print(f"- clientes ignorados: {stats.clients_skipped}")
    if args.mode == "full":
        print(f"- alugueis importados: {stats.rentals_created}")
        print(f"- alugueis ignorados: {stats.rentals_skipped}")
        print(f"- movimentos financeiros criados: {stats.financial_entries_created}")
        print(f"- maquinas sem mapeamento: {stats.machine_unmapped}")
    print(f"- erros de parse: {stats.parse_errors}")

    if not args.apply:
        print("")
        print("Dry-run concluido. Rode novamente com --apply para gravar no Supabase.")

    return 0


def _build_runtime_context(*, apply: bool, mode: str) -> RuntimeContext:
    warnings: list[str] = []

    if apply:
        return RuntimeContext(
            clients_index=_build_existing_client_index(),
            machines_index=_build_machine_index() if mode == "full" else {},
            database_available=True,
            warnings=warnings,
        )

    try:
        clients_index = _build_existing_client_index()
        machines_index = _build_machine_index() if mode == "full" else {}
        return RuntimeContext(
            clients_index=clients_index,
            machines_index=machines_index,
            database_available=True,
            warnings=warnings,
        )
    except Exception as exc:
        warnings.append(
            "nao foi possivel consultar o Supabase no dry-run; "
            "a verificacao de duplicidade contra o banco atual foi ignorada."
        )
        if mode == "full":
            warnings.append(
                "o dry-run completo sem banco nao consegue validar mapeamento real de maquinas; "
                "os alugueis podem aparecer como sem mapeamento."
            )
        warnings.append(f"detalhe tecnico: {exc}")
        return RuntimeContext(
            clients_index={},
            machines_index={},
            database_available=False,
            warnings=warnings,
        )


def _import_client(
    legacy_client: dict[str, Any],
    *,
    apply: bool,
    stats: ImportStats,
    clients_index: dict[str, dict[str, Any]],
) -> None:
    name = _clean_text(legacy_client.get("nome"))
    if not name:
        stats.parse_errors += 1
        print("Aviso: cliente legado sem nome foi ignorado.")
        return

    phone = _safe_normalize_phone(legacy_client.get("telefone"))
    name_key = _normalize_name_key(name)
    phone_key = f"phone:{phone}" if phone else None

    existing_by_phone = clients_index.get(phone_key) if phone_key else None
    existing_by_name = clients_index.get(f"name:{name_key}")

    if existing_by_name:
        stats.clients_skipped += 1
        print(f"[cliente][skip] {name} -> ja existe como {existing_by_name.get('nome')}")
        return

    shared_phone = bool(existing_by_phone and _normalize_name_key(existing_by_phone.get("nome")) != name_key)
    if existing_by_phone and not shared_phone:
        stats.clients_skipped += 1
        print(f"[cliente][skip] {name} -> ja existe como {existing_by_phone.get('nome')}")
        return

    payload = {
        "nome": normalizar_nome_cliente(name),
        "telefone": None if shared_phone else (phone or None),
        "saldo_horas": 0,
        "saldo_dinheiro": 0,
        "criado_em": _legacy_iso_to_utc(legacy_client.get("created_at")) or _now_utc_iso(),
        "atualizado_em": _legacy_iso_to_utc(legacy_client.get("updated_at")) or _now_utc_iso(),
    }

    if apply:
        result = supabase.table("clientes").insert(payload).execute()
        created = (result.data or [{}])[0]
        if created.get("id"):
            _index_client(clients_index, created)
    else:
        fake_created = {
            "id": f"dry-run:{name_key}",
            "nome": payload["nome"],
            "telefone": payload["telefone"],
        }
        _index_client(clients_index, fake_created)

    stats.clients_created += 1
    if shared_phone:
        print(
            f"[cliente][create-shared-phone] {name} | telefone legado {phone} "
            f"compartilhado com {existing_by_phone.get('nome')}; salvo sem telefone"
        )
        return

    print(f"[cliente][create] {name}{' | ' + phone if phone else ''}")


def _import_rental(
    legacy_rental: dict[str, Any],
    *,
    apply: bool,
    stats: ImportStats,
    clients_index: dict[str, dict[str, Any]],
    machines_index: dict[str, dict[str, Any]],
    database_available: bool,
) -> None:
    client_name = _clean_text(legacy_rental.get("cliente"))
    machine_name = _clean_text(legacy_rental.get("equip"))
    if not client_name or not machine_name:
        stats.parse_errors += 1
        print("[aluguel][erro] registro sem cliente ou maquina.")
        return

    machine = machines_index.get(_normalize_machine_key(machine_name))
    if not machine:
        stats.machine_unmapped += 1
        print(f"[aluguel][skip] maquina sem mapeamento: {machine_name}")
        return

    client = clients_index.get(f"name:{_normalize_name_key(client_name)}")
    if not client:
        placeholder = {
            "nome": normalizar_nome_cliente(client_name),
            "telefone": None,
            "saldo_horas": 0,
            "saldo_dinheiro": 0,
            "criado_em": _now_utc_iso(),
            "atualizado_em": _now_utc_iso(),
        }
        if apply:
            result = supabase.table("clientes").insert(placeholder).execute()
            client = (result.data or [{}])[0]
        else:
            client = {"id": f"dry-run:{_normalize_name_key(client_name)}", "nome": client_name, "telefone": None}
        _index_client(clients_index, client)
        stats.clients_created += 1
        print(f"[cliente][create-from-rental] {client_name}")

    started_at = _legacy_br_datetime_to_utc(legacy_rental.get("inicio"))
    ended_at = _legacy_br_datetime_to_utc(legacy_rental.get("fim"))
    if not started_at:
        stats.parse_errors += 1
        print(f"[aluguel][erro] sem inicio valido: {client_name} / {machine_name}")
        return

    duration_hours = _safe_float(legacy_rental.get("horas"))
    duration_minutes = round(duration_hours * 60, 2) if duration_hours is not None else _calculate_minutes(started_at, ended_at)
    total_value = round(_safe_float(legacy_rental.get("total")) or 0.0, 2)
    open_employee_id = resolve_funcionario_id(legacy_rental.get("funcionario"))

    if database_available:
        existing_session = (
            supabase.table("sessoes")
            .select("id")
            .eq("cliente_id", client["id"])
            .eq("maquina_id", machine["id"])
            .eq("iniciada_em", started_at)
            .limit(1)
            .execute()
        )
        if existing_session.data:
            stats.rentals_skipped += 1
            print(f"[aluguel][skip] ja existe: {client_name} / {machine_name} / {started_at}")
            return

    session_payload = {
        "cliente_id": client["id"],
        "maquina_id": machine["id"],
        "iniciada_em": started_at,
        "encerrada_em": ended_at,
        "tempo_usado_min": duration_minutes,
        "valor_cobrado": total_value,
        "status": "encerrada" if ended_at else "aberta",
        "funcionario_abertura_id": open_employee_id,
        "funcionario_encerramento_id": open_employee_id if ended_at else None,
        "observacoes": _build_legacy_rental_observation(legacy_rental),
        "criado_em": started_at,
        "atualizado_em": ended_at or started_at,
    }

    session_id = None
    if apply:
        result = supabase.table("sessoes").insert(session_payload).execute()
        session_id = (result.data or [{}])[0].get("id")
    else:
        session_id = f"dry-run-session:{client['id']}:{machine['id']}:{started_at}"

    stats.rentals_created += 1
    print(f"[aluguel][create] {client_name} / {machine.get('nome')} / R$ {total_value:.2f}")

    if total_value <= 0:
        return

    movement_exists = False
    if apply and session_id:
        movement_check = (
            supabase.table("movimentacoes")
            .select("id")
            .eq("sessao_id", session_id)
            .eq("categoria", "sessao")
            .limit(1)
            .execute()
        )
        movement_exists = bool(movement_check.data)

    if movement_exists:
        return

    movement_payload = {
        "tipo": "entrada",
        "categoria": "sessao",
        "valor": total_value,
        "descricao": _build_legacy_movement_description(legacy_rental, machine.get("nome") or machine_name),
        "cliente_id": client["id"],
        "funcionario_id": open_employee_id,
        "sessao_id": session_id,
        "metadata": {
            "legacy_source": "data.json",
            "legacy_pagamento": legacy_rental.get("pagamento"),
            "legacy_pago": legacy_rental.get("pago"),
            "legacy_modo": legacy_rental.get("modo"),
        },
        "criado_em": ended_at or started_at,
        "atualizado_em": ended_at or started_at,
    }

    if apply:
        supabase.table("movimentacoes").insert(movement_payload).execute()

    stats.financial_entries_created += 1


def _build_existing_client_index() -> dict[str, dict[str, Any]]:
    result = (
        supabase.table("clientes")
        .select("id, nome, telefone")
        .is_("deleted_at", "null")
        .execute()
    )
    index: dict[str, dict[str, Any]] = {}
    for client in result.data or []:
        _index_client(index, client)
    return index


def _build_machine_index() -> dict[str, dict[str, Any]]:
    result = (
        supabase.table("maquinas")
        .select("id, nome, tipo")
        .is_("deleted_at", "null")
        .execute()
    )
    index: dict[str, dict[str, Any]] = {}
    for machine in result.data or []:
        key = _normalize_machine_key(machine.get("nome"))
        if key:
            index[key] = machine
    return index


def _build_offline_machine_index(legacy: dict[str, Any]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for rental in legacy.get("alugueis", []):
        raw_name = _clean_text(rental.get("equip"))
        key = _normalize_machine_key(raw_name)
        if not key or key in index:
            continue
        canonical_name = _canonical_machine_name_from_key(key, fallback=raw_name)
        machine_type = "PS5" if key.startswith("ps5-") else "PC"
        index[key] = {
            "id": f"offline-machine:{key}",
            "nome": canonical_name,
            "tipo": machine_type,
        }
    return index


def _index_client(index: dict[str, dict[str, Any]], client: dict[str, Any]) -> None:
    name = _clean_text(client.get("nome"))
    if name:
        index[f"name:{_normalize_name_key(name)}"] = client
    phone = _safe_normalize_phone(client.get("telefone"))
    if phone:
        index[f"phone:{phone}"] = client


def _normalize_name_key(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(ascii_only.lower().split())


def _normalize_machine_key(value: str | None) -> str:
    raw = _normalize_name_key(value).replace("-", " ")
    digits = "".join(ch for ch in raw if ch.isdigit())
    if "ps5" in raw and digits:
        return f"ps5-{int(digits[-2:]):02d}"
    if "pc" in raw and digits:
        return f"pc-{int(digits[-2:]):02d}"
    return raw


def _canonical_machine_name_from_key(key: str, *, fallback: str = "") -> str:
    if key.startswith("pc-"):
        return f"PC {key.split('-', 1)[1]}"
    if key.startswith("ps5-"):
        return f"PS5 {key.split('-', 1)[1]}"
    return fallback or key.upper()


def _legacy_iso_to_utc(value: Any) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=LEGACY_TIMEZONE)
    return dt.astimezone(timezone.utc).isoformat()


def _legacy_br_datetime_to_utc(value: Any) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    try:
        dt = datetime.strptime(text, "%d/%m/%Y %H:%M")
    except ValueError:
        return None
    return dt.replace(tzinfo=LEGACY_TIMEZONE).astimezone(timezone.utc).isoformat()


def _calculate_minutes(started_at_iso: str, ended_at_iso: str | None) -> float | None:
    if not ended_at_iso:
        return None
    started = datetime.fromisoformat(started_at_iso.replace("Z", "+00:00"))
    ended = datetime.fromisoformat(ended_at_iso.replace("Z", "+00:00"))
    return round(max(0.0, (ended - started).total_seconds() / 60.0), 2)


def _safe_normalize_phone(value: Any) -> str:
    text = _clean_text(value)
    if not text:
        return ""
    try:
        return normalizar_telefone(text)
    except ValueError:
        return ""


def _safe_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _build_legacy_rental_observation(legacy_rental: dict[str, Any]) -> str:
    parts = [
        "Importado de data.json",
        f"Modo: {_clean_text(legacy_rental.get('modo')) or '-'}",
        f"Pagamento: {_clean_text(legacy_rental.get('pagamento')) or '-'}",
        f"Pago: {_clean_text(legacy_rental.get('pago')) or '-'}",
        f"Funcionario legado: {_clean_text(legacy_rental.get('funcionario')) or '-'}",
    ]
    if _clean_text(legacy_rental.get("obs_campeonato")):
        parts.append(f"Obs: {_clean_text(legacy_rental.get('obs_campeonato'))}")
    return " | ".join(parts)


def _build_legacy_movement_description(legacy_rental: dict[str, Any], machine_name: str) -> str:
    client_name = _clean_text(legacy_rental.get("cliente")) or "Cliente"
    payment = _clean_text(legacy_rental.get("pagamento")) or "nao informado"
    return f"Importado de data.json - sessao {machine_name} - {client_name} - pagamento: {payment}"


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
