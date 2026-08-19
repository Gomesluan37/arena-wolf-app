from datetime import datetime, timedelta, timezone

import pandas as pd

from app.database import supabase
from app.services.schema_compat import as_float, normalize_recarga_record


def obter_dados_mensais():
    trinta_dias_atras = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()

    sessoes = (
        supabase.table("sessoes")
        .select("*")
        .gte("iniciada_em", trinta_dias_atras)
        .execute()
    )
    movimentacoes = (
        supabase.table("movimentacoes")
        .select("*")
        .gte("criado_em", trinta_dias_atras)
        .execute()
    )
    recargas = (
        supabase.table("recargas")
        .select("*")
        .gte("criado_em", trinta_dias_atras)
        .execute()
    )
    maquinas = (
        supabase.table("maquinas")
        .select("id, nome")
        .is_("deleted_at", "null")
        .execute()
    )
    clientes = (
        supabase.table("clientes")
        .select("id, nome")
        .is_("deleted_at", "null")
        .execute()
    )

    sessoes_normalizadas = []
    for sessao in sessoes.data or []:
        item = dict(sessao)
        item["tempo_usado_min"] = as_float(item.get("tempo_usado_min"))
        sessoes_normalizadas.append(item)

    recargas_normalizadas = [normalize_recarga_record(recarga) for recarga in (recargas.data or [])]

    return {
        "sessoes": sessoes_normalizadas,
        "movimentacoes": movimentacoes.data or [],
        "recargas": recargas_normalizadas,
        "maquinas": {maquina["id"]: maquina["nome"] for maquina in (maquinas.data or [])},
        "clientes": {cliente["id"]: cliente["nome"] for cliente in (clientes.data or [])},
    }


def gerar_ranking_maquinas(dados):
    uso = {}
    for sessao in dados["sessoes"]:
        maquina_id = sessao.get("maquina_id")
        if not maquina_id:
            continue
        uso[maquina_id] = uso.get(maquina_id, 0.0) + as_float(sessao.get("tempo_usado_min"))

    ranking = []
    for maquina_id, tempo in uso.items():
        nome = dados["maquinas"].get(maquina_id, f"Maquina {str(maquina_id)[:4]}")
        ranking.append({"nome": nome, "minutos": round(tempo, 1)})

    return sorted(ranking, key=lambda item: item["minutos"], reverse=True)


def gerar_ranking_clientes(dados):
    uso = {}
    for sessao in dados["sessoes"]:
        cliente_id = sessao.get("cliente_id")
        if not cliente_id:
            continue
        uso[cliente_id] = uso.get(cliente_id, 0.0) + (as_float(sessao.get("tempo_usado_min")) / 60.0)

    ranking = []
    for cliente_id, horas in uso.items():
        nome = dados["clientes"].get(cliente_id, "Desconhecido")
        ranking.append({"nome": nome, "horas": round(horas, 1)})

    return sorted(ranking, key=lambda item: item["horas"], reverse=True)


def gerar_financeiro_mensal(dados):
    faturamento = {}
    for movimentacao in dados["movimentacoes"]:
        if movimentacao.get("tipo") != "entrada":
            continue
        data = (movimentacao.get("criado_em") or "")[:10]
        if not data:
            continue
        faturamento[data] = faturamento.get(data, 0.0) + as_float(movimentacao.get("valor"))

    resultado = [{"data": data, "valor": valor} for data, valor in faturamento.items()]
    return sorted(resultado, key=lambda item: item["data"])


def exportar_para_excel(dados, path):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        if dados["movimentacoes"]:
            pd.DataFrame(dados["movimentacoes"]).to_excel(writer, sheet_name="Financeiro", index=False)

        if dados["sessoes"]:
            pd.DataFrame(dados["sessoes"]).to_excel(writer, sheet_name="Uso de Maquinas", index=False)

        if dados["recargas"]:
            pd.DataFrame(dados["recargas"]).to_excel(writer, sheet_name="Recargas", index=False)

    return True
