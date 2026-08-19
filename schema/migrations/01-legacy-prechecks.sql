begin;

set search_path = public;

do $$
begin
    if exists (
        select 1
        from public.funcionarios
        where senha is null or btrim(senha) = ''
    ) then
        raise exception 'Precheck failed: existem funcionarios com senha vazia ou nula.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.funcionarios
        group by lower(btrim(usuario))
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existem usuarios duplicados em funcionarios ao comparar sem diferenciar maiusculas/minusculas.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.funcionarios
        where lower(btrim(cargo)) not in ('admin', 'gerente', 'atendente', 'operador')
    ) then
        raise exception 'Precheck failed: existe cargo legado fora da lista permitida (admin, gerente, atendente, operador).';
    end if;
end;
$$;

do $$
begin
    if exists (
        with telefones as (
            select public.normalize_phone_br(telefone) as telefone_normalizado
            from public.clientes
            where telefone is not null
        )
        select 1
        from telefones
        where telefone_normalizado is not null
        group by telefone_normalizado
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existem clientes com telefone duplicado apos normalizacao.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.clientes
        where coalesce(saldo_horas, 0) < 0
           or coalesce(saldo_dinheiro, 0) < 0
    ) then
        raise exception 'Precheck failed: existem clientes com saldo_horas ou saldo_dinheiro negativo.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.clientes
        where email is not null
        group by lower(btrim(email))
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existem clientes com email duplicado ao comparar case-insensitive.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.maquinas
        group by lower(btrim(nome))
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existem maquinas com nome duplicado sem diferenciar maiusculas/minusculas.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.sessoes s
        left join public.clientes c on c.id = s.cliente_id
        left join public.maquinas m on m.id = s.maquina_id
        where s.cliente_id is null
           or s.maquina_id is null
           or c.id is null
           or m.id is null
    ) then
        raise exception 'Precheck failed: existem sessoes com cliente_id ou maquina_id nulos/orfaos.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.sessoes
        where coalesce(tempo_usado_min, 0) < 0
           or coalesce(valor_cobrado, 0) < 0
    ) then
        raise exception 'Precheck failed: existem sessoes com tempo_usado_min ou valor_cobrado negativo.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.sessoes
        where fim is null
        group by maquina_id
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existe mais de uma sessao aberta para a mesma maquina.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.maquinas m
        where lower(coalesce(m.status, '')) = 'ocupada'
          and not exists (
                select 1
                from public.sessoes s
                where s.maquina_id = m.id
                  and s.fim is null
            )
          and (m.cliente_id is null or m.inicio is null)
    ) then
        raise exception 'Precheck failed: existem maquinas ocupadas sem sessao aberta e sem dados suficientes para reconstruir a sessao.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.recargas
        where coalesce(valor, 0) <= 0
    ) then
        raise exception 'Precheck failed: existem recargas com valor menor ou igual a zero.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.recargas
        where lower(btrim(tipo)) not in ('horas', 'dinheiro', 'horas_por_saldo')
    ) then
        raise exception 'Precheck failed: existe tipo legado de recarga fora do mapeamento suportado.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.movimentacoes
        where valor is null or valor < 0
    ) then
        raise exception 'Precheck failed: existem movimentacoes com valor nulo ou negativo.';
    end if;
end;
$$;

do $$
begin
    if exists (
        with contatos as (
            select
                coalesce(canal_id::text, '__sem_canal__') as canal_key,
                coalesce(
                    public.normalize_phone_br(telefone_normalizado),
                    public.normalize_phone_br(telefone)
                ) as telefone_norm
            from public.whatsapp_contatos
        )
        select 1
        from contatos
        where telefone_norm is null
    ) then
        raise exception 'Precheck failed: existem contatos de WhatsApp sem telefone normalizavel.';
    end if;
end;
$$;

do $$
begin
    if exists (
        with contatos as (
            select
                coalesce(canal_id::text, '__sem_canal__') as canal_key,
                coalesce(
                    public.normalize_phone_br(telefone_normalizado),
                    public.normalize_phone_br(telefone)
                ) as telefone_norm
            from public.whatsapp_contatos
        )
        select 1
        from contatos
        group by canal_key, telefone_norm
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existem contatos de WhatsApp duplicados por canal + telefone apos normalizacao.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.whatsapp_conversas
        where encerrada_em is null and status <> 'encerrada'
        group by contato_id
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existe mais de uma conversa aberta para o mesmo contato.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.whatsapp_mensagens
        where provider_message_id is not null
        group by provider_message_id
        having count(*) > 1
    ) then
        raise exception 'Precheck failed: existem mensagens com provider_message_id duplicado.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.whatsapp_outbox
        where lower(btrim(tipo)) = 'texto'
          and nullif(btrim(coalesce(texto, '')), '') is null
    ) then
        raise exception 'Precheck failed: existem itens de outbox do tipo texto sem conteudo.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.whatsapp_webhook_events
        where status_processamento not in ('pendente', 'processado', 'ignorado', 'falhou')
    ) then
        raise exception 'Precheck failed: existe status_processamento invalido em whatsapp_webhook_events.';
    end if;
end;
$$;

do $$
begin
    if exists (
        select 1
        from public.recargas
        where lower(btrim(tipo)) = 'horas_por_saldo'
    ) then
        raise warning 'A migracao vai assumir preco_hora legado fixo de R$ 10.00 para recargas do tipo horas_por_saldo.';
    end if;
end;
$$;

commit;
