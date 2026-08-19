from __future__ import annotations

import asyncio
import json
from contextlib import suppress

from fastapi import FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel

from app.database import automacoes_externas_habilitadas
from app.services.cliente_auth_service import login_cliente, validar_token_cliente
from app.services.schema_compat import utc_now_iso
from app.services.sessao_service import listar_maquinas, obter_status_maquina
from app.services.telegram_alert_service import (
    enviar_alerta_nova_locacao_telegram,
    obter_config_alertas_telegram,
)
from app.services.telegram_report_service import (
    enviar_relatorio_diario_telegram,
    obter_config_relatorio_diario_telegram,
    processar_agendamento_relatorio_diario_telegram,
)
from app.services.whatsapp_service import (
    get_whatsapp_settings,
    process_webhook_payload,
    validate_webhook_signature,
    verify_webhook_subscription,
)
from app.services.whatsapp_outbox_service import processar_whatsapp_outbox
from app.services.whatsapp_ai_service import gerar_sugestao_resposta_whatsapp, get_openai_settings
from app.services.wolf_lock_service import (
    enfileirar_comando_seguranca,
    listar_status_seguranca,
    obter_proximo_comando_agente,
    registrar_heartbeat_agente,
    registrar_resultado_comando_agente,
    validar_admin_api_token,
    validar_agent_token,
)

app = FastAPI(
    title="Arena Wolf WhatsApp Backend",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)


class ReplySuggestionRequest(BaseModel):
    conversa_id: str
    queue_for_send: bool = False


class OutboxProcessRequest(BaseModel):
    limit: int = 10


class ClientLoginRequest(BaseModel):
    usuario: str
    senha: str


class TelegramNewRentalAlertRequest(BaseModel):
    machine_name: str = "PC TESTE"
    machine_type: str = "PC"
    client_name: str = "Cliente Teste"
    hours_loaded: float | None = 5.0
    started_at: str | None = None


class TelegramDailyReportRequest(BaseModel):
    reference_date: str | None = None


class WolfLockCommandRequest(BaseModel):
    command: str
    requested_by: str = "Sistema"
    force: bool = False
    payload: dict[str, object] | None = None


class WolfAgentComputerRequest(BaseModel):
    computer_name: str


class WolfAgentCommandResultRequest(BaseModel):
    computer_name: str
    command_id: str
    status: str
    result: dict[str, object] | None = None
    error: str | None = None


telegram_scheduler_task: asyncio.Task | None = None


@app.get("/", response_class=JSONResponse)
async def root() -> dict[str, str]:
    return {"service": "arena-wolf-whatsapp-backend", "status": "online"}


@app.get("/health", response_class=JSONResponse)
async def healthcheck() -> dict[str, str]:
    whatsapp_settings = get_whatsapp_settings()
    openai_settings = get_openai_settings()
    telegram_config = obter_config_alertas_telegram()
    telegram_report_config = obter_config_relatorio_diario_telegram()
    return {
        "status": "ok",
        "verify_token_configured": "yes" if whatsapp_settings.verify_token else "no",
        "app_secret_configured": "yes" if whatsapp_settings.app_secret else "no",
        "whatsapp_access_token_configured": "yes" if whatsapp_settings.access_token else "no",
        "whatsapp_phone_number_id_configured": "yes" if whatsapp_settings.phone_number_id else "no",
        "openai_configured": "yes" if openai_settings.api_key else "no",
        "telegram_bot_configured": "yes" if telegram_config.bot_token else "no",
        "telegram_recipients_configured": "yes" if telegram_config.recipients else "no",
        "telegram_daily_report_enabled": "yes" if telegram_report_config.enabled else "no",
        "telegram_daily_report_time": telegram_report_config.schedule_time,
    }


@app.get("/stations", response_class=JSONResponse)
async def stations() -> dict[str, object]:
    maquinas = listar_maquinas().data or []
    return {
        "status": "ok",
        "stations": [
            {
                "id": maquina.get("id"),
                "nome": maquina.get("nome"),
                "tipo": maquina.get("tipo"),
                "status": maquina.get("status"),
            }
            for maquina in maquinas
        ],
    }


@app.get("/stations/{machine_name}/status", response_class=JSONResponse)
async def station_status(machine_name: str) -> dict[str, object]:
    try:
        result = obter_status_maquina(maquina_nome=machine_name)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao consultar maquina: {exc}",
        ) from exc
    return {"status": "ok", **result}


@app.get("/wolf-lock/security", response_class=JSONResponse)
async def wolf_lock_security_status() -> dict[str, object]:
    try:
        return {"status": "ok", "items": listar_status_seguranca()}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao listar seguranca Windows: {exc}",
        ) from exc


@app.post("/wolf-lock/security/{computer_name}/commands", response_class=JSONResponse)
async def wolf_lock_queue_command(
    computer_name: str,
    payload: WolfLockCommandRequest,
    x_wolf_admin_token: str | None = Header(default=None),
) -> dict[str, object]:
    try:
        validar_admin_api_token(x_wolf_admin_token)
        command = enfileirar_comando_seguranca(
            computer_name,
            payload.command,
            requested_by=payload.requested_by,
            payload=payload.payload,
            force=payload.force,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao enfileirar comando Wolf Lock: {exc}",
        ) from exc
    return {"status": "ok", "command": command}


@app.post("/wolf-lock/agent/heartbeat", response_class=JSONResponse)
async def wolf_lock_agent_heartbeat(
    payload: dict[str, object],
    x_wolf_agent_token: str | None = Header(default=None),
) -> dict[str, object]:
    try:
        validar_agent_token(x_wolf_agent_token)
        row = registrar_heartbeat_agente(payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha no heartbeat Wolf Agent: {exc}",
        ) from exc
    return {"status": "ok", "security": row}


