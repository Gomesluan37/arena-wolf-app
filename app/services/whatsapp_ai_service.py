from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

from app.database import supabase
from app.services.assistant_profile_service import carregar_prompt_atendente_whatsapp
from app.services.whatsapp_service import ensure_whatsapp_tables_ready


@dataclass(frozen=True)
class OpenAISettings:
    api_key: str | None
    model: str
    timeout_seconds: float
    max_output_tokens: int
    reasoning_effort: str


def get_openai_settings() -> OpenAISettings:
    import os

    timeout_raw = (os.getenv("OPENAI_TIMEOUT_SECONDS") or "45").strip()
    max_tokens_raw = (os.getenv("OPENAI_MAX_OUTPUT_TOKENS") or "180").strip()

    try:
        timeout_seconds = float(timeout_raw)
    except ValueError:
        timeout_seconds = 45.0

    try:
        max_output_tokens = int(max_tokens_raw)
    except ValueError:
        max_output_tokens = 180

    return OpenAISettings(
        api_key=(os.getenv("OPENAI_API_KEY") or "").strip() or None,
        model=(os.getenv("OPENAI_MODEL") or "gpt-5.4").strip(),
        timeout_seconds=timeout_seconds,
        max_output_tokens=max_output_tokens,
        reasoning_effort=(os.getenv("OPENAI_REASONING_EFFORT") or "low").strip(),
    )


def gerar_sugestao_resposta_whatsapp(conversa_id: str, *, queue_for_send: bool = False) -> dict[str, Any]:
    ensure_whatsapp_tables_ready()
    settings = get_openai_settings()
    if not settings.api_key:
        raise RuntimeError("OPENAI_API_KEY nao esta configurado no .env.")

    conversa = _buscar_conversa(conversa_id)
    contato = _buscar_contato(conversa["contato_id"])
    cliente = _buscar_cliente(conversa.get("cliente_id"))
    mensagens = _buscar_mensagens_conversa(conversa_id)

    if not mensagens:
        raise ValueError("A conversa ainda nao possui mensagens para gerar resposta.")

    prompt = carregar_prompt_atendente_whatsapp()
    input_text = _montar_input_modelo(conversa=conversa, contato=contato, cliente=cliente, mensagens=mensagens)
    resposta = _chamar_openai(prompt=prompt, input_text=input_text, settings=settings)

    if not resposta:
        raise RuntimeError("A IA nao retornou texto de resposta.")

    outbox_id = None
    if queue_for_send:
        outbox_id = _enfileirar_resposta(
            conversa=conversa,
            contato=contato,
            cliente=cliente,
            texto=resposta,
            model=settings.model,
        )

    return {
        "conversa_id": conversa_id,
        "sugestao": resposta,
        "queue_for_send": queue_for_send,
        "outbox_id": outbox_id,
        "model": settings.model,
    }


