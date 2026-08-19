from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from app.database import supabase


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def as_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None

    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def encode_bytea_text(value: str) -> str:
    return "\\x" + value.encode("utf-8").hex()


def decode_bytea_text(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, (bytes, bytearray, memoryview)):
        try:
            return bytes(value).decode("utf-8")
        except UnicodeDecodeError:
            return ""

    if isinstance(value, str):
        normalized = value.strip()
        if normalized.startswith("\\x"):
            try:
                return bytes.fromhex(normalized[2:]).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return ""
        return normalized

    return str(value)


def normalize_machine_record(record: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(record)

    normalized["id"] = normalized.get("id") or normalized.get("maquina_id")
    status_operacional = (
        normalized.get("status_operacional")
        or normalized.get("status")
        or "disponivel"
    )
    cliente_id = normalized.get("cliente_atual_id") or normalized.get("cliente_id")
    cliente_nome = (
        normalized.get("cliente_atual_nome")
        or normalized.get("cliente_nome")
        or normalized.get("cliente")
    )
    inicio = normalized.get("inicio_sessao_atual_em") or normalized.get("iniciada_em") or normalized.get("inicio")
    ocupada = bool(normalized.get("ocupada")) or normalized.get("sessao_atual_id") is not None
    status_view = normalized.get("status_atual") or normalized.get("status_exibicao")

    if status_view in {"livre", "ocupada", "manutencao", "indisponivel", "inativa"}:
        status = status_view
    elif status_operacional in {"manutencao", "indisponivel", "inativa"}:
        status = status_operacional
    else:
        status = "ocupada" if ocupada else "livre"

    normalized["status_operacional"] = status_operacional
    normalized["status"] = status
    normalized["cliente_id"] = cliente_id
    normalized["cliente_nome"] = cliente_nome
    normalized["inicio"] = inicio
    normalized["ocupada"] = ocupada or status == "ocupada"

    return normalized


def normalize_recarga_record(record: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(record)
    tipo = (normalized.get("tipo") or "").strip().lower()
    quantidade_horas = normalized.get("quantidade_horas")
    valor_financeiro = normalized.get("valor_financeiro")

    quantidade_horas_float = as_float(quantidade_horas, default=0.0) if quantidade_horas is not None else None
    valor_financeiro_float = as_float(valor_financeiro, default=0.0) if valor_financeiro is not None else None

    if normalized.get("valor") is None:
        if tipo in {"horas", "horas_por_saldo"}:
            normalized["valor"] = quantidade_horas_float or 0.0
        elif valor_financeiro_float is not None:
            normalized["valor"] = valor_financeiro_float
        else:
            normalized["valor"] = 0.0

    normalized["quantidade_horas"] = quantidade_horas_float
    normalized["valor_financeiro"] = valor_financeiro_float

    return normalized


def resolve_funcionario_id(funcionario_ref: Any) -> str | None:
    if isinstance(funcionario_ref, dict):
        funcionario_id = funcionario_ref.get("id")
        if funcionario_id:
            return funcionario_id
        funcionario_ref = funcionario_ref.get("usuario") or funcionario_ref.get("nome")

    if not funcionario_ref:
        return None

    referencia = str(funcionario_ref).strip()
    if not referencia:
        return None

    try:
        res = (
            supabase.table("funcionarios")
            .select("id, usuario, nome")
            .is_("deleted_at", "null")
            .order("nome")
            .execute()
        )
    except Exception:
        return None

    for funcionario in res.data or []:
        usuario = (funcionario.get("usuario") or "").strip().lower()
        nome = (funcionario.get("nome") or "").strip().lower()
        if referencia.lower() in {usuario, nome}:
            return funcionario.get("id")

    return None