@app.post("/wolf-lock/agent/next-command", response_class=JSONResponse)
async def wolf_lock_agent_next_command(
    payload: WolfAgentComputerRequest,
    x_wolf_agent_token: str | None = Header(default=None),
) -> dict[str, object]:
    try:
        validar_agent_token(x_wolf_agent_token)
        command = obter_proximo_comando_agente(payload.computer_name)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao obter comando Wolf Agent: {exc}",
        ) from exc
    return {"status": "ok", "command": command}


@app.post("/wolf-lock/agent/command-result", response_class=JSONResponse)
async def wolf_lock_agent_command_result(
    payload: WolfAgentCommandResultRequest,
    x_wolf_agent_token: str | None = Header(default=None),
) -> dict[str, object]:
    try:
        validar_agent_token(x_wolf_agent_token)
        command = registrar_resultado_comando_agente(
            computer_name=payload.computer_name,
            command_id=payload.command_id,
            status=payload.status,
            result=payload.result,
            error=payload.error,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao registrar resultado Wolf Agent: {exc}",
        ) from exc
    return {"status": "ok", "command": command}


@app.get("/webhooks/whatsapp", response_class=PlainTextResponse)
async def verify_whatsapp_webhook(request: Request) -> str:
    mode = request.query_params.get("hub.mode")
    verify_token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    try:
        response = verify_webhook_subscription(mode, verify_token, challenge)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    if not response:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Falha na verificacao do webhook.")

    return response


@app.post("/webhooks/whatsapp", response_class=JSONResponse)
async def receive_whatsapp_webhook(request: Request) -> dict[str, object]:
    raw_body = await request.body()
    signature = request.headers.get("x-hub-signature-256")

    if not validate_webhook_signature(raw_body, signature):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assinatura do webhook invalida.")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payload JSON invalido.") from exc

    try:
        summary = process_webhook_payload(payload)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao processar webhook: {exc}",
        ) from exc

    return {"status": "ok", "summary": summary}


@app.post("/clientes/login", response_class=JSONResponse)
async def client_login(payload: ClientLoginRequest) -> dict[str, object]:
    try:
        result = login_cliente(payload.usuario, payload.senha)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not result:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario ou senha invalidos.")

    return {"status": "ok", **result}


@app.get("/clientes/me", response_class=JSONResponse)
async def client_account(authorization: str | None = Header(default=None)) -> dict[str, object]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token de cliente obrigatorio.")

    token = authorization.split(" ", 1)[1].strip()
    try:
        cliente = validar_token_cliente(token)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    return {"status": "ok", "cliente": cliente}


@app.post("/ai/whatsapp/reply-suggestion", response_class=JSONResponse)
async def generate_whatsapp_reply_suggestion(payload: ReplySuggestionRequest) -> dict[str, object]:
    try:
        result = gerar_sugestao_resposta_whatsapp(
            payload.conversa_id,
            queue_for_send=payload.queue_for_send,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao gerar sugestao: {exc}",
        ) from exc

    return {"status": "ok", "result": result}


@app.post("/whatsapp/outbox/process", response_class=JSONResponse)
async def process_whatsapp_outbox(payload: OutboxProcessRequest) -> dict[str, object]:
    try:
        result = processar_whatsapp_outbox(limit=max(1, min(payload.limit, 50)))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao processar outbox: {exc}",
        ) from exc

    return {"status": "ok", "result": result}


@app.post("/telegram/alerts/test-new-rental", response_class=JSONResponse)
async def test_telegram_new_rental_alert(payload: TelegramNewRentalAlertRequest) -> dict[str, object]:
    try:
        result = enviar_alerta_nova_locacao_telegram(
            maquina_nome=payload.machine_name,
            maquina_tipo=payload.machine_type,
            cliente_nome=payload.client_name,
            saldo_horas_inicial=payload.hours_loaded,
            inicio_iso=payload.started_at or utc_now_iso(),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao enviar alerta de Telegram: {exc}",
        ) from exc

    return {"status": "ok", "result": result}


@app.post("/telegram/reports/send-daily", response_class=JSONResponse)
async def send_daily_telegram_report(payload: TelegramDailyReportRequest) -> dict[str, object]:
    try:
        result = enviar_relatorio_diario_telegram(reference_date=payload.reference_date)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Falha ao enviar relatorio diario de Telegram: {exc}",
        ) from exc

    return {"status": "ok", "result": result}


@app.on_event("startup")
async def startup_telegram_scheduler() -> None:
    global telegram_scheduler_task
    if not automacoes_externas_habilitadas():
        return
    if telegram_scheduler_task and not telegram_scheduler_task.done():
        return
    telegram_scheduler_task = asyncio.create_task(_telegram_scheduler_loop())


@app.on_event("shutdown")
async def shutdown_telegram_scheduler() -> None:
    global telegram_scheduler_task
    if not telegram_scheduler_task:
        return
    telegram_scheduler_task.cancel()
    with suppress(asyncio.CancelledError):
        await telegram_scheduler_task
    telegram_scheduler_task = None


async def _telegram_scheduler_loop() -> None:
    while True:
        try:
            result = processar_agendamento_relatorio_diario_telegram()
            if result.get("sent", 0):
                print(
                    f"Relatorio diario do Telegram enviado para {result.get('sent', 0)} destino(s) "
                    f"em {result.get('reference_date', 'data-desconhecida')}."
                )
            elif result.get("failed", 0):
                print(
                    f"Aviso: houve falha no relatorio diario do Telegram: "
                    f"{result.get('failed', 0)} destino(s) com erro."
                )
        except Exception as exc:
            print(f"Aviso: falha no agendador do relatorio diario do Telegram: {exc}")
        await asyncio.sleep(60)
