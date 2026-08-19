from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.database import supabase
from app.services.cliente_service import PRECO_HORA
from app.services.cliente_service import normalizar_telefone
from app.services.schema_compat import parse_datetime, utc_now_iso
from app.services.whatsapp_service import ensure_default_channel_id, ensure_whatsapp_tables_ready


@dataclass(frozen=True)
class WhatsAppAlertRecipient:
    phone: str
    label: str


@dataclass(frozen=True)
class WhatsAppAlertConfig:
    recipients: list[WhatsAppAlertRecipient]
    invalid_numbers: list[str]


def whatsapp_alertas_habilitados() -> bool:
    raw = (os.getenv("WHATSAPP_ALERT_NEW_RENTAL_ENABLED") or "").strip().lower()
    return raw in {"1", "true", "yes", "on", "sim"}


def listar_destinatarios_alerta() -> list[WhatsAppAlertRecipient]:
    return obter_config_alertas().recipients


def obter_config_alertas() -> WhatsAppAlertConfig:
    raw_numbers = os.getenv("WHATSAPP_ALERT_ADMIN_NUMBERS") or ""
    raw_labels = os.getenv("WHATSAPP_ALERT_ADMIN_LABELS") or ""

    numeros = [_limpar_item_env(item) for item in raw_numbers.replace(";", ",").split(",")]
    numeros = [item for item in numeros if item]
    labels = [item.strip() for item in raw_labels.replace(";", ",").split(",")]

    destinatarios: list[WhatsAppAlertRecipient] = []
    invalidos: list[str] = []
    for idx, numero in enumerate(numeros, start=1):
        try:
            telefone = normalizar_telefone(numero, obrigatorio=True)
        except ValueError:
            invalidos.append(numero)
            continue

        label = labels[idx - 1] if idx - 1 < len(labels) and labels[idx - 1] else f"Administrador {idx}"
        destinatarios.append(WhatsAppAlertRecipient(phone=telefone, label=label))

    return WhatsAppAlertConfig(recipients=destinatarios, invalid_numbers=invalidos)


def enfileirar_alerta_nova_locacao(
    *,
    maquina_nome: str,
    maquina_tipo: str,
    cliente_nome: str,
    saldo_horas_inicial: float | None,
    inicio_iso: str | None,
) -> dict[str, object]:
    ensure_whatsapp_tables_ready()

    if not whatsapp_alertas_habilitados():
        return {"enabled": False, "queued": 0, "reason": "alerts-disabled"}

    config = obter_config_alertas()
    destinatarios = config.recipients
    if config.invalid_numbers:
        print(
            "Aviso: alguns numeros de alerta do WhatsApp foram ignorados por formato invalido: "
            + ", ".join(config.invalid_numbers)
        )

    if not destinatarios:
        return {
            "enabled": True,
            "queued": 0,
            "reason": "no-valid-recipients",
            "invalid_numbers": config.invalid_numbers,
        }

    canal_id = ensure_default_channel_id()
    inicio_local = _formatar_inicio_local(inicio_iso)
    template_name = (os.getenv("WHATSAPP_ALERT_NEW_RENTAL_TEMPLATE_NAME") or "").strip()
    template_language = (os.getenv("WHATSAPP_ALERT_TEMPLATE_LANGUAGE") or "pt_BR").strip()
    queued_ids: list[str] = []

    for destinatario in destinatarios:
        contato = _ensure_alert_contact(canal_id=canal_id, destinatario=destinatario)
        conversa = _ensure_alert_conversation(contato_id=contato["id"])
        payload = _montar_payload_alerta(
            destinatario=destinatario,
            maquina_nome=maquina_nome,
            maquina_tipo=maquina_tipo,
            cliente_nome=cliente_nome,
            saldo_horas_inicial=saldo_horas_inicial,
            inicio_local=inicio_local,
            template_name=template_name,
            template_language=template_language,
        )
        result = supabase.table("whatsapp_outbox").insert(payload | {"contato_id": contato["id"], "conversa_id": conversa["id"]}).execute()
        if result.data:
            queued_ids.append(result.data[0]["id"])

    return {
        "enabled": True,
        "queued": len(queued_ids),
        "outbox_ids": queued_ids,
        "invalid_numbers": config.invalid_numbers,
    }


def _limpar_item_env(valor: str) -> str:
    return (valor or "").strip().strip('"').strip("'")


def _formatar_inicio_local(inicio_iso: str | None) -> str:
    inicio = parse_datetime(inicio_iso)
    if not inicio:
        return "horario nao informado"
    return inicio.astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M:%S")


