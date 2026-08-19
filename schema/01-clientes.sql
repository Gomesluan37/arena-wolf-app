begin;

set search_path = public;

create table if not exists public.clientes (
    id uuid primary key default gen_random_uuid(),
    nome text not null,
    usuario citext,
    senha_hash bytea,
    senha_algoritmo text not null default 'bcrypt',
    telefone text,
    email citext,
    saldo_horas numeric(8,2) not null default 0.00,
    saldo_dinheiro numeric(12,2) not null default 0.00,
    ultimo_login_em timestamptz,
    whatsapp_opt_in boolean not null default false,
    whatsapp_opt_in_at timestamptz,
    whatsapp_opt_out_at timestamptz,
    whatsapp_ultimo_contato_em timestamptz,
    whatsapp_observacoes text,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    deleted_at timestamptz,
    constraint clientes_nome_nao_vazio_chk
        check (length(btrim(nome)) >= 3),
    constraint clientes_usuario_nao_vazio_chk
        check (usuario is null or length(btrim(usuario::text)) >= 3),
    constraint clientes_senha_hash_nao_vazia_chk
        check (senha_hash is null or octet_length(senha_hash) > 0),
    constraint clientes_senha_algoritmo_chk
        check (senha_algoritmo in ('bcrypt')),
    constraint clientes_telefone_formato_chk
        check (telefone is null or telefone ~ '^[0-9]{12,13}$'),
    constraint clientes_email_formato_chk
        check (email is null or email::text ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    constraint clientes_saldo_horas_nao_negativo_chk
        check (saldo_horas >= 0),
    constraint clientes_saldo_dinheiro_nao_negativo_chk
        check (saldo_dinheiro >= 0),
    constraint clientes_whatsapp_datas_consistentes_chk
        check (
            whatsapp_opt_in_at is null
            or whatsapp_opt_out_at is null
            or whatsapp_opt_out_at >= whatsapp_opt_in_at
        ),
    constraint clientes_deleted_at_consistencia_chk
        check (deleted_at is null or deleted_at >= criado_em)
);

create unique index if not exists clientes_telefone_unique_idx
    on public.clientes (telefone)
    where telefone is not null and deleted_at is null;

create unique index if not exists clientes_usuario_unique_idx
    on public.clientes (usuario)
    where usuario is not null and deleted_at is null;

create unique index if not exists clientes_email_unique_idx
    on public.clientes (email)
    where email is not null and deleted_at is null;

create index if not exists clientes_nome_idx
    on public.clientes (nome)
    where deleted_at is null;

create index if not exists clientes_whatsapp_ultimo_contato_em_idx
    on public.clientes (whatsapp_ultimo_contato_em desc);

drop trigger if exists trg_clientes_set_atualizado_em on public.clientes;
create trigger trg_clientes_set_atualizado_em
before update on public.clientes
for each row
execute function public.set_atualizado_em();

comment on table public.clientes is
'Cadastro mestre de clientes da lan house/cyber cafe.';

comment on column public.clientes.telefone is
'Telefone normalizado em formato numerico, idealmente com codigo do pais (ex.: 5511999998888).';

comment on column public.clientes.usuario is
'Login unico do cliente para consultar a propria conta e saldo.';

comment on column public.clientes.senha_hash is
'Hash bcrypt da senha do cliente.';

comment on column public.clientes.saldo_horas is
'Saldo de horas pre-pagas do cliente. Mantido fora do historico para consultas rapidas.';

comment on column public.clientes.saldo_dinheiro is
'Saldo monetario disponivel para conversao ou abatimento.';

comment on column public.clientes.deleted_at is
'Soft delete para preservar historico e permitir reaproveitamento controlado de email/telefone.';

commit;
