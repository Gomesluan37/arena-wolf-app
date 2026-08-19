begin;

set search_path = public, extensions;

drop view if exists public.vw_maquinas_painel;
drop view if exists public.vw_maquinas_estado_atual;

create view public.vw_maquinas_estado_atual as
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
      and coalesce(nullif(lower(btrim(sx.status)), ''), case when sx.encerrada_em is null then 'aberta' else 'encerrada' end) = 'aberta'
    order by sx.iniciada_em desc
    limit 1
) s on true
left join public.clientes c
    on c.id = s.cliente_id
   and c.deleted_at is null
where m.deleted_at is null;

comment on view public.vw_maquinas_estado_atual is
'View de conveniencia para listar o mesmo estado operacional exibido pelo app sem duplicar cliente/inicio diretamente na tabela maquinas.';

create view public.vw_maquinas_painel as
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
