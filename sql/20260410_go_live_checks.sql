-- Conferencias rapidas para a virada da ARENA WOLF

-- 1. Total de clientes ativos
select count(*) as total_clientes
from public.clientes
where deleted_at is null;

-- 2. Clientes sem telefone
select
  nome,
  telefone,
  criado_em,
  atualizado_em
from public.clientes
where deleted_at is null
  and telefone is null
order by nome;

-- 3. Sessoes historicas importadas do legado
select
  m.nome as maquina,
  c.nome as cliente,
  s.iniciada_em,
  s.encerrada_em,
  s.tempo_usado_min,
  s.valor_cobrado,
  s.status
from public.sessoes s
join public.maquinas m on m.id = s.maquina_id
join public.clientes c on c.id = s.cliente_id
where s.observacoes ilike 'Importado de data.json%'
order by s.iniciada_em desc;

-- 4. Quantidade de sessoes historicas importadas
select count(*) as sessoes_importadas_data_json
from public.sessoes
where observacoes ilike 'Importado de data.json%';

-- 5. Movimentacoes financeiras historicas importadas
select
  tipo,
  categoria,
  valor,
  descricao,
  criado_em
from public.movimentacoes
where metadata ->> 'legacy_source' = 'data.json'
order by criado_em desc;

-- 6. Quantidade de movimentacoes historicas importadas
select count(*) as movimentacoes_importadas_data_json
from public.movimentacoes
where metadata ->> 'legacy_source' = 'data.json';

-- 7. Estado atual das maquinas
select
  nome,
  tipo,
  status_atual,
  status_operacional,
  cliente,
  tempo_decorrido_hms
from public.vw_maquinas_painel
order by nome;

-- 8. Total por status de maquina
select
  status_atual,
  count(*) as total
from public.vw_maquinas_painel
group by status_atual
order by status_atual;

-- 9. Sessoes abertas agora
select
  m.nome as maquina,
  c.nome as cliente,
  s.iniciada_em,
  s.status
from public.sessoes s
join public.maquinas m on m.id = s.maquina_id
join public.clientes c on c.id = s.cliente_id
where s.status = 'aberta'
order by s.iniciada_em desc;

-- 10. Ultimas recargas
select
  c.nome as cliente,
  r.tipo,
  r.quantidade_horas,
  r.valor_financeiro,
  r.criado_em
from public.recargas r
left join public.clientes c on c.id = r.cliente_id
order by r.criado_em desc
limit 20;
