from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.database import supabase
from app.services.cliente_service import normalizar_telefone

_WHATSAPP_TABLES_READY: bool | None = None


@dataclass(frozen=True)
class WhatsAppSettings:
    verify_token: str | None
    app_secret: str | None
    access_token: str | None
    phone_number_id: str | None
    graph_api_version: str
    backend_host: str
    backend_port: int


def get_whatsapp_settings() -> WhatsAppSettings:
    port_raw = os.getenv("BACKEND_PORT", "8000").strip() or "8000"
    try:
        backend_port = int(port_raw)
    except ValueError:
        backend_port = 8000

    return WhatsAppSettings(
        verify_token=(os.getenv("WHATSAPP_VERIFY_TOKEN") or "").strip() or None,
        app_secret=(os.getenv("WHATSAPP_APP_SECRET") or "").strip() or None,
        access_token=(os.getenv("WHATSAPP_ACCESS_TOKEN") or "").strip() or None,
        phone_number_id=(os.getenv("WHATSAPP_PHONE_NUMBER_ID") or "").strip() or None,
        graph_api_version=(os.getenv("WHATSAPP_GRAPH_API_VERSION") or "v23.0").strip(),
        backend_host=(os.getenv("BACKEND_HOST") or "0.0.0.0").strip(),
        backend_port=backend_port,
    )


def verify_webhook_subscription(mode: str | None, verify_token: str | None, challenge: str | None) -> str | None:
    settings = get_whatsapp_settings()
    if not settings.verify_token:
        raise RuntimeError("WHATSAPP_VERIFY_TOKEN nao esta configurado no .env.")

    if mode == "subscribe" and verify_token == settings.verify_token and challenge:
        return challenge
    return None


def validate_webhook_signature(raw_body: bytes, signature_header: str | None) -> bool:
    settings = get_whatsapp_settings()
    if not settings.app_secret:
        return True

    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected_signature = "sha256=" + hmac.new(
        settings.app_secret.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_signature, signature_header)


def ensure_whatsapp_tables_ready(force_refresh: bool = False) -> None:
    global _WHATSAPP_TABLES_READY

    if _WHATSAPP_TABLES_READY and not force_refresh:
        return

    try:
        supabase.table("whatsapp_webhook_events").select("id").limit(1).execute()
        supabase.table("whatsapp_contatos").select("id").limit(1).execute()
        supabase.table("whatsapp_conversas").select("id").limit(1).execute()
        supabase.table("whatsapp_mensagens").select("id").limit(1).execute()
        supabase.table("whatsapp_outbox").select("id").limit(1).execute()
        _WHATSAPP_TABLES_READY = True
    except Exception as exc:
        raise RuntimeError(
            "As tabelas do WhatsApp ainda nao estao prontas no Supabase. "
            "Execute os arquivos schema/06-whatsapp-canais-e-contatos.sql, "
            "schema/07-whatsapp-conversas-e-mensagens.sql e "
            "schema/08-whatsapp-outbox-e-webhooks.sql."
        ) from exc


def ensure_default_channel_id() -> str:
    ensure_whatsapp_tables_ready()
    return _ensure_default_channel_id()


def process_webhook_payload(payload: dict[str, Any]) -> dict[str, int]:
    ensure_whatsapp_tables_ready()

    summary = {
        "entries": 0,
        "changes": 0,
        "messages": 0,
        "statuses": 0,
        "contacts_created": 0,
        "conversations_opened": 0,
    }

    if payload.get("object") != "whatsapp_business_account":
        return summary

    entries = payload.get("entry") or []
    summary["entries"] = len(entries)

    for entry in entries:
        for change in entry.get("changes") or []:
            summary["changes"] += 1
            value = change.get("value") or {}
            channel_id = _upsert_channel(value.get("metadata") or {})
            event_id = _insert_webhook_event(
                canal_id=channel_id,
                event_type=change.get("field") or "messages",
                provider_event_id=_extract_provider_event_id(value),
                wa_message_id=_extract_wa_message_id(value),
                payload=change,
            )

            try:
                result = _process_change(value=value, canal_id=channel_id)
                summary["messages"] += result["messages"]
                summary["statuses"] += result["statuses"]
                summary["contacts_created"] += result["contacts_created"]
                summary["conversations_opened"] += result["conversations_opened"]
                _update_webhook_event(event_id, "processado")
            except Exception as exc:
                _update_webhook_event(event_id, "falhou", str(exc))
                raise

    return summary


