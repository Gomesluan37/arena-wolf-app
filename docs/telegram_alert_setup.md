# Alertas por Telegram

## Quando vale a pena

- Para alertas internos de operacao, o Telegram costuma ser melhor que o WhatsApp.
- O fluxo com bot e mais simples.
- Voce nao depende de template do WhatsApp para cada disparo proativo.

## Variaveis de ambiente

Adicione estas variaveis no `.env`:

```env
TELEGRAM_ALERT_NEW_RENTAL_ENABLED="true"
TELEGRAM_BOT_TOKEN=""
TELEGRAM_ALERT_CHAT_IDS="-1001234567890,123456789"
TELEGRAM_ALERT_CHAT_LABELS="Grupo Operacao,Leonardo"
TELEGRAM_ALERT_DISABLE_NOTIFICATION="false"
TELEGRAM_DAILY_REPORT_ENABLED="true"
TELEGRAM_DAILY_REPORT_TIME="23:00"
TELEGRAM_DAILY_REPORT_CHAT_IDS="-1001234567890"
TELEGRAM_DAILY_REPORT_CHAT_LABELS="Grupo Relatorios"
TELEGRAM_DAILY_REPORT_DISABLE_NOTIFICATION="true"
TELEGRAM_DAILY_REPORT_TIMEZONE="America/Sao_Paulo"
```

## O que cada campo significa

- `TELEGRAM_ALERT_NEW_RENTAL_ENABLED`: liga o alerta automatico quando uma nova sessao e aberta.
- `TELEGRAM_BOT_TOKEN`: token do bot criado no `@BotFather`.
- `TELEGRAM_ALERT_CHAT_IDS`: destinos separados por virgula.
- `TELEGRAM_ALERT_CHAT_LABELS`: rotulos opcionais na mesma ordem dos `chat_id`s.
- `TELEGRAM_ALERT_DISABLE_NOTIFICATION`: se `true`, o Telegram envia silenciosamente.

## Como criar o bot

1. Abra o Telegram e converse com `@BotFather`.
2. Rode `/newbot`.
3. Defina nome e `username` do bot.
4. Copie o token gerado para `TELEGRAM_BOT_TOKEN`.

## Como obter o chat_id

### Chat privado

1. Abra o bot no Telegram.
2. Envie `/start`.
3. No navegador, acesse:

```text
https://api.telegram.org/botSEU_TOKEN/getUpdates
```

4. Procure `message.chat.id`.

### Grupo privado

1. Crie um grupo.
2. Adicione o bot ao grupo.
3. Envie qualquer mensagem no grupo.
4. Consulte `getUpdates`.
5. Use o `message.chat.id` do grupo, normalmente no formato `-100...`.

## Como testar

Com o backend rodando:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8010/telegram/alerts/test-new-rental `
  -ContentType "application/json" `
  -Body '{"machine_name":"PC TESTE","machine_type":"PC","client_name":"Cliente Teste","hours_loaded":5}'
```

Para testar o relatorio diario manualmente:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8010/telegram/reports/send-daily `
  -ContentType "application/json" `
  -Body '{}'
```

Para enviar o relatorio de uma data especifica:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8010/telegram/reports/send-daily `
  -ContentType "application/json" `
  -Body '{"reference_date":"2026-04-08"}'
```

## Comportamento no app

- Sempre que uma nova sessao for aberta em `iniciar_sessao()`, o app tenta enviar o alerta do Telegram.
- Se o Telegram falhar, a sessao continua sendo aberta normalmente.
- O erro aparece apenas como aviso no terminal.
- O alerta inclui maquina, cliente, saldo inicial da sessao, valor correspondente e previsao de termino usando o `PRECO_HORA` do sistema.
- Quando `TELEGRAM_DAILY_REPORT_ENABLED=true`, o backend tenta enviar automaticamente um relatorio diario no horario de `TELEGRAM_DAILY_REPORT_TIME`.
- O backend guarda o ultimo envio automatico em `.runtime/telegram_daily_report_state.json` para evitar duplicidade no mesmo dia.
