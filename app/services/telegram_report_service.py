from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.database import supabase
from app.services.schema_compat import as_float
from app.services.telegram_alert_service import (
    TelegramAlertRecipient,
    enviar_texto_telegram,
    parse_telegram_recipients,
)


BASE_DIR = Path(__file__).resolve().parents[2]
RUNTIME_DIR = BASE_DIR / ".runtime"
DAILY_REPORT_STATE_PATH = RUNTIME_DIR / "telegram_daily_report_state.json"


@dataclass(frozen=True)
class TelegramDailyReportConfig:
    enabled: bool
    bot_token: str | None
    recipients: list[TelegramAlertRecipient]
    invalid_chat_ids: list[str]
    disable_notification: bool
    schedule_time: str
    timezone_name: str


def obter_config_relatorio_diario_telegram() -> TelegramDailyReportConfig:
    enabled = _is_truthy(os.getenv("TELEGRAM_DAILY_REPORT_ENABLED"))
    bot_token = _clean_env(os.getenv("TELEGRAM_BOT_TOKEN") or "") or None

    raw_chat_ids = (
        os.getenv("TELEGRAM_DAILY_REPORT_CHAT_IDS")
        or os.getenv("TELEGRAM_ALERT_CHAT_IDS")
        or os.getenv("TELEGRAM_CHAT_IDS")
        or ""
    )
    raw_labels = (
        os.getenv("TELEGRAM_DAILY_REPORT_CHAT_LABELS")
        or os.getenv("TELEGRAM_ALERT_CHAT_LABELS")
        or os.getenv("TELEGRAM_CHAT_LABELS")
        or ""
    )
    recipients, invalid_chat_ids = parse_telegram_recipients(
        raw_chat_ids,
        raw_labels,
        default_label_prefix="Relatorio",
    )

    disable_notification = _is_truthy(os.getenv("TELEGRAM_DAILY_REPORT_DISABLE_NOTIFICATION"))
    schedule_time = _normalizar_horario_relatorio(os.getenv("TELEGRAM_DAILY_REPORT_TIME") or "23:00")
    timezone_name = _clean_env(os.getenv("TELEGRAM_DAILY_REPORT_TIMEZONE") or "America/Sao_Paulo") or "America/Sao_Paulo"

    return TelegramDailyReportConfig(
        enabled=enabled,
        bot_token=bot_token,
        recipients=recipients,
        invalid_chat_ids=invalid_chat_ids,
        disable_notification=disable_notification,
        schedule_time=schedule_time,
        timezone_name=timezone_name,
    )


def enviar_relatorio_diario_telegram(
    *,
    reference_date: str | None = None,
    config: TelegramDailyReportConfig | None = None,
) -> dict[str, Any]:
    config = config or obter_config_relatorio_diario_telegram()
    if not config.bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN nao esta configurado no .env.")

    if config.invalid_chat_ids:
        print(
            "Aviso: alguns destinos do relatorio diario do Telegram foram ignorados por formato invalido: "
            + ", ".join(config.invalid_chat_ids)
        )

    if not config.recipients:
        return {
            "enabled": config.enabled,
            "sent": 0,
            "failed": 0,
            "reason": "no-valid-recipients",
            "invalid_chat_ids": config.invalid_chat_ids,
        }

    resumo = gerar_resumo_diario_operacional(
        reference_date=reference_date,
        timezone_name=config.timezone_name,
    )
    resultado = enviar_texto_telegram(
        bot_token=config.bot_token,
        recipients=config.recipients,
        texto=resumo["message"],
        disable_notification=config.disable_notification,
    )
    return {
        "enabled": config.enabled,
        **resultado,
        "invalid_chat_ids": config.invalid_chat_ids,
        "reference_date": resumo["reference_date"],
        "message_preview": resumo["message"],
        "summary": resumo["summary"],
    }


def processar_agendamento_relatorio_diario_telegram() -> dict[str, Any]:
    config = obter_config_relatorio_diario_telegram()
    if not config.enabled:
        return {"enabled": False, "reason": "daily-report-disabled"}

    tz = ZoneInfo(config.timezone_name)
    now_local = datetime.now(tz)
    scheduled_time = _parse_schedule_time(config.schedule_time)
    scheduled_dt = datetime.combine(now_local.date(), scheduled_time, tzinfo=tz)

    if now_local < scheduled_dt:
        return {
            "enabled": True,
            "reason": "before-schedule",
            "reference_date": now_local.date().isoformat(),
            "schedule_time": config.schedule_time,
        }

    state = _load_daily_report_state()
    today_key = now_local.date().isoformat()
    if state.get("last_sent_date") == today_key:
        return {
            "enabled": True,
            "reason": "already-sent",
            "reference_date": today_key,
            "schedule_time": config.schedule_time,
        }

    result = enviar_relatorio_diario_telegram(reference_date=today_key, config=config)
    if result.get("sent", 0) > 0:
        _save_daily_report_state(
            {
                "last_sent_date": today_key,
                "last_sent_at": now_local.isoformat(),
                "schedule_time": config.schedule_time,
            }
        )
    return result


