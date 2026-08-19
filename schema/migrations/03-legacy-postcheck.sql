set search_path = public;

select
    'clientes_sem_atualizado_em' as check_name,
    count(*) as total
from public.clientes
where atualizado_em is null

union all

select
    'funcionarios_sem_senha_hash' as check_name,
    count(*) as total
from public.funcionarios
where senha_hash is null

union all

select
    'maquinas_com_colunas_legadas_remanescentes' as check_name,
    count(*) as total
from information_schema.columns
where table_schema = 'public'
  and table_name = 'maquinas'
  and column_name in ('cliente_id', 'inicio')

union all

select
    'sessoes_abertas_duplicadas_por_maquina' as check_name,
    count(*) as total
from (
    select maquina_id
    from public.sessoes
    where status = 'aberta'
    group by maquina_id
    having count(*) > 1
) t

union all

select
    'recargas_sem_valor_migrado' as check_name,
    count(*) as total
from public.recargas
where (tipo = 'dinheiro' and valor_financeiro is null)
   or (tipo in ('horas', 'horas_por_saldo') and quantidade_horas is null)

union all

select
    'whatsapp_contatos_sem_canal' as check_name,
    count(*) as total
from public.whatsapp_contatos
where canal_id is null

union all

select
    'whatsapp_conversas_abertas_duplicadas' as check_name,
    count(*) as total
from (
    select contato_id
    from public.whatsapp_conversas
    where encerrada_em is null and status <> 'encerrada'
    group by contato_id
    having count(*) > 1
) t

union all

select
    'whatsapp_mensagens_provider_duplicado' as check_name,
    count(*) as total
from (
    select provider_message_id
    from public.whatsapp_mensagens
    where provider_message_id is not null
    group by provider_message_id
    having count(*) > 1
) t

union all

select
    'whatsapp_outbox_sem_destino_normalizado' as check_name,
    count(*) as total
from public.whatsapp_outbox
where destino_normalizado is null;
