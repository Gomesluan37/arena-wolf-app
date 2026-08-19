# ARENA WOLF App

Sistema local da ARENA WOLF com interface desktop em Python/CustomTkinter, backend FastAPI, Supabase e automacoes para WhatsApp/Telegram.

O modo atual esta simplificado para operacao diaria: cadastro de clientes, saldo de horas, inicio/encerramento de uso e consulta de conta do cliente.

Por padrao o sistema usa SQLite local, sem Supabase. O banco fica em:

```text
data/arena_wolf.db
```

## Rodar o app

```powershell
.\start-arena.ps1
```

Modo recomendado para a maquina do administrador:

```text
iniciar-admin-local.bat
```

Esse arquivo abre o backend local na porta `8000` e depois abre o painel do administrador.

Modo para cada maquina cliente:

```text
iniciar-maquina-cliente.bat
```

Opcoes uteis:

```powershell
.\start-arena.ps1 -AppOnly
.\start-arena.ps1 -BackendOnly
.\run.ps1 -Check
.\run-backend.ps1 -Reload
```

## Verificacoes rapidas

```powershell
venv\Scripts\python.exe -m compileall -q app test_connection.py test_webhook.py check_tables.py import_legacy_data.py
venv\Scripts\python.exe -c "from fastapi.testclient import TestClient; from app.api.main import app; c=TestClient(app); print(c.get('/health').json())"
venv\Scripts\python.exe check_tables.py
```

## Variaveis de ambiente principais

O arquivo `.env` deve conter, no minimo:

```dotenv
DATABASE_PROVIDER=sqlite
SQLITE_DB_PATH=data/arena_wolf.db
CLIENT_AUTH_SECRET=troque-por-uma-chave-grande
ADMIN_API_URL=http://127.0.0.1:8000
CLIENT_STATION_NAME=PC 01
CLIENT_STATION_POLL_SECONDS=3
```

Supabase agora e opcional. Para voltar a usar Supabase no futuro, configure `DATABASE_PROVIDER=supabase` e preencha `SUPABASE_URL`/`SUPABASE_KEY`.

Para ativar conversao e atendimento automatizado:

```dotenv
EXTERNAL_AUTOMATIONS_ENABLED=true
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_APP_SECRET=
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
OPENAI_API_KEY=
```

Para alertas e relatorio diario no Telegram:

```dotenv
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_IDS=
TELEGRAM_ALERT_CHAT_IDS=
TELEGRAM_DAILY_REPORT_CHAT_IDS=
TELEGRAM_DAILY_REPORT_ENABLED=true
TELEGRAM_DAILY_REPORT_TIME=23:00
```

Para ativar o Wolf Lock / Modo Cliente Windows:

```dotenv
WOLF_AGENT_TOKEN=gere-um-token-grande
WOLF_ADMIN_API_TOKEN=gere-outro-token-grande
WOLF_LOCK_TEST_MACHINE=PC 01
WOLF_CLIENT_WINDOWS_USER=WOLF-CLIENTE
WOLF_ADMIN_WINDOWS_USER=WOLF-ADMIN
WOLF_SECURITY_POLICY_VERSION=1.0.0
WOLF_AGENT_POLL_SECONDS=10
```

No PC cliente, instale o agente elevado:

```powershell
.\scripts\install-wolf-agent-task.ps1 -ProjectPath "C:\ArenaWolf\arena-wolf-app"
```

Documentacao completa: `docs/wolf_lock_phase1.md`.

## Diagnostico atual

- O backend expoe `/`, `/health`, `/webhooks/whatsapp`, `/ai/whatsapp/reply-suggestion`, `/whatsapp/outbox/process` e rotas de Telegram.
- O login do cliente usa `/clientes/login` e `/clientes/me`.
- O app da maquina cliente usa `/stations/{nome}/status`.
- O webhook de WhatsApp exige assinatura quando `WHATSAPP_APP_SECRET` esta configurado.
- O schema do Supabase precisa estar atualizado com os arquivos em `schema/`.
- No SQLite, 10 PCs e 3 PS5 sao criados automaticamente no primeiro uso.
- O Wolf Lock Fase 1 cria status, fila de comandos e logs em `wolf_pc_security*`.

## Como ligar as maquinas cliente ao administrador

1. Na maquina do administrador, rode `iniciar-admin-local.bat`.
2. Descubra o IP da maquina do administrador na rede local.
3. Em cada maquina cliente, configure no `.env`:

```dotenv
ADMIN_API_URL=http://IP-DO-ADMIN:8000
CLIENT_STATION_NAME=PC 01
```

Troque `CLIENT_STATION_NAME` conforme a maquina: `PC 01`, `PC 02`, ..., `PC 10`, `PS5 1`, `PS5 2`, `PS5 3`.

4. Na maquina cliente, rode `iniciar-maquina-cliente.bat`.

Quando o administrador iniciar uma sessao naquela maquina, a tela cliente mostra o nome do cliente e o tempo restante.

## Atualizacao obrigatoria do banco

Para o login dos clientes funcionar, aplique no Supabase:

```sql
schema/migrations/06-clientes-login.sql
```

Clientes novos ja entram com login e senha. Clientes antigos devem ser editados uma vez no app para definir usuario/senha.
