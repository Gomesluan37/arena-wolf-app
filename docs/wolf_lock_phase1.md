# Wolf Lock - Fase 1

Modulo de seguranca Windows para PCs clientes da Arena Wolf.

## Escopo implementado

- Modo Cliente e Modo Manutencao via fila de comandos no backend.
- Wolf Agent local com polling no backend.
- Backup local dos valores de Registry antes da primeira alteracao.
- Rollback para Modo Manutencao.
- Bloqueio de Task Manager, CMD, PowerShell, Windows Terminal, Regedit, MMC, Configuracoes, Painel de Controle, Win+R, configuracoes de rede e USB Mass Storage.
- Status no painel em `Seguranca Windows`.
- Logs em `wolf_pc_security_logs`.
- Rollout inicial limitado por `WOLF_LOCK_TEST_MACHINE`, padrao `PC 01`.

## Variaveis de ambiente

```dotenv
ADMIN_API_URL=http://IP-DO-ADMIN:8000
CLIENT_STATION_NAME=PC 01
WOLF_AGENT_TOKEN=gere-um-token-grande
WOLF_ADMIN_API_TOKEN=gere-outro-token-grande
WOLF_LOCK_TEST_MACHINE=PC 01
WOLF_CLIENT_WINDOWS_USER=WOLF-CLIENTE
WOLF_ADMIN_WINDOWS_USER=WOLF-ADMIN
WOLF_SECURITY_POLICY_VERSION=1.0.0
WOLF_AGENT_POLL_SECONDS=10
```

Use o mesmo `WOLF_AGENT_TOKEN` no backend administrador e no PC cliente.
Use `WOLF_ADMIN_API_TOKEN` somente para chamadas HTTP administrativas; o painel desktop usa o servico interno.

## Banco

Para Supabase, aplique:

```sql
schema/09-wolf-lock-security.sql
```

SQLite cria as tabelas automaticamente ao iniciar.

## Instalar agente no PC01

Abra PowerShell como administrador no PC cliente:

```powershell
.\scripts\install-wolf-agent-task.ps1 -ProjectPath "C:\ArenaWolf\arena-wolf-app"
```

Isso cria a tarefa agendada `ArenaWolfWolfAgent`, executando como `SYSTEM` no logon e no boot.

## Testar manualmente

Diagnostico local:

```powershell
venv\Scripts\python.exe -m app.wolf_agent.agent --command GET_SECURITY_STATUS
```

Aplicar Modo Cliente localmente:

```powershell
venv\Scripts\python.exe -m app.wolf_agent.agent --command CLIENT_MODE
```

Rollback / Manutencao:

```powershell
venv\Scripts\python.exe -m app.wolf_agent.agent --command MAINTENANCE_MODE
```

Executar polling uma vez:

```powershell
venv\Scripts\python.exe -m app.wolf_agent.agent --once
```

## Ativar pelo painel

1. Inicie o backend administrador.
2. Abra o painel Arena Wolf com usuario admin.
3. Clique em `Seguranca Windows`.
4. No `PC 01`, use `Cliente`, `Manut.`, `Reaplicar`, `USB ON/OFF`, `Explorer` ou `Reiniciar`.

## Riscos

- `USBSTOR Start=4` bloqueia armazenamento USB no computador inteiro ate rollback ou `USB ON`.
- Politicas HKCU precisam que a hive do usuario `WOLF-CLIENTE` esteja carregada. O caminho recomendado e instalar o agente e fazer login pelo menos uma vez no usuario cliente.
- O backend rejeita heartbeat/comandos do agente se `WOLF_AGENT_TOKEN` nao estiver configurado.
- Nao avance para AppLocker/Application Control antes de validar a Fase 1 no `PC 01`.
