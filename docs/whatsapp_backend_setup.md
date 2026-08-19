# WhatsApp Backend

## Variaveis de ambiente

Adicione estas variaveis no arquivo `.env`:

```env
WHATSAPP_VERIFY_TOKEN="defina-um-token-seguro"
WHATSAPP_APP_SECRET=""
WHATSAPP_ACCESS_TOKEN=""
WHATSAPP_PHONE_NUMBER_ID=""
WHATSAPP_GRAPH_API_VERSION="v23.0"
WHATSAPP_ALERT_NEW_RENTAL_ENABLED="false"
WHATSAPP_ALERT_ADMIN_NUMBERS="5511999999999,5511888888888"
WHATSAPP_ALERT_ADMIN_LABELS="Leonardo,Socio"
WHATSAPP_ALERT_NEW_RENTAL_TEMPLATE_NAME=""
WHATSAPP_ALERT_TEMPLATE_LANGUAGE="pt_BR"
BACKEND_HOST="0.0.0.0"
BACKEND_PORT="8000"
OPENAI_API_KEY=""
OPENAI_MODEL="gpt-5.4"
OPENAI_REASONING_EFFORT="low"
OPENAI_TIMEOUT_SECONDS="45"
OPENAI_MAX_OUTPUT_TOKENS="180"
TELEGRAM_ALERT_NEW_RENTAL_ENABLED="false"
TELEGRAM_BOT_TOKEN=""
TELEGRAM_ALERT_CHAT_IDS=""
TELEGRAM_ALERT_CHAT_LABELS=""
TELEGRAM_ALERT_DISABLE_NOTIFICATION="false"
TELEGRAM_DAILY_REPORT_ENABLED="false"
TELEGRAM_DAILY_REPORT_TIME="23:00"
TELEGRAM_DAILY_REPORT_CHAT_IDS=""
TELEGRAM_DAILY_REPORT_CHAT_LABELS=""
TELEGRAM_DAILY_REPORT_DISABLE_NOTIFICATION="true"
TELEGRAM_DAILY_REPORT_TIMEZONE="America/Sao_Paulo"
```

## Como subir

PowerShell:

```powershell
.\run-backend.ps1
```

PowerShell com reload:

```powershell
.\run-backend.ps1 -Reload
```

Batch:

```bat
start-backend.bat
```

## Endpoints

- `GET /health`
- `GET /webhooks/whatsapp`
- `POST /webhooks/whatsapp`
- `POST /ai/whatsapp/reply-suggestion`
- `POST /whatsapp/outbox/process`
- `POST /telegram/alerts/test-new-rental`
- `POST /telegram/reports/send-daily`

## O que o backend faz

- valida o token do webhook do Meta
- valida a assinatura `X-Hub-Signature-256` se `WHATSAPP_APP_SECRET` estiver configurado
- registra eventos brutos em `whatsapp_webhook_events`
- cria/atualiza canal, contato e conversa
- grava mensagens recebidas em `whatsapp_mensagens`
- atualiza status de entrega/leitura quando os webhooks de status chegarem
- gera sugestao de resposta via OpenAI usando o prompt do atendente humano
- pode enfileirar a sugestao no `whatsapp_outbox` para envio posterior
- pode enfileirar alertas de nova locacao para numeros administrativos
- pode processar o `whatsapp_outbox` e enviar mensagens para a Meta Cloud API
- pode enviar alertas de nova locacao via Telegram

## Alertas de nova locacao

- Quando `WHATSAPP_ALERT_NEW_RENTAL_ENABLED=true`, cada nova sessao aberta no app enfileira um alerta para os numeros em `WHATSAPP_ALERT_ADMIN_NUMBERS`.
- Se `WHATSAPP_ALERT_NEW_RENTAL_TEMPLATE_NAME` estiver vazio, o sistema tenta enviar texto livre.
- Para disparos proativos mais confiaveis no WhatsApp Business, prefira template aprovado, especialmente fora da janela de 24 horas.

Exemplo para processar manualmente a fila:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/whatsapp/outbox/process `
  -ContentType "application/json" `
  -Body '{"limit":10}'
```

## Prompt do atendente

O prompt-base do atendente humano da ARENA WOLF esta salvo em:

- `app/prompts/arena_wolf_whatsapp_system_prompt.txt`

O helper para carregar esse prompt no codigo esta em:

- `app/services/assistant_profile_service.py`

## Gerar sugestao de resposta

Exemplo:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8010/ai/whatsapp/reply-suggestion `
  -ContentType "application/json" `
  -Body '{"conversa_id":"SEU-ID-AQUI","queue_for_send":false}'
```

## Telegram

O setup completo do Telegram esta em:

- `docs/telegram_alert_setup.md`