def _ensure_alert_contact(*, canal_id: str, destinatario: WhatsAppAlertRecipient) -> dict:
    existing = (
        supabase.table("whatsapp_contatos")
        .select("*")
        .eq("canal_id", canal_id)
        .eq("telefone_normalizado", destinatario.phone)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
    )
    payload = {
        "canal_id": canal_id,
        "nome_exibicao": destinatario.label,
        "nome_perfil": destinatario.label,
        "telefone": destinatario.phone,
        "telefone_normalizado": destinatario.phone,
        "wa_id": destinatario.phone,
        "origem": "manual",
        "status": "lead",
        "ultima_mensagem_em": utc_now_iso(),
    }

    if existing.data:
        contato = existing.data[0]
        (
            supabase.table("whatsapp_contatos")
            .update(payload)
            .eq("id", contato["id"])
            .execute()
        )
        contato.update(payload)
        return contato

    created = supabase.table("whatsapp_contatos").insert(payload).execute()
    if not created.data:
        raise RuntimeError("Nao foi possivel criar o contato administrativo do alerta.")
    return created.data[0]


def _ensure_alert_conversation(*, contato_id: str) -> dict:
    existing = (
        supabase.table("whatsapp_conversas")
        .select("*")
        .eq("contato_id", contato_id)
        .is_("encerrada_em", "null")
        .order("aberta_em", desc=True)
        .limit(1)
        .execute()
    )
    payload = {
        "status": "aberta",
        "origem": "outbound",
        "prioridade": "normal",
        "assunto": "Alertas operacionais",
        "ultima_mensagem_em": utc_now_iso(),
    }

    if existing.data:
        conversa = existing.data[0]
        (
            supabase.table("whatsapp_conversas")
            .update(payload)
            .eq("id", conversa["id"])
            .execute()
        )
        conversa.update(payload)
        return conversa

    created = (
        supabase.table("whatsapp_conversas")
        .insert(
            {
                "contato_id": contato_id,
                "aberta_em": utc_now_iso(),
                **payload,
            }
        )
        .execute()
    )
    if not created.data:
        raise RuntimeError("Nao foi possivel criar a conversa administrativa de alerta.")
    return created.data[0]


def _montar_payload_alerta(
    *,
    destinatario: WhatsAppAlertRecipient,
    maquina_nome: str,
    maquina_tipo: str,
    cliente_nome: str,
    saldo_horas_inicial: float | None,
    inicio_local: str,
    template_name: str,
    template_language: str,
) -> dict:
    saldo_inicial_txt = _formatar_horas_hms(saldo_horas_inicial)
    valor_txt = _formatar_valor_alerta(saldo_horas_inicial)
    previsao_termino_txt = _formatar_previsao_termino_local(inicio_local, saldo_horas_inicial)
    texto = (
        "ARENA WOLF\n"
        "Nova locacao iniciada.\n"
        f"Maquina: {maquina_nome} ({maquina_tipo})\n"
        f"Cliente: {cliente_nome}\n"
        f"Saldo inicial: {saldo_inicial_txt}\n"
        f"Valor: {valor_txt}\n"
        f"Inicio: {inicio_local}\n"
        f"Previsao de termino: {previsao_termino_txt}"
    )

    base_payload = {
        "tipo": "texto",
        "destino": destinatario.phone,
        "destino_normalizado": destinatario.phone,
        "texto": texto,
        "status": "pendente",
        "idempotency_key": (
            f"new-rental:{destinatario.phone}:{maquina_nome.strip().lower()}:{cliente_nome.strip().lower()}:{inicio_local}"
        ),
        "payload": {
            "source": "nova_locacao_alerta",
            "maquina_nome": maquina_nome,
            "maquina_tipo": maquina_tipo,
            "cliente_nome": cliente_nome,
            "saldo_horas_inicial": saldo_horas_inicial,
            "saldo_inicial_hms": saldo_inicial_txt,
            "valor_alerta": valor_txt,
            "inicio_local": inicio_local,
            "previsao_termino_local": previsao_termino_txt,
        },
    }

    if template_name:
        base_payload["tipo"] = "template"
        base_payload["template_nome"] = template_name
        base_payload["payload"] = {
            **base_payload["payload"],
            "template_language_code": template_language,
            "template_components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": maquina_nome},
                        {"type": "text", "text": cliente_nome},
                        {"type": "text", "text": saldo_inicial_txt},
                        {"type": "text", "text": valor_txt},
                        {"type": "text", "text": inicio_local},
                        {"type": "text", "text": previsao_termino_txt},
                    ],
                }
            ],
        }

    return base_payload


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


def _formatar_previsao_termino_local(inicio_local: str, horas: float | None) -> str:
    inicio = datetime.strptime(inicio_local, "%d/%m/%Y %H:%M:%S")
    termino = inicio + timedelta(seconds=_horas_para_segundos(horas))
    return termino.strftime("%d/%m/%Y %H:%M:%S")


def _horas_para_segundos(valor: float | None) -> int:
    return int(max(0.0, float(valor or 0.0)) * 3600)


def _formatar_valor_alerta(horas: float | None) -> str:
    total = max(0.0, float(horas or 0.0)) * float(PRECO_HORA)
    return "R$ " + f"{total:.2f}".replace(".", ",")