def _process_change(value: dict[str, Any], canal_id: str | None) -> dict[str, int]:
    contacts_by_wa_id = {
        contato.get("wa_id"): contato
        for contato in (value.get("contacts") or [])
        if contato.get("wa_id")
    }
    result = {
        "messages": 0,
        "statuses": 0,
        "contacts_created": 0,
        "conversations_opened": 0,
    }

    for message in value.get("messages") or []:
        wa_id = message.get("from") or ""
        phone_normalized = _normalize_remote_phone(wa_id)
        cliente = _find_cliente_by_phone(phone_normalized)
        contact_data = contacts_by_wa_id.get(wa_id) or {}
        contact, created = _upsert_contact(
            canal_id=canal_id,
            cliente=cliente,
            contact_payload=contact_data,
            raw_phone=wa_id,
            phone_normalized=phone_normalized,
            event_at=_parse_whatsapp_timestamp(message.get("timestamp")),
        )
        if created:
            result["contacts_created"] += 1

        conversa, conversa_created = _get_or_create_open_conversation(
            contato=contact,
            cliente=cliente,
            event_at=_parse_whatsapp_timestamp(message.get("timestamp")),
        )
        if conversa_created:
            result["conversations_opened"] += 1

        _insert_incoming_message(
            conversa=conversa,
            contato=contact,
            cliente=cliente,
            message=message,
        )
        _touch_cliente_last_contact(cliente, message.get("timestamp"))
        result["messages"] += 1

    for status in value.get("statuses") or []:
        _apply_status_update(status)
        result["statuses"] += 1

    return result


def _extract_provider_event_id(value: dict[str, Any]) -> str | None:
    messages = value.get("messages") or []
    if messages:
        return messages[0].get("id")

    statuses = value.get("statuses") or []
    if statuses:
        return statuses[0].get("id")

    metadata = value.get("metadata") or {}
    return metadata.get("phone_number_id")


def _extract_wa_message_id(value: dict[str, Any]) -> str | None:
    messages = value.get("messages") or []
    if messages:
        return messages[0].get("id")

    statuses = value.get("statuses") or []
    if statuses:
        return statuses[0].get("id")

    return None


def _parse_whatsapp_timestamp(timestamp_value: Any) -> str | None:
    if not timestamp_value:
        return None

    try:
        return datetime.fromtimestamp(int(timestamp_value), tz=timezone.utc).isoformat()
    except Exception:
        return None


def _normalize_remote_phone(raw_phone: str) -> str:
    raw_phone = (raw_phone or "").strip()
    if not raw_phone:
        raise ValueError("Webhook sem telefone de origem.")

    if raw_phone.startswith("+"):
        raw_phone = raw_phone[1:]

    return normalizar_telefone(raw_phone, obrigatorio=True)


def _find_cliente_by_phone(phone_normalized: str) -> dict[str, Any] | None:
    res = (
        supabase.table("clientes")
        .select("*")
        .eq("telefone", phone_normalized)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
    )
    if res.data:
        return res.data[0]
    return None


def _ensure_default_channel_id() -> str:
    settings = get_whatsapp_settings()
    default_phone_number_id = settings.phone_number_id

    if default_phone_number_id:
        existing = (
            supabase.table("whatsapp_canais")
            .select("*")
            .eq("phone_number_id", default_phone_number_id)
            .is_("deleted_at", "null")
            .limit(1)
            .execute()
        )
        if existing.data:
            return existing.data[0]["id"]

        created = (
            supabase.table("whatsapp_canais")
            .insert(
                {
                    "nome": f"Canal {default_phone_number_id}",
                    "provider": "meta_cloud_api",
                    "phone_number_id": default_phone_number_id,
                    "numero_exibicao": default_phone_number_id,
                    "status": "sandbox",
                }
            )
            .execute()
        )
        if created.data:
            return created.data[0]["id"]

    fallback = (
        supabase.table("whatsapp_canais")
        .select("*")
        .is_("deleted_at", "null")
        .order("criado_em")
        .limit(1)
        .execute()
    )
    if fallback.data:
        return fallback.data[0]["id"]

    created = (
        supabase.table("whatsapp_canais")
        .insert(
            {
                "nome": "Canal padrao WhatsApp",
                "provider": "meta_cloud_api",
                "status": "sandbox",
            }
        )
        .execute()
    )
    if not created.data:
        raise RuntimeError("Nao foi possivel criar o canal padrao do WhatsApp.")
    return created.data[0]["id"]


