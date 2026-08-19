create extension if not exists pgcrypto;

-- 1) Preparar clientes para atendimento por WhatsApp
update public.clientes
set telefone = nullif(regexp_replace(coalesce(telefone, ''), '\D', '', 'g'), '')
where telefone is not null;

update public.clientes
set telefone = regexp_replace(telefone, '^0+', '')
where telefone is not null
  and btrim(telefone) <> '';

update public.clientes
set telefone = '55' || telefone
where telefone is not null
  and length(telefone) in (10, 11);

alter table public.clientes
add column if not exists whatsapp_opt_in boolean not null default false,
add column if not exists whatsapp_opt_in_at timestamptz,
add column if not exists whatsapp_opt_out_at timestamptz,
add column if not exists whatsapp_ultimo_contato_em timestamptz,
add column if not exists whatsapp_observacoes text;

create unique index if not exists clientes_telefone_unique_idx
on public.clientes (telefone)
where telefone is not null and btrim(telefone) <> '';


-- 2) Função genérica para atualizar o campo atualizado_em
create or replace function public.touch_atualizado_em()
returns trigger
language plpgsql
as $$
begin
    new.atualizado_em = timezone('utc', now());
    return new;
end;
$$;


-- 3) Canais de WhatsApp conectados ao sistema
create table if not exists public.whatsapp_canais (
    id uuid primary key default gen_random_uuid(),
    nome text not null,
    provider text not null default 'meta_cloud_api',
    phone_number_id text,
    business_account_id text,
    numero_exibicao text,
    status text not null default 'rascunho'
        check (status in ('rascunho', 'ativo', 'inativo', 'sandbox')),
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now())
);

create unique index if not exists whatsapp_canais_nome_unique_idx
on public.whatsapp_canais (lower(nome));

create unique index if not exists whatsapp_canais_phone_number_id_unique_idx
on public.whatsapp_canais (phone_number_id)
where phone_number_id is not null;

drop trigger if exists trg_whatsapp_canais_touch_atualizado_em on public.whatsapp_canais;
create trigger trg_whatsapp_canais_touch_atualizado_em
before update on public.whatsapp_canais
for each row
execute function public.touch_atualizado_em();


-- 4) Contatos externos do WhatsApp (podem existir antes de virar cliente)
create table if not exists public.whatsapp_contatos (
    id uuid primary key default gen_random_uuid(),
    canal_id uuid references public.whatsapp_canais(id) on delete set null,
    cliente_id uuid references public.clientes(id) on delete set null,
    nome_exibicao text,
    nome_perfil text,
    telefone text not null,
    telefone_normalizado text not null,
    wa_id text,
    origem text not null default 'whatsapp'
        check (origem in ('whatsapp', 'manual', 'importacao')),
    status text not null default 'lead'
        check (status in ('lead', 'cliente', 'bloqueado', 'arquivado')),
    ultima_mensagem_em timestamptz,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now())
);

create unique index if not exists whatsapp_contatos_telefone_unique_idx
on public.whatsapp_contatos (telefone_normalizado);

create unique index if not exists whatsapp_contatos_wa_id_unique_idx
on public.whatsapp_contatos (wa_id)
where wa_id is not null;

create index if not exists whatsapp_contatos_cliente_id_idx
on public.whatsapp_contatos (cliente_id);

drop trigger if exists trg_whatsapp_contatos_touch_atualizado_em on public.whatsapp_contatos;
create trigger trg_whatsapp_contatos_touch_atualizado_em
before update on public.whatsapp_contatos
for each row
execute function public.touch_atualizado_em();


-- 5) Conversas/atendimentos
create table if not exists public.whatsapp_conversas (
    id uuid primary key default gen_random_uuid(),
    contato_id uuid not null references public.whatsapp_contatos(id) on delete cascade,
    cliente_id uuid references public.clientes(id) on delete set null,
    funcionario_responsavel_id uuid references public.funcionarios(id) on delete set null,
    status text not null default 'aberta'
        check (status in ('aberta', 'pendente', 'encerrada', 'bot')),
    origem text not null default 'inbound'
        check (origem in ('inbound', 'outbound', 'manual')),
    prioridade text not null default 'normal'
        check (prioridade in ('baixa', 'normal', 'alta')),
    assunto text,
    resumo text,
    ultima_mensagem_em timestamptz,
    aberta_em timestamptz not null default timezone('utc', now()),
    encerrada_em timestamptz,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now())
);

create unique index if not exists whatsapp_conversas_uma_aberta_por_contato_idx
on public.whatsapp_conversas (contato_id)
where encerrada_em is null and status <> 'encerrada';

create index if not exists whatsapp_conversas_cliente_id_idx
on public.whatsapp_conversas (cliente_id);

