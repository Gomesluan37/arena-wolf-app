from types import SimpleNamespace

from app.database import automacoes_externas_habilitadas, supabase
from app.services.schema_compat import as_float, normalize_machine_record, parse_datetime, utc_now_iso
from app.services.telegram_alert_service import enviar_alerta_nova_locacao_telegram
from app.services.whatsapp_alert_service import enfileirar_alerta_nova_locacao


def _buscar_estado_maquina(maquina_id: str) -> dict | None:
    res = (
        supabase.table("vw_maquinas_estado_atual")
        .select("*")
        .eq("maquina_id", maquina_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        return None
    return normalize_machine_record(res.data[0])


def listar_maquinas():
    res = supabase.table("vw_maquinas_estado_atual").select("*").order("nome").execute()
    maquinas = [normalize_machine_record(maquina) for maquina in (res.data or [])]
    return SimpleNamespace(data=maquinas)


def obter_status_maquina(maquina_nome: str | None = None, maquina_id: str | None = None) -> dict:
    maquinas = listar_maquinas().data or []
    termo_nome = (maquina_nome or "").strip().lower()
    termo_id = (maquina_id or "").strip()

    maquina = None
    for item in maquinas:
        if termo_id and item.get("id") == termo_id:
            maquina = item
            break
        if termo_nome and (item.get("nome") or "").strip().lower() == termo_nome:
            maquina = item
            break

    if not maquina:
        raise ValueError("Maquina nao encontrada.")

    status = (maquina.get("status") or "livre").lower()
    cliente_id = maquina.get("cliente_id")
    inicio = maquina.get("inicio")
    cliente = None
    saldo_horas = 0.0
    tempo_usado_horas = 0.0
    saldo_restante_horas = 0.0

    if status == "ocupada" and cliente_id:
        try:
            res_cliente = (
                supabase.table("clientes")
                .select("id, nome, usuario, telefone, email, saldo_horas, saldo_dinheiro")
                .eq("id", cliente_id)
                .is_("deleted_at", "null")
                .limit(1)
                .execute()
            )
            cliente = (res_cliente.data or [None])[0]
            saldo_horas = as_float(cliente.get("saldo_horas")) if cliente else 0.0
        except Exception:
            cliente = None
            saldo_horas = 0.0

        inicio_dt = parse_datetime(inicio)
        if inicio_dt:
            from datetime import datetime, timezone

            tempo_usado_horas = max(0.0, (datetime.now(timezone.utc) - inicio_dt).total_seconds() / 3600)
        saldo_restante_horas = max(0.0, saldo_horas - tempo_usado_horas)

    return {
        "maquina": {
            "id": maquina.get("id"),
            "nome": maquina.get("nome"),
            "tipo": maquina.get("tipo"),
            "status": status,
            "status_operacional": maquina.get("status_operacional"),
        },
        "cliente": cliente,
        "inicio": inicio,
        "tempo_usado_horas": round(tempo_usado_horas, 4),
        "saldo_horas": round(saldo_horas, 2),
        "saldo_restante_horas": round(saldo_restante_horas, 4),
    }


def iniciar_sessao(cliente_id, maquina_id):
    maquina = _buscar_estado_maquina(maquina_id)
    if not maquina:
        raise ValueError("Maquina nao encontrada.")

    if maquina.get("status") == "ocupada":
        raise ValueError("Esta maquina ja possui uma sessao em andamento.")

    if maquina.get("status_operacional") != "disponivel":
        raise ValueError(f"Maquina indisponivel para uso: {maquina.get('status_operacional')}.")

    iniciada_em = utc_now_iso()
    resultado = (
        supabase.table("sessoes")
        .insert(
            {
                "cliente_id": cliente_id,
                "maquina_id": maquina_id,
                "iniciada_em": iniciada_em,
                "status": "aberta",
                "valor_cobrado": 0,
            }
        )
        .execute()
    )

    cliente_nome = "Cliente"
    try:
        cliente = (
            supabase.table("clientes")
            .select("nome, saldo_horas")
            .eq("id", cliente_id)
            .is_("deleted_at", "null")
            .limit(1)
            .execute()
        )
        cliente_data = (cliente.data or [{}])[0]
        cliente_nome = cliente_data.get("nome") or "Cliente"
        saldo_horas_inicial = float(cliente_data.get("saldo_horas") or 0)
    except Exception:
        cliente_nome = "Cliente"
        saldo_horas_inicial = 0.0

    if automacoes_externas_habilitadas():
        try:
            enfileirar_alerta_nova_locacao(
                maquina_nome=maquina.get("nome") or "Maquina",
                maquina_tipo=maquina.get("tipo") or "Equipamento",
                cliente_nome=cliente_nome,
                saldo_horas_inicial=saldo_horas_inicial,
                inicio_iso=iniciada_em,
            )
        except Exception as exc:
            print(f"Aviso: sessao iniciada, mas falhou o alerta de WhatsApp: {exc}")

        try:
            telegram_result = enviar_alerta_nova_locacao_telegram(
                maquina_nome=maquina.get("nome") or "Maquina",
                maquina_tipo=maquina.get("tipo") or "Equipamento",
                cliente_nome=cliente_nome,
                saldo_horas_inicial=saldo_horas_inicial,
                inicio_iso=iniciada_em,
            )
            if telegram_result.get("failed"):
                falhas = [
                    item.get("error", "falha desconhecida")
                    for item in telegram_result.get("items", [])
                    if item.get("status") == "failed"
                ]
                detalhe = "; ".join(falhas[:3]) if falhas else "sem detalhe adicional"
                print(f"Aviso: sessao iniciada, mas houve falha no alerta de Telegram: {detalhe}")
        except Exception as exc:
            print(f"Aviso: sessao iniciada, mas falhou o alerta de Telegram: {exc}")

    return resultado