def _upsert_channel(metadata: dict[str, Any]) -> str | None:
    phone_number_id = (metadata or {}).get("phone_number_id")
    display_phone = (metadata or {}).get("display_phone_number")
    business_account_id = (metadata or {}).get("business_account_id")

    if not phone_number_id and not display_phone:
        return _ensure_default_channel_id()

    existing = None
    if phone_number_id:
        res = (
            supabase.table("whatsapp_canais")
            .select("*")
            .eq("phone_number_id", phone_number_id)
            .is_("deleted_at", "null")
            .limit(1)
            .execute()
        )
        if res.data:
            existing = res.data[0]

    if existing:
        update_payload = {
            "numero_exibicao": display_phone or existing.get("numero_exibicao"),
            "business_account_id": business_account_id or existing.get("business_account_id"),
            "status": existing.get("status") or "sandbox",
        }
        (
            supabase.table("whatsapp_canais")
            .update(update_payload)
            .eq("id", existing["id"])
            .execute()
        )
        return existing["id"]

    insert_payload = {
        "nome": f"Canal {display_phone or phone_number_id}",
        "provider": "meta_cloud_api",
        "phone_number_id": phone_number_id,
        "business_account_id": business_account_id,
        "numero_exibicao": display_phone,
        "status": "sandbox",
    }
    res = supabase.table("whatsapp_canais").insert(insert_payload).execute()
    if res.data:
        return res.data[0]["id"]
    return _ensure_default_channel_id()


def _upsert_contact(
    *,
    canal_id: str | None,
    cliente: dict[str, Any] | None,
    contact_payload: dict[str, Any],
    raw_phone: str,
    phone_normalized: str,
    event_at: str | None,
) -> tuple[dict[str, Any], bool]:
    canal_id = canal_id or _ensure_default_channel_id()
    wa_id = contact_payload.get("wa_id") or raw_phone

    res = (
        supabase.table("whatsapp_contatos")
        .select("*")
        .eq("canal_id", canal_id)
        .eq("telefone_normalizado", phone_normalized)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
    )
    if not res.data and wa_id:
        res = (
            supabase.table("whatsapp_contatos")
            .select("*")
            .eq("canal_id", canal_id)
            .eq("wa_id", wa_id)
            .is_("deleted_at", "null")
            .limit(1)
            .execute()
        )

    nome_perfil = (contact_payload.get("profile") or {}).get("name")
    payload = {
        "canal_id": canal_id,
        "cliente_id": cliente.get("id") if cliente else None,
        "nome_exibicao": nome_perfil,
        "nome_perfil": nome_perfil,
        "telefone": raw_phone,
        "telefone_normalizado": phone_normalized,
        "wa_id": wa_id,
        "status": "cliente" if cliente else "lead",
    }
    if event_at:
        payload["ultima_mensagem_em"] = event_at

    if res.data:
        contato = res.data[0]
        (
            supabase.table("whatsapp_contatos")
            .update(payload)
            .eq("id", contato["id"])
            .execute()
        )
        contato.update(payload)
        return contato, False

    created = supabase.table("whatsapp_contatos").insert(payload).execute()
    if not created.data:
        raise RuntimeError("Nao foi possivel criar o contato do WhatsApp.")
    return created.data[0], True


def _get_or_create_open_conversation(
    *,
    contato: dict[str, Any],
    cliente: dict[str, Any] | None,
    event_at: str | None,
) -> tuple[dict[str, Any], bool]:
    res = (
        supabase.table("whatsapp_conversas")
        .select("*")
        .eq("contato_id", contato["id"])
        .is_("encerrada_em", "null")
        .order("aberta_em", desc=True)
        .limit(1)
        .execute()
    )

    payload = {
        "cliente_id": cliente.get("id") if cliente else None,
        "status": "aberta",
        "origem": "inbound",
    }
    if event_at:
        payload["ultima_mensagem_em"] = event_at

    if res.data:
        conversa = res.data[0]
        (
            supabase.table("whatsapp_conversas")
            .update(payload)
            .eq("id", conversa["id"])
            .execute()
        )
        conversa.update(payload)
        return conversa, False

    created = (
        supabase.table("whatsapp_conversas")
        .insert(
            {
                "contato_id": contato["id"],
                **payload,
                "aberta_em": event_at or datetime.now(timezone.utc).isoformat(),
            }
        )
        .execute()
    )
    if not created.data:
        raise RuntimeError("Nao foi possivel abrir a conversa do WhatsApp.")
    return created.data[0], True


def _insert_incoming_message(
    *,
    conversa: dict[str, Any],
    contato: dict[str, Any],
    cliente: dict[str, Any] | None,
    message: dict[str, Any],
) -> None:
    provider_message_id = message.get("id")
    if provider_message_id:
        existing = (
            supabase.table("whatsapp_mensagens")
            .select("id")
            .eq("provider_message_id", provider_message_id)
            .limit(1)
            .execute()
        )
        if existing.data:
            return

    event_at = _parse_whatsapp_timestamp(message.get("timestamp"))
    payload = {
        "conversa_id": conversa["id"],
        "contato_id": contato["id"],
        "direcao": "entrada",
        "tipo": _map_message_type(message.get("type") or "texto"),
        "provider_message_id": provider_message_id,
        "status": "recebida",
        "texto": _extract_message_text(message),
        "midia_url": _extract_media_reference(message),
        "payload": _compact_message_payload(message),
        "payload_bruto": message,
    }
    if event_at:
        payload["criado_em"] = event_at

    supabase.table("whatsapp_mensagens").insert(payload).execute()


