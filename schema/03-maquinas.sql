begin;

set search_path = public;

create table if not exists public.maquinas (
    id uuid primary key default gen_random_uuid(),
    nome text not null,
    tipo text not null,
    status text not null default 'disponivel',
    observacoes text,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    deleted_at timestamptz,
    constraint maquinas_nome_nao_vazio_chk
        check (length(btrim(nome)) >= 1),
    constraint maquinas_tipo_nao_vazio_chk
        check (length(btrim(tipo)) >= 1),
    constraint maquinas_status_chk
        check (status in ('disponivel', 'manutencao', 'indisponivel', 'inativa')),
    constraint maquinas_deleted_at_consistencia_chk
        check (deleted_at is null or deleted_at >= criado_em)
);

create unique index if not exists maquinas_nome_unique_idx
    on public.maquinas (lower(nome))
    where deleted_at is null;

create index if not exists maquinas_status_idx
    on public.maquinas (status)
    where deleted_at is null;

drop trigger if exists trg_maquinas_set_atualizado_em on public.maquinas;
create trigger trg_maquinas_set_atualizado_em
before update on public.maquinas
for each row
execute function public.set_atualizado_em();

comment on table public.maquinas is
'Cadastro mestre das maquinas/estacoes. Nao armazena mais cliente ou inicio da sessao atual.';

comment on column public.maquinas.status is
'Status operacional da maquina. Ocupacao atual e derivada da tabela sessoes.';

comment on column public.maquinas.deleted_at is
'Soft delete para retirada controlada de maquinas sem apagar historico.';

commit;
