begin;

set search_path = public;

create table if not exists public.whatsapp_outbox (
    id uuid primary key default gen_random_uuid(),
    conversa_id uuid,
    contato_id uuid not null,
    mensagem_id uuid,
    tipo text not null default 'texto',
    destino text not null,
    destino_normalizado text not null,
    texto text,
    template_nome text,
    midia_url text,
    payload jsonb not null default '{}'::jsonb,
    idempotency_key text,
    provider_message_id text,
    status text not null default 'pendente',
    tentativas integer not null default 0,
    enviar_apos timestamptz not null default timezone('utc', now()),
    processada_em timestamptz,
    ultimo_erro text,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    constraint whatsapp_outbox_contato_id_fkey
        foreign key (contato_id) references public.whatsapp_contatos(id) on delete restrict,
    constraint whatsapp_outbox_conversa_contato_fkey
        foreign key (conversa_id, contato_id) references public.whatsapp_conversas(id, contato_id) on delete restrict,
    constraint whatsapp_outbox_mensagem_id_fkey
        foreign key (mensagem_id) references public.whatsapp_mensagens(id) on delete set null,
    constraint whatsapp_outbox_tipo_chk
        check (tipo in ('texto', 'template', 'imagem', 'documento')),
    constraint whatsapp_outbox_status_chk
        check (status in ('pendente', 'processando', 'enviada', 'falhou', 'cancelada')),
    constraint whatsapp_outbox_tentativas_chk
        check (tentativas >= 0),
    constraint whatsapp_outbox_destino_nao_vazio_chk
        check (length(btrim(destino)) >= 1),
    constraint whatsapp_outbox_destino_normalizado_chk
        check (destino_normalizado ~ '^[0-9]{12,15}$'),
    constraint whatsapp_outbox_idempotency_key_nao_vazia_chk
        check (idempotency_key is null or btrim(idempotency_key) <> ''),
    constraint whatsapp_outbox_conteudo_chk
        check (
            (tipo = 'texto' and nullif(btrim(coalesce(texto, '')), '') is not null)
            or (tipo = 'template' and nullif(btrim(coalesce(template_nome, '')), '') is not null)
            or (tipo in ('imagem', 'documento') and (nullif(btrim(coalesce(midia_url, '')), '') is not null or payload <> '{}'::jsonb))
        )
);

create unique index if not exists whatsapp_outbox_idempotency_key_unique_idx
    on public.whatsapp_outbox (idempotency_key)
    where idempotency_key is not null;

create unique index if not exists whatsapp_outbox_provider_message_id_unique_idx
    on public.whatsapp_outbox (provider_message_id)
    where provider_message_id is not null;

create index if not exists whatsapp_outbox_fila_idx
    on public.whatsapp_outbox (status, enviar_apos)
    where status in ('pendente', 'processando');

create index if not exists whatsapp_outbox_contato_criado_em_idx
    on public.whatsapp_outbox (contato_id, criado_em desc);

create index if not exists whatsapp_outbox_conversa_criado_em_idx
    on public.whatsapp_outbox (conversa_id, criado_em desc);

drop trigger if exists trg_whatsapp_outbox_set_atualizado_em on public.whatsapp_outbox;
create trigger trg_whatsapp_outbox_set_atualizado_em
before update on public.whatsapp_outbox
for each row
execute function public.set_atualizado_em();

create table if not exists public.whatsapp_webhook_events (
    id uuid primary key default gen_random_uuid(),
    canal_id uuid,
    event_type text not null,
    provider_event_id text,
    wa_message_id text,
    payload jsonb not null default '{}'::jsonb,
    headers jsonb not null default '{}'::jsonb,
    status_processamento text not null default 'pendente',
    erro_processamento text,
    recebido_em timestamptz not null default timezone('utc', now()),
    processado_em timestamptz,
    atualizado_em timestamptz not null default timezone('utc', now()),
    constraint whatsapp_webhook_events_canal_id_fkey
        foreign key (canal_id) references public.whatsapp_canais(id) on delete set null,
    constraint whatsapp_webhook_events_event_type_nao_vazio_chk
        check (length(btrim(event_type)) >= 1),
    constraint whatsapp_webhook_events_status_processamento_chk
        check (status_processamento in ('pendente', 'processado', 'ignorado', 'falhou'))
);

create index if not exists whatsapp_webhook_events_status_recebido_em_idx
    on public.whatsapp_webhook_events (status_processamento, recebido_em desc);

create index if not exists whatsapp_webhook_events_provider_event_id_idx
    on public.whatsapp_webhook_events (provider_event_id);

create index if not exists whatsapp_webhook_events_wa_message_id_idx
    on public.whatsapp_webhook_events (wa_message_id);

create index if not exists whatsapp_webhook_events_canal_recebido_em_idx
    on public.whatsapp_webhook_events (canal_id, recebido_em desc);

drop trigger if exists trg_whatsapp_webhook_events_set_atualizado_em on public.whatsapp_webhook_events;
create trigger trg_whatsapp_webhook_events_set_atualizado_em
before update on public.whatsapp_webhook_events
for each row
execute function public.set_atualizado_em();

comment on table public.whatsapp_outbox is
'Fila de saida para workers de envio. Inclui chave de idempotencia para evitar duplicidades.';

comment on table public.whatsapp_webhook_events is
'Log bruto de webhooks recebidos, projetado para auditoria, troubleshooting e reprocessamento.';

comment on column public.whatsapp_webhook_events.headers is
'Headers HTTP relevantes do webhook, preservados para auditoria e validacao futura.';

commit;
