# Implantacao na Arena

## Recomendacao principal

Para o seu caso, a melhor opcao agora e:

- **nao migrar para `.exe` ainda**
- rodar o app a partir de uma **pasta versionada do projeto**, com `venv/.venv`
- manter o **mesmo Supabase** para preservar todos os clientes, sessoes e historicos
- usar um **launcher de 1 clique** para abrir backend + app
- usar um **pacote de release** para futuras atualizacoes

## Por que essa e a melhor fase inicial

- Voce **nao perde clientes** se continuar apontando para o mesmo `SUPABASE_URL`.
- Atualizar fica mais simples: troca os arquivos do projeto e preserva `.env`.
- Diagnosticar problema em producao fica muito mais facil do que num `.exe` empacotado.
- O app hoje tem **desktop + backend FastAPI**, entao manter a estrutura em pasta reduz risco.

## Quando vale gerar `.exe`

Depois que esta versao estiver estavel na arena por alguns dias.

Se um dia voce empacotar, prefira:

- `PyInstaller` em **one-folder**
- nao `one-file`

Motivo:

- `one-folder` e mais facil de depurar e atualizar
- `one-file` inicia mais devagar e extrai arquivos para pasta temporaria

## Estrutura sugerida no PC da Arena

```text
C:\ArenaWolf\
  arena-wolf-app\
    .env
    app\
    docs\
    schema\
    .venv\ ou venv\
    start-arena.ps1
    start-arena.bat
```

## Passo seguro de rollout

1. Fazer backup do banco antes de trocar a versao.
2. Copiar a nova versao para outra pasta ou gerar um pacote de release.
3. Preservar o `.env` da arena.
4. Validar login, abrir sessao, encerrar sessao, Telegram e relatorio diario.
5. So depois remover a versao antiga.

## Estrategia de atualizacao recomendada

### Opcao mais segura

- manter uma pasta por versao
  - `C:\ArenaWolf\releases\2026-04-08\`
  - `C:\ArenaWolf\current\` apontando para a versao atual

### Opcao mais simples

- sobrescrever os arquivos do projeto
- **sem sobrescrever**:
  - `.env`
  - `.runtime\`
  - `venv\` ou `.venv\` se o Python e as dependencias nao mudarem

## Scripts deste projeto

- [start-arena.ps1](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/start-arena.ps1)
- [start-arena.bat](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/start-arena.bat)
- [build-release.ps1](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/build-release.ps1)

## Guias complementares

- [arena_go_live_checklist.md](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/docs/arena_go_live_checklist.md)
- [legacy_data_json_import.md](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/docs/legacy_data_json_import.md)
- [20260410_go_live_checks.sql](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/sql/20260410_go_live_checks.sql)

## O que eu recomendo para voce agora

1. Colocar essa versao em um PC da arena usando **pasta + venv**.
2. Usar o `start-arena.bat` para abrir tudo.
3. Rodar alguns dias assim.
4. So depois decidir se vale empacotar em `PyInstaller`.
