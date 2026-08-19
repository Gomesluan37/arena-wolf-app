begin;

set search_path = public;

create table if not exists public.whatsapp_canais (
    id uuid primary key default gen_random_uuid(),
    nome citext not null,
    provider text not null default 'meta_cloud_api',
    phone_number_id text,
    business_account_id text,
    numero_exibicao text,
    status text not null default 'rascunho',
    configuracao jsonb not null default '{}'::jsonb,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    deleted_at timestamptz,
    constraint whatsapp_canais_nome_nao_vazio_chk
        check (length(btrim(nome::text)) >= 1),
    constraint whatsapp_canais_provider_chk
        check (provider in ('meta_cloud_api', 'twilio', '360dialog', 'evolution', 'outro')),
    constraint whatsapp_canais_status_chk
        check (status in ('rascunho', 'ativo', 'inativo', 'sandbox')),
    constraint whatsapp_canais_phone_number_id_nao_vazio_chk
        check (phone_number_id is null or btrim(phone_number_id) <> ''),
    constraint whatsapp_canais_deleted_at_consistencia_chk
        check (deleted_at is null or deleted_at >= criado_em)
);

create unique index if not exists whatsapp_canais_nome_unique_idx
    on public.whatsapp_canais (nome)
    where deleted_at is null;

create unique index if not exists whatsapp_canais_phone_number_id_unique_idx
    on public.whatsapp_canais (phone_number_id)
    where phone_number_id is not null and deleted_at is null;

create index if not exists whatsapp_canais_status_idx
    on public.whatsapp_canais (status)
    where deleted_at is null;

drop trigger if exists trg_whatsapp_canais_set_atualizado_em on public.whatsapp_canais;
create trigger trg_whatsapp_canais_set_atualizado_em
before update on public.whatsapp_canais
for each row
execute function public.set_atualizado_em();

create table if not exists public.whatsapp_contatos (
    id uuid primary key default gen_random_uuid(),
    canal_id uuid not null,
    cliente_id uuid,
    nome_exibicao text,
    nome_perfil text,
    telefone text not null,
    telefone_normalizado text not null,
    wa_id text,
    origem text not null default 'whatsapp',
    status text not null default 'lead',
    ultima_mensagem_em timestamptz,
    observacoes text,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    deleted_at timestamptz,
    constraint whatsapp_contatos_canal_id_fkey
        foreign key (canal_id) references public.whatsapp_canais(id) on delete restrict,
    constraint whatsapp_contatos_cliente_id_fkey
        foreign key (cliente_id) references public.clientes(id) on delete set null,
    constraint whatsapp_contatos_telefone_nao_vazio_chk
        check (length(btrim(telefone)) >= 1),
    constraint whatsapp_contatos_telefone_normalizado_chk
        check (telefone_normalizado ~ '^[0-9]{12,15}$'),
    constraint whatsapp_contatos_origem_chk
        check (origem in ('whatsapp', 'manual', 'importacao')),
    constraint whatsapp_contatos_status_chk
        check (status in ('lead', 'cliente', 'bloqueado', 'arquivado')),
    constraint whatsapp_contatos_deleted_at_consistencia_chk
        check (deleted_at is null or deleted_at >= criado_em)
);

create unique index if not exists whatsapp_contatos_canal_telefone_unique_idx
    on public.whatsapp_contatos (canal_id, telefone_normalizado)
    where deleted_at is null;

create unique index if not exists whatsapp_contatos_canal_wa_id_unique_idx
    on public.whatsapp_contatos (canal_id, wa_id)
    where wa_id is not null and deleted_at is null;

create index if not exists whatsapp_contatos_cliente_id_idx
    on public.whatsapp_contatos (cliente_id);

create index if not exists whatsapp_contatos_ultima_mensagem_em_idx
    on public.whatsapp_contatos (ultima_mensagem_em desc);

drop trigger if exists trg_whatsapp_contatos_set_atualizado_em on public.whatsapp_contatos;
create trigger trg_whatsapp_contatos_set_atualizado_em
before update on public.whatsapp_contatos
for each row
execute function public.set_atualizado_em();

comment on table public.whatsapp_canais is
'Canais/inboxes conectados ao WhatsApp Business. O soft delete protege historico de mensagens.';

comment on column public.whatsapp_canais.configuracao is
'Configuracoes especificas do provider, segredos externos e parametros operacionais nao versionados no schema.';

comment on table public.whatsapp_contatos is
'Contato externo por canal. A unicidade e feita por canal + telefone_normalizado.';

comment on column public.whatsapp_contatos.wa_id is
'Identificador do WhatsApp/Meta para o contato remoto, quando disponivel.';

commit;