create index if not exists whatsapp_conversas_status_idx
on public.whatsapp_conversas (status, ultima_mensagem_em desc);

drop trigger if exists trg_whatsapp_conversas_touch_atualizado_em on public.whatsapp_conversas;
create trigger trg_whatsapp_conversas_touch_atualizado_em
before update on public.whatsapp_conversas
for each row
execute function public.touch_atualizado_em();


-- 6) Mensagens do histórico
create table if not exists public.whatsapp_mensagens (
    id uuid primary key default gen_random_uuid(),
    conversa_id uuid not null references public.whatsapp_conversas(id) on delete cascade,
    contato_id uuid not null references public.whatsapp_contatos(id) on delete cascade,
    cliente_id uuid references public.clientes(id) on delete set null,
    direcao text not null
        check (direcao in ('entrada', 'saida')),
    tipo text not null default 'texto'
        check (tipo in ('texto', 'imagem', 'audio', 'video', 'documento', 'sticker', 'template', 'interativo', 'sistema')),
    provider_message_id text,
    status text not null default 'recebida'
        check (status in ('fila', 'recebida', 'enviada', 'entregue', 'lida', 'falhou', 'ignorada')),
    texto text,
    template_nome text,
    midia_url text,
    erro text,
    payload jsonb not null default '{}'::jsonb,
    payload_bruto jsonb not null default '{}'::jsonb,
    enviada_em timestamptz,
    entregue_em timestamptz,
    lida_em timestamptz,
    falhou_em timestamptz,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now())
);

create unique index if not exists whatsapp_mensagens_provider_message_id_unique_idx
on public.whatsapp_mensagens (provider_message_id)
where provider_message_id is not null;

create index if not exists whatsapp_mensagens_conversa_idx
on public.whatsapp_mensagens (conversa_id, criado_em desc);

create index if not exists whatsapp_mensagens_contato_idx
on public.whatsapp_mensagens (contato_id, criado_em desc);

create index if not exists whatsapp_mensagens_status_idx
on public.whatsapp_mensagens (status, criado_em desc);

drop trigger if exists trg_whatsapp_mensagens_touch_atualizado_em on public.whatsapp_mensagens;
create trigger trg_whatsapp_mensagens_touch_atualizado_em
before update on public.whatsapp_mensagens
for each row
execute function public.touch_atualizado_em();


-- 7) Fila de saída para worker/webhook
create table if not exists public.whatsapp_outbox (
    id uuid primary key default gen_random_uuid(),
    conversa_id uuid references public.whatsapp_conversas(id) on delete set null,
    contato_id uuid not null references public.whatsapp_contatos(id) on delete cascade,
    cliente_id uuid references public.clientes(id) on delete set null,
    tipo text not null default 'texto'
        check (tipo in ('texto', 'template', 'imagem', 'documento')),
    destino text not null,
    destino_normalizado text not null,
    texto text,
    template_nome text,
    payload jsonb not null default '{}'::jsonb,
    status text not null default 'pendente'
        check (status in ('pendente', 'processando', 'enviada', 'falhou', 'cancelada')),
    tentativas integer not null default 0 check (tentativas >= 0),
    enviar_apos timestamptz not null default timezone('utc', now()),
    processada_em timestamptz,
    ultimo_erro text,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now())
);

create index if not exists whatsapp_outbox_status_idx
on public.whatsapp_outbox (status, enviar_apos);

create index if not exists whatsapp_outbox_contato_idx
on public.whatsapp_outbox (contato_id, criado_em desc);

drop trigger if exists trg_whatsapp_outbox_touch_atualizado_em on public.whatsapp_outbox;
create trigger trg_whatsapp_outbox_touch_atualizado_em
before update on public.whatsapp_outbox
for each row
execute function public.touch_atualizado_em();


-- 8) Eventos brutos do webhook para auditoria e reprocessamento
create table if not exists public.whatsapp_webhook_events (
    id uuid primary key default gen_random_uuid(),
    canal_id uuid references public.whatsapp_canais(id) on delete set null,
    event_type text not null,
    provider_event_id text,
    wa_message_id text,
    payload jsonb not null default '{}'::jsonb,
    status_processamento text not null default 'pendente'
        check (status_processamento in ('pendente', 'processado', 'ignorado', 'falhou')),
    erro_processamento text,
    recebido_em timestamptz not null default timezone('utc', now()),
    processado_em timestamptz
);

create index if not exists whatsapp_webhook_events_provider_event_id_idx
on public.whatsapp_webhook_events (provider_event_id);

create index if not exists whatsapp_webhook_events_wa_message_id_idx
on public.whatsapp_webhook_events (wa_message_id);

create index if not exists whatsapp_webhook_events_status_idx
on public.whatsapp_webhook_events (status_processamento, recebido_em desc);