def gerar_resumo_diario_operacional(
    *,
    reference_date: str | None = None,
    timezone_name: str = "America/Sao_Paulo",
) -> dict[str, Any]:
    tz = ZoneInfo(timezone_name)
    alvo = _parse_reference_date(reference_date, tz)
    inicio_local = datetime.combine(alvo, time.min, tzinfo=tz)
    fim_local = inicio_local + timedelta(days=1)
    inicio_utc = inicio_local.astimezone(timezone.utc).isoformat()
    fim_utc = fim_local.astimezone(timezone.utc).isoformat()

    sessoes = (
        supabase.table("sessoes")
        .select("id, cliente_id, maquina_id, status, tempo_usado_min, iniciada_em, encerrada_em, valor_cobrado")
        .gte("iniciada_em", inicio_utc)
        .lt("iniciada_em", fim_utc)
        .execute()
    )
    movimentacoes = (
        supabase.table("movimentacoes")
        .select("id, tipo, categoria, valor, criado_em")
        .gte("criado_em", inicio_utc)
        .lt("criado_em", fim_utc)
        .execute()
    )
    recargas = (
        supabase.table("recargas")
        .select("id, tipo, quantidade_horas, valor_financeiro, criado_em")
        .gte("criado_em", inicio_utc)
        .lt("criado_em", fim_utc)
        .execute()
    )
    maquinas = (
        supabase.table("maquinas")
        .select("id, nome")
        .is_("deleted_at", "null")
        .execute()
    )
    clientes = (
        supabase.table("clientes")
        .select("id, nome")
        .is_("deleted_at", "null")
        .execute()
    )
    sessoes_abertas = (
        supabase.table("sessoes")
        .select("id")
        .eq("status", "aberta")
        .execute()
    )

    sessoes_data = sessoes.data or []
    movimentacoes_data = movimentacoes.data or []
    recargas_data = recargas.data or []
    maquinas_map = {item["id"]: item["nome"] for item in (maquinas.data or [])}
    clientes_map = {item["id"]: item["nome"] for item in (clientes.data or [])}

    total_locacoes = len(sessoes_data)
    total_abertas = len(sessoes_abertas.data or [])
    total_horas_consumidas = sum(as_float(item.get("tempo_usado_min")) for item in sessoes_data if item.get("tempo_usado_min")) / 60.0
    total_valor_sessoes = sum(as_float(item.get("valor_cobrado")) for item in sessoes_data)

    entradas = sum(as_float(item.get("valor")) for item in movimentacoes_data if item.get("tipo") == "entrada")
    saidas = sum(as_float(item.get("valor")) for item in movimentacoes_data if item.get("tipo") == "saida")
    saldo = entradas - saidas

    horas_recarregadas = sum(as_float(item.get("quantidade_horas")) for item in recargas_data if item.get("quantidade_horas") is not None)
    valor_recargas = sum(as_float(item.get("valor_financeiro")) for item in recargas_data if item.get("valor_financeiro") is not None)

    media_horas_por_locacao = (total_horas_consumidas / total_locacoes) if total_locacoes else 0.0
    total_recargas = len(recargas_data)
    top_maquinas = _calcular_ranking_maquinas(sessoes_data, maquinas_map, top_n=3)
    top_clientes = _calcular_ranking_clientes(sessoes_data, clientes_map, top_n=3)

    summary = {
        "reference_date": alvo.isoformat(),
        "total_locacoes": total_locacoes,
        "sessoes_abertas_agora": total_abertas,
        "horas_consumidas": round(total_horas_consumidas, 2),
        "media_horas_por_locacao": round(media_horas_por_locacao, 2),
        "total_recargas": total_recargas,
        "valor_sessoes": round(total_valor_sessoes, 2),
        "entradas": round(entradas, 2),
        "saidas": round(saidas, 2),
        "saldo": round(saldo, 2),
        "horas_recarregadas": round(horas_recarregadas, 2),
        "valor_recargas": round(valor_recargas, 2),
        "top_maquinas": top_maquinas,
        "top_clientes": top_clientes,
    }

    message = _montar_mensagem_relatorio(summary)
    return {
        "reference_date": alvo.isoformat(),
        "summary": summary,
        "message": message,
    }


def _calcular_ranking_maquinas(
    sessoes: list[dict[str, Any]],
    maquinas_map: dict[str, str],
    *,
    top_n: int = 3,
) -> list[dict[str, Any]]:
    ranking: dict[str, dict[str, float | int | str]] = {}
    for sessao in sessoes:
        maquina_id = sessao.get("maquina_id")
        if not maquina_id:
            continue
        item = ranking.setdefault(
            maquina_id,
            {
                "nome": maquinas_map.get(maquina_id, "Maquina"),
                "locacoes": 0,
                "minutos": 0.0,
            },
        )
        item["locacoes"] = int(item["locacoes"]) + 1
        item["minutos"] = float(item["minutos"]) + as_float(sessao.get("tempo_usado_min"))

    if not ranking:
        return []

    ordenado = sorted(
        ranking.values(),
        key=lambda item: (float(item["minutos"]), int(item["locacoes"])),
        reverse=True,
    )
    return ordenado[:top_n]


