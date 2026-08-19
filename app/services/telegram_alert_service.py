from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.services.cliente_service import PRECO_HORA
from app.services.schema_compat import parse_datetime


@dataclass(frozen=True)
class TelegramAlertRecipient:
    chat_id: str
    label: str


@dataclass(frozen=True)
class TelegramAlertConfig:
    bot_token: str | None
    recipients: list[TelegramAlertRecipient]
    invalid_chat_ids: list[str]
    disable_notification: bool


def telegram_alertas_habilitados() -> bool:
    return _is_truthy(os.getenv("TELEGRAM_ALERT_NEW_RENTAL_ENABLED"))


def obter_config_alertas_telegram() -> TelegramAlertConfig:
    raw_chat_ids = (
        os.getenv("TELEGRAM_ALERT_CHAT_IDS")
        or os.getenv("TELEGRAM_CHAT_IDS")
        or ""
    )
    raw_labels = (
        os.getenv("TELEGRAM_ALERT_CHAT_LABELS")
        or os.getenv("TELEGRAM_CHAT_LABELS")
        or ""
    )
    bot_token = _limpar_item_env(os.getenv("TELEGRAM_BOT_TOKEN") or "")
    disable_notification = _is_truthy(os.getenv("TELEGRAM_ALERT_DISABLE_NOTIFICATION"))

    destinatarios, invalidos = parse_telegram_recipients(raw_chat_ids, raw_labels)

    return TelegramAlertConfig(
        bot_token=bot_token or None,
        recipients=destinatarios,
        invalid_chat_ids=invalidos,
        disable_notification=disable_notification,
    )


def enviar_alerta_nova_locacao_telegram(
    *,
    maquina_nome: str,
    maquina_tipo: str,
    cliente_nome: str,
    saldo_horas_inicial: float | None,
    inicio_iso: str | None,
) -> dict[str, Any]:
    if not telegram_alertas_habilitados():
        return {"enabled": False, "sent": 0, "failed": 0, "reason": "alerts-disabled"}

    config = obter_config_alertas_telegram()
    if config.invalid_chat_ids:
        print(
            "Aviso: alguns destinos de alerta do Telegram foram ignorados por formato invalido: "
            + ", ".join(config.invalid_chat_ids)
        )

    if not config.bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN nao esta configurado no .env.")

    if not config.recipients:
        return {
            "enabled": True,
            "sent": 0,
            "failed": 0,
            "reason": "no-valid-recipients",
            "invalid_chat_ids": config.invalid_chat_ids,
        }

    texto = _montar_texto_alerta(
        maquina_nome=maquina_nome,
        maquina_tipo=maquina_tipo,
        cliente_nome=cliente_nome,
        saldo_horas_inicial=saldo_horas_inicial,
        inicio_iso=inicio_iso,
    )
    resultado = enviar_texto_telegram(
        bot_token=config.bot_token,
        recipients=config.recipients,
        texto=texto,
        disable_notification=config.disable_notification,
    )
    return {
        "enabled": True,
        **resultado,
        "invalid_chat_ids": config.invalid_chat_ids,
        "message_preview": texto,
    }


def parse_telegram_recipients(
    raw_chat_ids: str,
    raw_labels: str,
    *,
    default_label_prefix: str = "Destino",
) -> tuple[list[TelegramAlertRecipient], list[str]]:
    chat_ids = [_limpar_item_env(item) for item in raw_chat_ids.replace(";", ",").split(",")]
    chat_ids = [item for item in chat_ids if item]
    labels = [_limpar_item_env(item) for item in raw_labels.replace(";", ",").split(",")]

    destinatarios: list[TelegramAlertRecipient] = []
    invalidos: list[str] = []
    for idx, chat_id in enumerate(chat_ids, start=1):
        if not _chat_id_telegram_valido(chat_id):
            invalidos.append(chat_id)
            continue

        label = labels[idx - 1] if idx - 1 < len(labels) and labels[idx - 1] else f"{default_label_prefix} {idx}"
        destinatarios.append(TelegramAlertRecipient(chat_id=chat_id, label=label))

    return destinatarios, invalidos


