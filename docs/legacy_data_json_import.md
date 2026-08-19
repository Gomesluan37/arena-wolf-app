# Importacao do data.json legado

## O que foi encontrado no arquivo legado

O arquivo `data.json` que voce mostrou contem pelo menos:

- `clientes`
- `alugueis`
- `consumos`
- `ocupadas`
- `pc_ips`
- `sessoes`

Pelos exemplos vistos:

- `clientes` tem nome, telefone e timestamps
- `alugueis` guarda historico de locacoes com maquina, inicio, fim, horas, total, pagamento e funcionario

## Recomendacao segura

1. Importar **clientes primeiro**
2. Validar duplicidades
3. So depois importar **alugueis historicos**

Isso evita poluir o financeiro do sistema novo sem revisao.

## Script criado

- [import_legacy_data.py](c:/Users/l.gomes/OneDrive/APP_ARENAWOLF/wolf_5.0%20gpt/arena-wolf-app/import_legacy_data.py)

## Dry-run de clientes

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\data.json" `
  --mode clients
```

## Importacao real de clientes

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\data.json" `
  --mode clients `
  --apply
```

## Dry-run completo

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\data.json" `
  --mode full
```

## Importacao completa

```powershell
.\.venv\Scripts\python.exe .\import_legacy_data.py `
  --file "C:\Users\l.gomes\OneDrive\APP_ARENAWOLF\data.json" `
  --mode full `
  --apply
```

## O que o script faz

### `--mode clients`

- cria clientes faltantes no Supabase
- evita duplicar por telefone ou nome normalizado
- quando dois clientes diferentes compartilham o mesmo telefone legado, importa ambos e salva o segundo sem telefone para respeitar a unicidade do schema atual

### `--mode full`

- faz tudo do modo `clients`
- importa os `alugueis` como sessoes historicas
- cria movimentacao financeira de categoria `sessao` quando houver valor

## Cuidados

- Faca backup do banco antes de rodar com `--apply`
- Rode `clients` antes de `full`
- Revise o resultado do dry-run antes de gravar
- Se alguma maquina nao mapear, o script avisa no terminal
- Depois da importacao, revise clientes sem telefone para confirmar os casos de numero compartilhado

## SQL util para revisao no Supabase

```sql
select
  nome,
  telefone,
  criado_em,
  atualizado_em
from public.clientes
where telefone is null
order by nome;
```
