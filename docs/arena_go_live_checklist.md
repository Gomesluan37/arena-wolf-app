# Checklist de Virada na Arena

Checklist pratica para colocar a versao nova em operacao na arena sem perder os dados do app antigo.

## 1. Antes de mexer em qualquer coisa

- Confirmar que o app antigo continua abrindo normalmente.
- Copiar a pasta completa do app antigo para um local de backup.
- Copiar o arquivo legado principal:
  - `C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\backup\data.json`
- Confirmar que o Supabase novo esta acessivel.
- Garantir que o `.env` da versao nova esta preenchido com:
  - `SUPABASE_URL`
  - `SUPABASE_KEY`
  - Telegram configurado
  - demais segredos necessarios

## 2. Backup do ambiente novo

- Fazer export do banco no Supabase antes da importacao.
- Anotar a contagem atual de clientes no banco:

```sql
select count(*)
from public.clientes
where deleted_at is null;
```

## 3. Validacao local antes da virada

- Abrir o backend novo.
- Abrir o app novo.
- Testar login.
- Testar abertura de sessao.
- Testar encerramento de sessao.
- Confirmar cronometro das maquinas.
- Confirmar alerta de Telegram de nova locacao.

## 4. Importacao segura dos clientes legados

- Rodar primeiro o modo `clients` em dry-run:

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\backup\data.json" `
  --mode clients
```

- Se o resultado estiver coerente, aplicar:

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\backup\data.json" `
  --mode clients `
  --apply
```

## 5. Importacao segura do historico

- Rodar primeiro o modo `full` em dry-run:

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\backup\data.json" `
  --mode full
```

- Se o resultado estiver coerente, aplicar:

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\backup\data.json" `
  --mode full `
  --apply
```

## 6. Conferencia no Supabase

- Rodar o arquivo [20260410_go_live_checks.sql](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/sql/20260410_go_live_checks.sql).
- Revisar principalmente:
  - total de clientes
  - clientes sem telefone
  - sessoes importadas de `data.json`
  - movimentacoes financeiras importadas
  - estado atual das maquinas

## 7. Smoke test final na arena

- Criar um cliente novo.
- Abrir uma sessao nova.
- Encerrar a sessao.
- Fazer uma recarga.
- Confirmar o reflexo no dashboard.
- Confirmar o alerta no Telegram.
- Confirmar que o backend segue respondendo em `/health`.

## 8. O que manter por seguranca

- Nao apagar o app antigo no primeiro dia.
- Guardar a copia do `data.json` legado.
- Manter o `.env` e a pasta `.runtime` da versao nova preservados.
- Se possivel, manter uma pasta separada por release.

## 9. Rollback rapido

Se algo sair errado no dia:

- parar a versao nova
- voltar a usar o app antigo
- nao apagar os backups
- revisar o banco novo antes de tentar novamente

## 10. Criterio de virada concluida

Considere a virada bem-sucedida quando:

- login funciona
- clientes aparecem
- maquinas atualizam corretamente
- sessoes abrem e encerram
- Telegram dispara
- relatorio diario chega
- nenhum erro critico aparece no terminal do backend
