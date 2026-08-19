begin;

set search_path = public;

create table if not exists public.recargas (
    id uuid primary key default gen_random_uuid(),
    cliente_id uuid not null,
    funcionario_id uuid,
    tipo text not null,
    quantidade_horas numeric(8,2),
    valor_financeiro numeric(12,2),
    origem text not null default 'manual',
    descricao text,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    constraint recargas_cliente_id_fkey
        foreign key (cliente_id) references public.clientes(id) on delete restrict,
    constraint recargas_funcionario_id_fkey
        foreign key (funcionario_id) references public.funcionarios(id) on delete set null,
    constraint recargas_tipo_chk
        check (tipo in ('horas', 'dinheiro', 'horas_por_saldo', 'ajuste')),
    constraint recargas_origem_chk
        check (origem in ('manual', 'whatsapp', 'sistema', 'campanha', 'ajuste')),
    constraint recargas_tipo_valores_chk
        check (
            (tipo = 'dinheiro' and quantidade_horas is null and valor_financeiro is not null and valor_financeiro > 0)
            or (tipo = 'horas' and quantidade_horas is not null and quantidade_horas > 0 and coalesce(valor_financeiro, 0) >= 0)
            or (tipo = 'horas_por_saldo' and quantidade_horas is not null and quantidade_horas > 0 and valor_financeiro is not null and valor_financeiro > 0)
            or (tipo = 'ajuste' and (coalesce(quantidade_horas, 0) <> 0 or coalesce(valor_financeiro, 0) <> 0))
        )
);

create index if not exists recargas_cliente_id_criado_em_idx
    on public.recargas (cliente_id, criado_em desc);

create index if not exists recargas_funcionario_id_idx
    on public.recargas (funcionario_id);

create index if not exists recargas_tipo_criado_em_idx
    on public.recargas (tipo, criado_em desc);

drop trigger if exists trg_recargas_set_atualizado_em on public.recargas;
create trigger trg_recargas_set_atualizado_em
before update on public.recargas
for each row
execute function public.set_atualizado_em();

create table if not exists public.movimentacoes (
    id uuid primary key default gen_random_uuid(),
    tipo text not null,
    categoria text not null,
    valor numeric(12,2) not null,
    descricao text,
    cliente_id uuid,
    funcionario_id uuid,
    recarga_id uuid,
    sessao_id uuid,
    metadata jsonb not null default '{}'::jsonb,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    constraint movimentacoes_cliente_id_fkey
        foreign key (cliente_id) references public.clientes(id) on delete set null,
    constraint movimentacoes_funcionario_id_fkey
        foreign key (funcionario_id) references public.funcionarios(id) on delete set null,
    constraint movimentacoes_recarga_id_fkey
        foreign key (recarga_id) references public.recargas(id) on delete set null,
    constraint movimentacoes_sessao_id_fkey
        foreign key (sessao_id) references public.sessoes(id) on delete set null,
    constraint movimentacoes_tipo_chk
        check (tipo in ('entrada', 'saida', 'ajuste')),
    constraint movimentacoes_categoria_chk
        check (categoria in ('recarga', 'sessao', 'produto', 'despesa', 'estorno', 'sangria', 'suprimento', 'ajuste')),
    constraint movimentacoes_valor_chk
        check (valor >= 0)
);

create index if not exists movimentacoes_criado_em_idx
    on public.movimentacoes (criado_em desc);

create index if not exists movimentacoes_tipo_categoria_criado_em_idx
    on public.movimentacoes (tipo, categoria, criado_em desc);

create index if not exists movimentacoes_cliente_id_idx
    on public.movimentacoes (cliente_id);

create index if not exists movimentacoes_funcionario_id_idx
    on public.movimentacoes (funcionario_id);

create index if not exists movimentacoes_recarga_id_idx
    on public.movimentacoes (recarga_id);

create index if not exists movimentacoes_sessao_id_idx
    on public.movimentacoes (sessao_id);

drop trigger if exists trg_movimentacoes_set_atualizado_em on public.movimentacoes;
create trigger trg_movimentacoes_set_atualizado_em
before update on public.movimentacoes
for each row
execute function public.set_atualizado_em();

comment on table public.recargas is
'Eventos de credito ou ajuste de horas/saldo. Evita ambiguidade entre valor monetario e quantidade de horas.';

comment on column public.recargas.quantidade_horas is
'Quantidade de horas creditadas ou ajustadas. Use valores negativos somente em tipo = ''ajuste''.';

comment on column public.recargas.valor_financeiro is
'Valor monetario associado ao evento, sempre em numeric(12,2).';

comment on table public.movimentacoes is
'Livro caixa/ledger financeiro do sistema, com rastreabilidade opcional para sessao e recarga.';

comment on column public.movimentacoes.metadata is
'JSONB para dados complementares sem comprometer o modelo principal.';

commit;