def _apply_status_update(status_event: dict[str, Any]) -> None:
    provider_message_id = status_event.get("id")
    if not provider_message_id:
        return

    res = (
        supabase.table("whatsapp_mensagens")
        .select("*")
        .eq("provider_message_id", provider_message_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        return

    mapped_status = _map_status(status_event.get("status"))
    timestamp_iso = _parse_whatsapp_timestamp(status_event.get("timestamp"))
    errors = status_event.get("errors") or []
    payload: dict[str, Any] = {
        "status": mapped_status,
        "erro": json.dumps(errors, ensure_ascii=False) if errors else None,
        "payload": status_event,
    }

    if mapped_status == "enviada":
        payload["enviada_em"] = timestamp_iso
    elif mapped_status == "entregue":
        payload["entregue_em"] = timestamp_iso
    elif mapped_status == "lida":
        payload["lida_em"] = timestamp_iso
    elif mapped_status == "falhou":
        payload["falhou_em"] = timestamp_iso

    (
        supabase.table("whatsapp_mensagens")
        .update(payload)
        .eq("id", res.data[0]["id"])
        .execute()
    )


def _touch_cliente_last_contact(cliente: dict[str, Any] | None, timestamp_value: Any) -> None:
    if not cliente:
        return

    timestamp_iso = _parse_whatsapp_timestamp(timestamp_value)
    if not timestamp_iso:
        return

    (
        supabase.table("clientes")
        .update({"whatsapp_ultimo_contato_em": timestamp_iso})
        .eq("id", cliente["id"])
        .execute()
    )


def _insert_webhook_event(
    *,
    canal_id: str | None,
    event_type: str,
    provider_event_id: str | None,
    wa_message_id: str | None,
    payload: dict[str, Any],
) -> str:
    res = (
        supabase.table("whatsapp_webhook_events")
        .insert(
            {
                "canal_id": canal_id,
                "event_type": event_type,
                "provider_event_id": provider_event_id,
                "wa_message_id": wa_message_id,
                "payload": payload,
                "status_processamento": "pendente",
            }
        )
        .execute()
    )
    if not res.data:
        raise RuntimeError("Nao foi possivel registrar o webhook recebido.")
    return res.data[0]["id"]


def _update_webhook_event(event_id: str, status: str, error: str | None = None) -> None:
    payload = {
        "status_processamento": status,
        "erro_processamento": error,
        "processado_em": datetime.now(timezone.utc).isoformat(),
    }
    (
        supabase.table("whatsapp_webhook_events")
        .update(payload)
        .eq("id", event_id)
        .execute()
    )


def _map_message_type(message_type: str) -> str:
    known_types = {
        "text": "texto",
        "image": "imagem",
        "audio": "audio",
        "video": "video",
        "document": "documento",
        "sticker": "sticker",
        "template": "template",
        "interactive": "interativo",
        "button": "interativo",
    }
    return known_types.get(message_type, "sistema")


def _map_status(status: str | None) -> str:
    mapping = {
        "sent": "enviada",
        "delivered": "entregue",
        "read": "lida",
        "failed": "falhou",
    }
    return mapping.get((status or "").lower(), "recebida")


def _extract_message_text(message: dict[str, Any]) -> str | None:
    message_type = message.get("type")
    if message_type == "text":
        return (message.get("text") or {}).get("body")

    if message_type == "interactive":
        return json.dumps(message.get("interactive") or {}, ensure_ascii=False)

    if message_type == "button":
        return (message.get("button") or {}).get("text")

    if message_type in {"image", "video", "document"}:
        return ((message.get(message_type) or {}).get("caption"))

    return None


def _extract_media_reference(message: dict[str, Any]) -> str | None:
    message_type = message.get("type")
    if message_type in {"image", "audio", "video", "document", "sticker"}:
        return (message.get(message_type) or {}).get("id")
    return None


def _compact_message_payload(message: dict[str, Any]) -> dict[str, Any]:
    compact = {
        "from": message.get("from"),
        "id": message.get("id"),
        "timestamp": message.get("timestamp"),
        "type": message.get("type"),
    }
    if "context" in message:
        compact["context"] = message["context"]
    if message.get("type") in message:
        compact["content"] = message.get(message.get("type"))
    return compact