def enviar_texto_telegram(
    *,
    bot_token: str,
    recipients: list[TelegramAlertRecipient],
    texto: str,
    disable_notification: bool = False,
) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    enviados = 0
    falhos = 0
    itens: list[dict[str, Any]] = []

    with httpx.Client(timeout=20.0) as client:
        for destinatario in recipients:
            try:
                response = client.post(
                    url,
                    json={
                        "chat_id": destinatario.chat_id,
                        "text": texto,
                        "disable_notification": disable_notification,
                        "disable_web_page_preview": True,
                    },
                )
                if response.status_code >= 400:
                    raise RuntimeError(f"Telegram respondeu {response.status_code}: {response.text}")

                response_data = response.json()
                if not response_data.get("ok"):
                    raise RuntimeError(f"Telegram recusou o envio: {response_data}")

                result = response_data.get("result") or {}
                enviados += 1
                itens.append(
                    {
                        "chat_id": destinatario.chat_id,
                        "label": destinatario.label,
                        "status": "sent",
                        "message_id": result.get("message_id"),
                        "date": result.get("date"),
                    }
                )
            except Exception as exc:
                falhos += 1
                itens.append(
                    {
                        "chat_id": destinatario.chat_id,
                        "label": destinatario.label,
                        "status": "failed",
                        "error": str(exc),
                    }
                )

    return {
        "sent": enviados,
        "failed": falhos,
        "items": itens,
    }


def _montar_texto_alerta(
    *,
    maquina_nome: str,
    maquina_tipo: str,
    cliente_nome: str,
    saldo_horas_inicial: float | None,
    inicio_iso: str | None,
) -> str:
    inicio_local = _formatar_inicio_local(inicio_iso)
    saldo_inicial_txt = _formatar_horas_hms(saldo_horas_inicial)
    valor_txt = _formatar_valor_alerta(saldo_horas_inicial)
    previsao_termino_txt = _formatar_previsao_termino_local(inicio_iso, saldo_horas_inicial)
    return (
        "ARENA WOLF\n"
        "Nova locacao iniciada.\n"
        f"Maquina: {maquina_nome} ({maquina_tipo})\n"
        f"Cliente: {cliente_nome}\n"
        f"Saldo inicial: {saldo_inicial_txt}\n"
        f"Valor: {valor_txt}\n"
        f"Inicio: {inicio_local}\n"
        f"Previsao de termino: {previsao_termino_txt}"
    )


def _formatar_inicio_local(inicio_iso: str | None) -> str:
    inicio = parse_datetime(inicio_iso)
    if not inicio:
        return "horario nao informado"
    return inicio.astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M:%S")


def _formatar_horas_alerta(valor: float | None) -> str:
    if valor is None:
        return "0,00h"
    return f"{max(0.0, float(valor)):.2f}".replace(".", ",") + "h"


def _formatar_horas_hms(valor: float | None) -> str:
    total_segundos = _horas_para_segundos(valor)
    horas = total_segundos // 3600
    minutos = (total_segundos % 3600) // 60
    segundos = total_segundos % 60
    return f"{horas:02d}:{minutos:02d}:{segundos:02d}"


def _formatar_previsao_termino_local(inicio_iso: str | None, horas: float | None) -> str:
    inicio = parse_datetime(inicio_iso)
    if not inicio:
        return "horario nao informado"
    termino = inicio + timedelta(seconds=_horas_para_segundos(horas))
    return termino.astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M:%S")


def _horas_para_segundos(valor: float | None) -> int:
    return int(max(0.0, float(valor or 0.0)) * 3600)


def _formatar_valor_alerta(horas: float | None) -> str:
    total = max(0.0, float(horas or 0.0)) * float(PRECO_HORA)
    return "R$ " + f"{total:.2f}".replace(".", ",")


def _limpar_item_env(valor: str) -> str:
    return (valor or "").strip().strip('"').strip("'")


def _chat_id_telegram_valido(valor: str) -> bool:
    normalized = _limpar_item_env(valor)
    if not normalized:
        return False
    if re.fullmatch(r"-?\d{5,20}", normalized):
        return True
    return bool(re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{4,}", normalized))


def _is_truthy(valor: str | None) -> bool:
    return (valor or "").strip().lower() in {"1", "true", "yes", "on", "sim"}