def _buscar_conversa(conversa_id: str) -> dict[str, Any]:
    res = (
        supabase.table("whatsapp_conversas")
        .select("*")
        .eq("id", conversa_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise ValueError("Conversa nao encontrada.")
    return res.data[0]


def _buscar_contato(contato_id: str) -> dict[str, Any]:
    res = (
        supabase.table("whatsapp_contatos")
        .select("*")
        .eq("id", contato_id)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
    )
    if not res.data:
        raise ValueError("Contato do WhatsApp nao encontrado.")
    return res.data[0]


def _buscar_cliente(cliente_id: str | None) -> dict[str, Any] | None:
    if not cliente_id:
        return None

    res = (
        supabase.table("clientes")
        .select("*")
        .eq("id", cliente_id)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
    )
    if not res.data:
        return None
    return res.data[0]


def _buscar_mensagens_conversa(conversa_id: str) -> list[dict[str, Any]]:
    res = (
        supabase.table("whatsapp_mensagens")
        .select("*")
        .eq("conversa_id", conversa_id)
        .order("criado_em")
        .execute()
    )
    return (res.data or [])[-20:]


def _montar_input_modelo(
    *,
    conversa: dict[str, Any],
    contato: dict[str, Any],
    cliente: dict[str, Any] | None,
    mensagens: list[dict[str, Any]],
) -> str:
    linhas = [
        "Voce vai responder um cliente da ARENA WOLF no WhatsApp.",
        "Sua tarefa e produzir apenas a proxima mensagem da ARENA WOLF.",
        "Nao explique o que voce fez. Nao use aspas. Nao escreva observacoes fora da resposta.",
        "Se faltar informacao, faca uma pergunta curta e natural.",
        "Se o cliente estiver pronto para fechar, conduza para reserva ou PIX.",
        "",
        f"Data/hora UTC atual: {datetime.now(timezone.utc).isoformat()}",
        f"Conversa ID: {conversa.get('id')}",
        f"Status da conversa: {conversa.get('status')}",
        f"Contato WhatsApp: {contato.get('telefone_normalizado')}",
        f"Nome do contato: {contato.get('nome_perfil') or contato.get('nome_exibicao') or 'Nao informado'}",
    ]

    if cliente:
        linhas.extend(
            [
                "Cliente cadastrado: sim",
                f"Nome no cadastro: {cliente.get('nome') or 'Nao informado'}",
                f"Telefone no cadastro: {cliente.get('telefone') or 'Nao informado'}",
                f"Email no cadastro: {cliente.get('email') or 'Nao informado'}",
            ]
        )
    else:
        linhas.append("Cliente cadastrado: nao")

    linhas.extend(["", "Historico recente da conversa:"])

    for mensagem in mensagens:
        papel = "Cliente" if mensagem.get("direcao") == "entrada" else "Arena Wolf"
        texto = (mensagem.get("texto") or "").strip()
        if not texto:
            texto = f"[{mensagem.get('tipo') or 'mensagem sem texto'}]"
        linhas.append(f"{papel}: {texto}")

    linhas.extend(
        [
            "",
            "Agora escreva somente a proxima resposta da Arena Wolf.",
            "Ela deve ser curta, natural, humana e pronta para envio no WhatsApp.",
        ]
    )
    return "\n".join(linhas)


def _chamar_openai(*, prompt: str, input_text: str, settings: OpenAISettings) -> str:
    request_id = str(uuid.uuid4())
    payload = {
        "model": settings.model,
        "instructions": prompt,
        "input": input_text,
        "max_output_tokens": settings.max_output_tokens,
        "reasoning": {"effort": settings.reasoning_effort},
        "metadata": {
            "app": "arena-wolf-whatsapp-backend",
            "feature": "reply-suggestion",
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.api_key}",
        "Content-Type": "application/json",
        "X-Client-Request-Id": request_id,
    }

    with httpx.Client(timeout=settings.timeout_seconds) as client:
        response = client.post("https://api.openai.com/v1/responses", headers=headers, json=payload)

    if response.status_code >= 400:
        raise RuntimeError(f"Falha ao gerar resposta na OpenAI: {response.status_code} {response.text}")

    text = _extrair_texto_resposta(response.json())
    if not text:
        raise RuntimeError("A resposta da OpenAI veio sem texto utilizavel.")
    return _limpar_resposta_modelo(text)


def _extrair_texto_resposta(response_data: dict[str, Any]) -> str:
    textos: list[str] = []
    for item in response_data.get("output") or []:
        for content in item.get("content") or []:
            text_value = content.get("text")
            if isinstance(text_value, str) and text_value.strip():
                textos.append(text_value.strip())
    return "\n".join(textos).strip()


def _limpar_resposta_modelo(texto: str) -> str:
    linhas = [linha.strip() for linha in texto.strip().splitlines() if linha.strip()]
    resposta = "\n".join(linhas).strip()
    if resposta.startswith('"') and resposta.endswith('"') and len(resposta) >= 2:
        resposta = resposta[1:-1].strip()
    return resposta


def _enfileirar_resposta(
    *,
    conversa: dict[str, Any],
    contato: dict[str, Any],
    cliente: dict[str, Any] | None,
    texto: str,
    model: str,
) -> str:
    payload = {
        "conversa_id": conversa["id"],
        "contato_id": contato["id"],
        "tipo": "texto",
        "destino": contato.get("telefone") or contato.get("telefone_normalizado"),
        "destino_normalizado": contato.get("telefone_normalizado"),
        "texto": texto,
        "payload": {
            "source": "openai_reply_suggestion",
            "model": model,
            "cliente_id": cliente.get("id") if cliente else None,
        },
        "idempotency_key": f"openai-reply:{conversa['id']}:{uuid.uuid4()}",
        "status": "pendente",
    }
    res = supabase.table("whatsapp_outbox").insert(payload).execute()
    if not res.data:
        raise RuntimeError("Nao foi possivel enfileirar a sugestao de resposta.")
    return res.data[0]["id"]
