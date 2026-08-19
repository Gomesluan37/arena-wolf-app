begin;

set search_path = public;

create table if not exists public.whatsapp_conversas (
    id uuid primary key default gen_random_uuid(),
    contato_id uuid not null,
    cliente_id uuid,
    funcionario_responsavel_id uuid,
    status text not null default 'aberta',
    origem text not null default 'inbound',
    prioridade text not null default 'normal',
    assunto text,
    resumo text,
    ultima_mensagem_em timestamptz,
    aberta_em timestamptz not null default timezone('utc', now()),
    encerrada_em timestamptz,
    criado_em timestamptz not null default timezone('utc', now()),
    atualizado_em timestamptz not null default timezone('utc', now()),
    constraint whatsapp_conversas_contato_id_fkey
        foreign key (contato_id) references public.whatsapp_contatos(id) on delete restrict,
    constraint whatsapp_conversas_cliente_id_fkey
        foreign key (cliente_id) references public.clientes(id) on delete set null,
    constraint whatsapp_conversas_funcionario_responsavel_id_fkey
        foreign key (funcionario_responsavel_id) references public.funcionarios(id) on delete set null,
    constraint whatsapp_conversas_status_chk
        check (status in ('aberta', 'pendente', 'encerrada', 'bot')),
    constraint whatsapp_conversas_origem_chk
        check (origem in ('inbound', 'outbound', 'manual')),
    constraint whatsapp_conversas_prioridade_chk
        check (prioridade in ('baixa', 'normal', 'alta')),
    constraint whatsapp_conversas_datas_chk
        check (encerrada_em is null or encerrada_em >= aberta_em),
    constraint whatsapp_conversas_id_contato_unique
        unique (id, contato_id)
);

create unique index if not exists whatsapp_conversas_aberta_por_contato_unique_idx
    on public.whatsapp_conversas (contato_id)
    where encerrada_em is null and status <> 'encerrada';

create index if not exists whatsapp_conversas_status_ultima_mensagem_em_idx
    on public.whatsapp_conversas (status, ultima_mensagem_em desc);

create index if not exists whatsapp_conversas_funcionario_status_idx
    on public.whatsapp_conversas (funcionario_responsavel_id, status);

create index if not exists whatsapp_conversas_cliente_aberta_em_idx
    on public.whatsapp_conversas (cliente_id, aberta_em desc);

drop trigger if exists trg_whatsapp_conversas_set_atualizado_em on public.whatsapp_conversas;
create trigger trg_whatsapp_conversas_set_atualizado_em
before update on public.whatsapp_conversas
for each row
execute function public.set_atualizado_em();

create table if not exists public.whatsapp_mensagens (
    id uuid primary key default gen_random_uuid(),
    conversa_id uuid not null,
    contato_id uuid not null,
    direcao text not null,
    tipo text not null default 'texto',
    provider_message_id text,
    status text not null default 'recebida',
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
    atualizado_em timestamptz not null default timezone('utc', now()),
    constraint whatsapp_mensagens_conversa_contato_fkey
        foreign key (conversa_id, contato_id) references public.whatsapp_conversas(id, contato_id) on delete restrict,
    constraint whatsapp_mensagens_direcao_chk
        check (direcao in ('entrada', 'saida')),
    constraint whatsapp_mensagens_tipo_chk
        check (tipo in ('texto', 'imagem', 'audio', 'video', 'documento', 'sticker', 'template', 'interativo', 'sistema')),
    constraint whatsapp_mensagens_status_chk
        check (status in ('fila', 'recebida', 'enviada', 'entregue', 'lida', 'falhou', 'ignorada')),
    constraint whatsapp_mensagens_provider_message_id_nao_vazio_chk
        check (provider_message_id is null or btrim(provider_message_id) <> '')
);

create unique index if not exists whatsapp_mensagens_provider_message_id_unique_idx
    on public.whatsapp_mensagens (provider_message_id)
    where provider_message_id is not null;

create index if not exists whatsapp_mensagens_conversa_criado_em_idx
    on public.whatsapp_mensagens (conversa_id, criado_em desc);

create index if not exists whatsapp_mensagens_contato_criado_em_idx
    on public.whatsapp_mensagens (contato_id, criado_em desc);

create index if not exists whatsapp_mensagens_status_criado_em_idx
    on public.whatsapp_mensagens (status, criado_em desc);

drop trigger if exists trg_whatsapp_mensagens_set_atualizado_em on public.whatsapp_mensagens;
create trigger trg_whatsapp_mensagens_set_atualizado_em
before update on public.whatsapp_mensagens
for each row
execute function public.set_atualizado_em();

comment on table public.whatsapp_conversas is
'Atendimentos/conversas por contato. Mantem apenas um atendimento aberto por contato.';

comment on table public.whatsapp_mensagens is
'Historico imutavel de mensagens recebidas ou enviadas. O contato e validado contra a conversa para evitar divergencias.';

comment on column public.whatsapp_mensagens.payload_bruto is
'Payload original recebido/enviado ao provider, preservado para auditoria e reprocessamento.';

commit;
