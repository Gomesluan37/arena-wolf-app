from __future__ import annotations

from typing import Any

import httpx

from app.database import supabase
from app.services.schema_compat import utc_now_iso
from app.services.whatsapp_service import ensure_whatsapp_tables_ready, get_whatsapp_settings


def processar_whatsapp_outbox(limit: int = 20) -> dict[str, Any]:
    ensure_whatsapp_tables_ready()
    settings = get_whatsapp_settings()
    if not settings.access_token:
        raise RuntimeError("WHATSAPP_ACCESS_TOKEN nao esta configurado no .env.")
    if not settings.phone_number_id:
        raise RuntimeError("WHATSAPP_PHONE_NUMBER_ID nao esta configurado no .env.")

    now_iso = utc_now_iso()
    fetched = (
        supabase.table("whatsapp_outbox")
        .select("*")
        .lte("enviar_apos", now_iso)
        .order("enviar_apos")
        .limit(max(limit * 3, limit))
        .execute()
    )
    pendentes = [
        item for item in (fetched.data or [])
        if item.get("status") in {"pendente", "processando"}
    ][:limit]

    enviados = 0
    falhos = 0
    itens: list[dict[str, Any]] = []

    for item in pendentes:
        try:
            resultado = _processar_item_outbox(item, settings=settings)
            enviados += 1
            itens.append({"id": item["id"], "status": "enviada", "provider_message_id": resultado})
        except Exception as exc:
            falhos += 1
            _marcar_falha_outbox(item, str(exc))
            itens.append({"id": item["id"], "status": "falhou", "erro": str(exc)})

    return {
        "fetched": len(fetched.data or []),
        "processed": len(pendentes),
        "sent": enviados,
        "failed": falhos,
        "items": itens,
    }


def _processar_item_outbox(item: dict[str, Any], *, settings) -> str | None:
    tentativas = int(item.get("tentativas") or 0) + 1
    (
        supabase.table("whatsapp_outbox")
        .update({"status": "processando", "tentativas": tentativas, "ultimo_erro": None})
        .eq("id", item["id"])
        .execute()
    )

    url = f"https://graph.facebook.com/{settings.graph_api_version}/{settings.phone_number_id}/messages"
    request_payload = _montar_payload_meta(item)
    headers = {
        "Authorization": f"Bearer {settings.access_token}",
        "Content-Type": "application/json",
    }

    with httpx.Client(timeout=30.0) as client:
        response = client.post(url, headers=headers, json=request_payload)

    if response.status_code >= 400:
        raise RuntimeError(f"Meta Cloud API respondeu {response.status_code}: {response.text}")

    response_data = response.json()
    provider_message_id = None
    messages = response_data.get("messages") or []
    if messages:
        provider_message_id = messages[0].get("id")

    now_iso = utc_now_iso()
    (
        supabase.table("whatsapp_outbox")
        .update(
            {
                "status": "enviada",
                "processada_em": now_iso,
                "provider_message_id": provider_message_id,
                "ultimo_erro": None,
            }
        )
        .eq("id", item["id"])
        .execute()
    )

    _registrar_mensagem_saida(item, provider_message_id=provider_message_id, payload_bruto=response_data, enviada_em=now_iso)
    return provider_message_id


def _montar_payload_meta(item: dict[str, Any]) -> dict[str, Any]:
    tipo = (item.get("tipo") or "texto").strip().lower()
    destino = item.get("destino_normalizado") or item.get("destino")
    payload = item.get("payload") or {}

    if not destino:
        raise RuntimeError("Item de outbox sem destino.")

    if tipo == "texto":
        texto = (item.get("texto") or "").strip()
        if not texto:
            raise RuntimeError("Item de outbox do tipo texto sem conteudo.")
        return {
            "messaging_product": "whatsapp",
            "to": destino,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": texto,
            },
        }

    if tipo == "template":
        template_name = (item.get("template_nome") or "").strip()
        if not template_name:
            raise RuntimeError("Item de outbox do tipo template sem template_nome.")

        template = {
            "name": template_name,
            "language": {"code": payload.get("template_language_code") or "pt_BR"},
        }
        components = payload.get("template_components") or []
        if components:
            template["components"] = components

        return {
            "messaging_product": "whatsapp",
            "to": destino,
            "type": "template",
            "template": template,
        }

    raise RuntimeError(f"Tipo de outbox ainda nao suportado: {tipo}")


def _registrar_mensagem_saida(
    item: dict[str, Any],
    *,
    provider_message_id: str | None,
    payload_bruto: dict[str, Any],
    enviada_em: str,
) -> None:
    conversa_id = item.get("conversa_id")
    contato_id = item.get("contato_id")
    if not conversa_id or not contato_id:
        return

    existing = None
    if provider_message_id:
        check = (
            supabase.table("whatsapp_mensagens")
            .select("id")
            .eq("provider_message_id", provider_message_id)
            .limit(1)
            .execute()
        )
        if check.data:
            existing = check.data[0]["id"]

    payload = {
        "conversa_id": conversa_id,
        "contato_id": contato_id,
        "direcao": "saida",
        "tipo": item.get("tipo") or "texto",
        "provider_message_id": provider_message_id,
        "status": "enviada",
        "texto": item.get("texto"),
        "template_nome": item.get("template_nome"),
        "payload": item.get("payload") or {},
        "payload_bruto": payload_bruto,
        "enviada_em": enviada_em,
    }

    if existing:
        (
            supabase.table("whatsapp_mensagens")
            .update(payload)
            .eq("id", existing)
            .execute()
        )
        return

    supabase.table("whatsapp_mensagens").insert(payload).execute()


def _marcar_falha_outbox(item: dict[str, Any], erro: str) -> None:
    (
        supabase.table("whatsapp_outbox")
        .update(
            {
                "status": "falhou",
                "processada_em": utc_now_iso(),
                "ultimo_erro": erro,
                "tentativas": int(item.get("tentativas") or 0) + 1,
            }
        )
        .eq("id", item["id"])
        .execute()
    )