def _calcular_ranking_clientes(
    sessoes: list[dict[str, Any]],
    clientes_map: dict[str, str],
    *,
    top_n: int = 3,
) -> list[dict[str, Any]]:
    ranking: dict[str, dict[str, float | int | str]] = {}
    for sessao in sessoes:
        cliente_id = sessao.get("cliente_id")
        if not cliente_id:
            continue
        item = ranking.setdefault(
            cliente_id,
            {
                "nome": clientes_map.get(cliente_id, "Cliente"),
                "locacoes": 0,
                "horas": 0.0,
            },
        )
        item["locacoes"] = int(item["locacoes"]) + 1
        item["horas"] = float(item["horas"]) + (as_float(sessao.get("tempo_usado_min")) / 60.0)

    if not ranking:
        return []

    ordenado = sorted(
        ranking.values(),
        key=lambda item: (float(item["horas"]), int(item["locacoes"])),
        reverse=True,
    )
    return ordenado[:top_n]


def _montar_mensagem_relatorio(summary: dict[str, Any]) -> str:
    data_txt = _formatar_data_br(summary["reference_date"])
    top_maquinas = summary.get("top_maquinas") or []
    top_clientes = summary.get("top_clientes") or []

    linhas = [
        "ARENA WOLF",
        f"Relatorio diario | {data_txt}",
        "",
        "OPERACAO",
        f"Locacoes iniciadas: {summary['total_locacoes']}",
        f"Sessoes abertas agora: {summary['sessoes_abertas_agora']}",
        f"Horas consumidas: {_formatar_horas_decimal(summary['horas_consumidas'])}",
        f"Media por locacao: {_formatar_horas_decimal(summary['media_horas_por_locacao'])}",
        f"Horas recarregadas: {_formatar_horas_decimal(summary['horas_recarregadas'])}",
        f"Recargas realizadas: {summary['total_recargas']}",
        "",
        "FINANCEIRO",
        f"Entradas: {_formatar_moeda(summary['entradas'])}",
        f"Saidas: {_formatar_moeda(summary['saidas'])}",
        f"Saldo do dia: {_formatar_moeda(summary['saldo'])}",
        f"Valor de recargas: {_formatar_moeda(summary['valor_recargas'])}",
        f"Valor de sessoes: {_formatar_moeda(summary['valor_sessoes'])}",
    ]

    linhas.append("")
    linhas.append("TOP MAQUINAS")
    if top_maquinas:
        for idx, maquina in enumerate(top_maquinas, start=1):
            linhas.append(
                f"{idx}. {maquina['nome']} - {_formatar_minutos(maquina['minutos'])} em {int(maquina['locacoes'])} locacoes"
            )
    else:
        linhas.append("Sem uso registrado no periodo.")

    linhas.append("")
    linhas.append("TOP CLIENTES")
    if top_clientes:
        for idx, cliente in enumerate(top_clientes, start=1):
            linhas.append(
                f"{idx}. {cliente['nome']} - {_formatar_horas_decimal(cliente['horas'])} em {int(cliente['locacoes'])} locacoes"
            )
    else:
        linhas.append("Sem uso registrado no periodo.")

    return "\n".join(linhas)


def _parse_reference_date(reference_date: str | None, tz: ZoneInfo) -> date:
    if not reference_date:
        return datetime.now(tz).date()
    return datetime.strptime(reference_date, "%Y-%m-%d").date()


def _normalizar_horario_relatorio(value: str) -> str:
    raw = _clean_env(value) or "23:00"
    parsed = _parse_schedule_time(raw)
    return parsed.strftime("%H:%M")


def _parse_schedule_time(value: str) -> time:
    return datetime.strptime(value, "%H:%M").time()


def _load_daily_report_state() -> dict[str, Any]:
    if not DAILY_REPORT_STATE_PATH.exists():
        return {}
    try:
        return json.loads(DAILY_REPORT_STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_daily_report_state(state: dict[str, Any]) -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    DAILY_REPORT_STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )


def _formatar_data_br(value: str) -> str:
    return datetime.strptime(value, "%Y-%m-%d").strftime("%d/%m/%Y")


def _formatar_horas_decimal(value: float) -> str:
    return f"{max(0.0, float(value or 0.0)):.2f}".replace(".", ",") + "h"


def _formatar_minutos(value: float) -> str:
    total_minutos = int(round(max(0.0, float(value or 0.0))))
    horas = total_minutos // 60
    minutos = total_minutos % 60
    return f"{horas:02d}:{minutos:02d}"


def _formatar_moeda(value: float) -> str:
    return "R$ " + f"{max(0.0, float(value or 0.0)):.2f}".replace(".", ",")


def _clean_env(value: str) -> str:
    return (value or "").strip().strip('"').strip("'")


def _is_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on", "sim"}
