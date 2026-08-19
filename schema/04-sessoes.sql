begin;

set search_path = public;

create table if not exists public.sessoes (
    id uuid primary key default gen_random_uuid(),
    cliente_id uuid not null,
    maquina_id uuid not null,
    funcionario_abertura_id uuid,
    funcionario_encerramento_id uuid,
    status text not null default 'aberta',
    iniciada_em timestamptz not null default timezone('utc', now()),
    encerrada_em timestamptz,
    tempo_usado_min numeric(10,2),
    valor_cobrado numeric(12,2) not null default 0.00,
    observacoes text,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    constraint sessoes_cliente_id_fkey
        foreign key (cliente_id) references public.clientes(id) on delete restrict,
    constraint sessoes_maquina_id_fkey
        foreign key (maquina_id) references public.maquinas(id) on delete restrict,
    constraint sessoes_funcionario_abertura_id_fkey
        foreign key (funcionario_abertura_id) references public.funcionarios(id) on delete set null,
    constraint sessoes_funcionario_encerramento_id_fkey
        foreign key (funcionario_encerramento_id) references public.funcionarios(id) on delete set null,
    constraint sessoes_status_chk
        check (status in ('aberta', 'encerrada', 'cancelada')),
    constraint sessoes_tempo_usado_min_chk
        check (tempo_usado_min is null or tempo_usado_min >= 0),
    constraint sessoes_valor_cobrado_chk
        check (valor_cobrado >= 0),
    constraint sessoes_datas_chk
        check (encerrada_em is null or encerrada_em >= iniciada_em),
    constraint sessoes_status_datas_chk
        check (
            (status = 'aberta' and encerrada_em is null)
            or (status in ('encerrada', 'cancelada') and encerrada_em is not null)
        )
);

create unique index if not exists sessoes_maquina_aberta_unique_idx
    on public.sessoes (maquina_id)
    where status = 'aberta';

create index if not exists sessoes_cliente_id_iniciada_em_idx
    on public.sessoes (cliente_id, iniciada_em desc);

create index if not exists sessoes_maquina_id_iniciada_em_idx
    on public.sessoes (maquina_id, iniciada_em desc);

create index if not exists sessoes_status_iniciada_em_idx
    on public.sessoes (status, iniciada_em desc);

drop trigger if exists trg_sessoes_set_atualizado_em on public.sessoes;
create trigger trg_sessoes_set_atualizado_em
before update on public.sessoes
for each row
execute function public.set_atualizado_em();

create or replace view public.vw_maquinas_estado_atual as
select
    m.id as maquina_id,
    m.nome,
    m.tipo,
    m.status as status_operacional,
    s.id as sessao_atual_id,
    s.cliente_id as cliente_atual_id,
    s.iniciada_em as inicio_sessao_atual_em,
    timezone('America/Sao_Paulo', s.iniciada_em) as inicio_sessao_atual_local_em,
    case
        when s.id is not null then round((extract(epoch from (now() - s.iniciada_em)) / 60.0)::numeric, 2)
        else null
    end as tempo_decorrido_min,
    case
        when s.id is not null then round((extract(epoch from (now() - s.iniciada_em)) / 3600.0)::numeric, 4)
        else null
    end as tempo_decorrido_horas,
    (s.id is not null) as ocupada,
    case
        when m.status in ('manutencao', 'indisponivel', 'inativa') then m.status
        when s.id is not null then 'ocupada'
        else 'livre'
    end as status_exibicao,
    m.criado_em,
    m.atualizado_em,
    m.id as id,
    c.nome as cliente_atual_nome,
    timezone('America/Sao_Paulo', now()) as agora_local_em,
    case
        when m.status in ('manutencao', 'indisponivel', 'inativa') then m.status
        when s.id is not null then 'ocupada'
        else 'livre'
    end as status_atual
from public.maquinas m
left join lateral (
    select
        sx.id,
        sx.cliente_id,
        sx.iniciada_em
    from public.sessoes sx
    where sx.maquina_id = m.id
      and sx.status = 'aberta'
    order by sx.iniciada_em desc
    limit 1
) s on true
left join public.clientes c
    on c.id = s.cliente_id
   and c.deleted_at is null
where m.deleted_at is null;

comment on table public.sessoes is
'Historico operacional de uso das maquinas. A sessao aberta e a unica fonte de verdade para ocupacao atual.';

comment on column public.sessoes.valor_cobrado is
'Valor final cobrado pela sessao, sempre em moeda com escala fixa.';

comment on view public.vw_maquinas_estado_atual is
'View de conveniencia para listar o mesmo estado operacional exibido pelo app sem duplicar cliente/inicio diretamente na tabela maquinas.';

create or replace view public.vw_maquinas_painel as
with painel_base as (
    select
        estado.*,
        floor(coalesce(estado.tempo_decorrido_horas, 0) * 3600)::bigint as tempo_decorrido_seg
    from public.vw_maquinas_estado_atual estado
)
select
    painel_base.id,
    painel_base.maquina_id,
    painel_base.nome,
    painel_base.tipo,
    painel_base.status_atual as status,
    painel_base.status_atual,
    painel_base.status_operacional,
    painel_base.ocupada,
    painel_base.cliente_atual_id,
    painel_base.cliente_atual_nome as cliente,
    painel_base.inicio_sessao_atual_em,
    painel_base.inicio_sessao_atual_local_em,
    painel_base.agora_local_em,
    painel_base.tempo_decorrido_min,
    painel_base.tempo_decorrido_horas,
    case
        when painel_base.tempo_decorrido_horas is null then null
        else
            lpad((painel_base.tempo_decorrido_seg / 3600)::text, 2, '0')
            || ':' ||
            lpad(((painel_base.tempo_decorrido_seg % 3600) / 60)::text, 2, '0')
            || ':' ||
            lpad((painel_base.tempo_decorrido_seg % 60)::text, 2, '0')
    end as tempo_decorrido_hms
from painel_base
order by painel_base.nome;

comment on view public.vw_maquinas_painel is
'View operacional amigavel para o Table Editor e conferencias rapidas de ocupacao sem ler diretamente a tabela maquinas.';

commit;
