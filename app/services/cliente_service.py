import re
import unicodedata
from types import SimpleNamespace

import bcrypt

from app.database import supabase
from app.services.caixa_service import registrar_movimentacao
from app.services.recarga_service import registrar_recarga as registrar_recarga_v2
from app.services.schema_compat import as_float, decode_bytea_text, encode_bytea_text, utc_now_iso

PRECO_HORA = 10.0
_DIGITS_ONLY_RE = re.compile(r"\D+")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_EMAIL_COLUMN_AVAILABLE = None
_CLIENT_LOGIN_COLUMNS_AVAILABLE = None


def _somente_digitos(valor: str) -> str:
    return _DIGITS_ONLY_RE.sub("", valor or "")


def _normalizar_texto_busca(valor: str) -> str:
    texto = unicodedata.normalize("NFKD", valor or "")
    texto_sem_acento = "".join(
        caractere for caractere in texto if not unicodedata.combining(caractere)
    )
    return " ".join(texto_sem_acento.lower().split())


def _nome_tokens(nome: str) -> list[str]:
    return [token for token in _normalizar_texto_busca(nome).split(" ") if token]


def _iniciais_nome(nome: str) -> str:
    return "".join(token[0] for token in _nome_tokens(nome))


def _hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _check_password(stored_password: str, raw: str) -> bool:
    if not stored_password or not raw:
        return False
    try:
        return bcrypt.checkpw(raw.encode("utf-8"), stored_password.encode("utf-8"))
    except (TypeError, ValueError):
        return False


def _sanitize_cliente(cliente: dict) -> dict:
    sanitized = dict(cliente)
    sanitized.pop("senha_hash", None)
    return sanitized


def _tokens_correspondem_por_prefixo(termo_tokens: list[str], nome_tokens: list[str]) -> bool:
    if not termo_tokens or not nome_tokens:
        return False

    indice_nome = 0
    for termo_token in termo_tokens:
        encontrou = False
        while indice_nome < len(nome_tokens):
            if nome_tokens[indice_nome].startswith(termo_token):
                encontrou = True
                indice_nome += 1
                break
            indice_nome += 1
        if not encontrou:
            return False

    return True


def _cliente_corresponde_termo(cliente: dict, termo: str) -> bool:
    termo_normalizado = _normalizar_texto_busca(termo)
    if not termo_normalizado:
        return True

    termo_compacto = termo_normalizado.replace(" ", "")
    termo_numerico = _somente_digitos(termo)
    nome_normalizado = _normalizar_texto_busca(cliente.get("nome") or "")
    nome_tokens = _nome_tokens(cliente.get("nome") or "")
    telefone = cliente.get("telefone") or ""
    telefone_numerico = _somente_digitos(telefone)
    telefone_formatado = _normalizar_texto_busca(formatar_telefone_exibicao(telefone))
    email_normalizado = _normalizar_texto_busca(cliente.get("email") or "")

    if termo_normalizado in nome_normalizado:
        return True

    if termo_compacto and termo_compacto in _iniciais_nome(cliente.get("nome") or ""):
        return True

    if _tokens_correspondem_por_prefixo(termo_normalizado.split(), nome_tokens):
        return True

    if termo_numerico and termo_numerico in telefone_numerico:
        return True

    if termo_normalizado in telefone_formatado:
        return True

    if email_normalizado and termo_normalizado in email_normalizado:
        return True

    return False


def _pontuacao_busca_cliente(cliente: dict, termo: str) -> tuple[int, str]:
    termo_normalizado = _normalizar_texto_busca(termo)
    termo_compacto = termo_normalizado.replace(" ", "")
    termo_numerico = _somente_digitos(termo)
    nome_normalizado = _normalizar_texto_busca(cliente.get("nome") or "")
    nome_tokens = _nome_tokens(cliente.get("nome") or "")
    iniciais = _iniciais_nome(cliente.get("nome") or "")
    telefone_numerico = _somente_digitos(cliente.get("telefone") or "")
    email_normalizado = _normalizar_texto_busca(cliente.get("email") or "")

    if not termo_normalizado:
        return (99, nome_normalizado)

    if nome_normalizado.startswith(termo_normalizado):
        return (0, nome_normalizado)

    if termo_compacto and iniciais.startswith(termo_compacto):
        return (1, nome_normalizado)

    if _tokens_correspondem_por_prefixo(termo_normalizado.split(), nome_tokens):
        return (2, nome_normalizado)

    if termo_normalizado in nome_normalizado:
        return (3, nome_normalizado)

    if termo_numerico and telefone_numerico.startswith(termo_numerico):
        return (4, nome_normalizado)

    if termo_numerico and termo_numerico in telefone_numerico:
        return (5, nome_normalizado)

    if email_normalizado.startswith(termo_normalizado):
        return (6, nome_normalizado)

    return (7, nome_normalizado)


def normalizar_nome_cliente(nome: str) -> str:
    nome_limpo = " ".join((nome or "").split())
    if len(nome_limpo) < 3:
        raise ValueError("Informe um nome valido para o cliente.")
    return nome_limpo


def normalizar_telefone(telefone: str, *, obrigatorio: bool = False) -> str:
    telefone_limpo = _somente_digitos(telefone)

    while telefone_limpo.startswith("0") and len(telefone_limpo) > 11:
        telefone_limpo = telefone_limpo[1:]

    if not telefone_limpo:
        if obrigatorio:
            raise ValueError("Informe o telefone/WhatsApp com DDD.")
        return ""

    if len(telefone_limpo) in (10, 11):
        telefone_limpo = f"55{telefone_limpo}"

    if telefone_limpo.startswith("55") and len(telefone_limpo) in (12, 13):
        return telefone_limpo

    raise ValueError("Telefone invalido. Use DDD + numero, por exemplo: 11999998888.")


def normalizar_email(email: str, *, obrigatorio: bool = False) -> str:
    email_limpo = (email or "").strip().lower()
    if not email_limpo:
        if obrigatorio:
            raise ValueError("Informe um email valido.")
        return ""

    if not _EMAIL_RE.match(email_limpo):
        raise ValueError("Email invalido.")

    return email_limpo


def normalizar_usuario_cliente(usuario: str) -> str:
    usuario_limpo = _normalizar_texto_busca(usuario).replace(" ", ".")
    usuario_limpo = re.sub(r"[^a-z0-9._-]+", "", usuario_limpo)
    if len(usuario_limpo) < 3:
        raise ValueError("Usuario do cliente deve ter ao menos 3 caracteres.")
    return usuario_limpo


def sugerir_usuario_cliente(nome: str, telefone: str = "") -> str:
    base = _normalizar_texto_busca(nome).replace(" ", ".")
    base = re.sub(r"[^a-z0-9._-]+", "", base).strip(".")
    if len(base) < 3:
        base = "cliente"

    digitos = _somente_digitos(telefone)
    sufixo = digitos[-4:] if len(digitos) >= 4 else ""
    usuario = f"{base}.{sufixo}" if sufixo else base
    return normalizar_usuario_cliente(usuario)


def formatar_telefone_exibicao(telefone: str) -> str:
    if not telefone:
        return "Sem telefone"

    try:
        telefone_limpo = normalizar_telefone(telefone)
    except ValueError:
        return telefone.strip() if telefone.strip() else "Sem telefone"

    numero_local = telefone_limpo[2:]
    if len(numero_local) == 11:
        return f"+55 ({numero_local[:2]}) {numero_local[2:7]}-{numero_local[7:]}"
    if len(numero_local) == 10:
        return f"+55 ({numero_local[:2]}) {numero_local[2:6]}-{numero_local[6:]}"
    return f"+{telefone_limpo}"


def _validar_valor_nao_negativo(valor: float, campo: str) -> None:
    if valor < 0:
        raise ValueError(f"{campo} nao pode ser negativo.")


def clientes_tem_coluna_email(force_refresh: bool = False) -> bool:
    global _EMAIL_COLUMN_AVAILABLE

    if _EMAIL_COLUMN_AVAILABLE is not None and not force_refresh:
        return _EMAIL_COLUMN_AVAILABLE

    try:
        supabase.table("clientes").select("email").limit(1).execute()
        _EMAIL_COLUMN_AVAILABLE = True
    except Exception:
        _EMAIL_COLUMN_AVAILABLE = False

    return _EMAIL_COLUMN_AVAILABLE


def clientes_tem_colunas_login(force_refresh: bool = False) -> bool:
    global _CLIENT_LOGIN_COLUMNS_AVAILABLE

    if _CLIENT_LOGIN_COLUMNS_AVAILABLE is not None and not force_refresh:
        return _CLIENT_LOGIN_COLUMNS_AVAILABLE

    try:
        supabase.table("clientes").select("usuario, senha_hash, senha_algoritmo, ultimo_login_em").limit(1).execute()
        _CLIENT_LOGIN_COLUMNS_AVAILABLE = True
    except Exception:
        _CLIENT_LOGIN_COLUMNS_AVAILABLE = False

    return _CLIENT_LOGIN_COLUMNS_AVAILABLE


def _buscar_cliente_duplicado_por_telefone(telefone_normalizado: str, cliente_id_ignorado: str | None = None):
    if not telefone_normalizado:
        return None

    res = listar_clientes()
    clientes = res.data if res and res.data else []
    for cliente in clientes:
        if cliente.get("id") == cliente_id_ignorado:
            continue

        telefone_existente = cliente.get("telefone") or ""
        if not telefone_existente:
            continue

        try:
            telefone_existente = normalizar_telefone(telefone_existente)
        except ValueError:
            telefone_existente = _somente_digitos(telefone_existente)

        if telefone_existente == telefone_normalizado:
            return cliente

    return None


def _buscar_cliente_duplicado_por_email(email_normalizado: str, cliente_id_ignorado: str | None = None):
    if not email_normalizado:
        return None

    res = listar_clientes()
    clientes = res.data if res and res.data else []
    for cliente in clientes:
        if cliente.get("id") == cliente_id_ignorado:
            continue

        email_existente = normalizar_email(cliente.get("email") or "")
        if email_existente and email_existente == email_normalizado:
            return cliente

    return None


def _buscar_cliente_duplicado_por_usuario(usuario_normalizado: str, cliente_id_ignorado: str | None = None):
    if not usuario_normalizado or not clientes_tem_colunas_login():
        return None

    res = listar_clientes()
    clientes = res.data if res and res.data else []
    for cliente in clientes:
        if cliente.get("id") == cliente_id_ignorado:
            continue
        if (cliente.get("usuario") or "").strip().lower() == usuario_normalizado:
            return cliente

    return None


def _montar_payload_cliente(
    nome: str,
    telefone: str,
    email: str = "",
    saldo_horas: float = 0,
    saldo_dinheiro: float = 0,
    *,
    usuario: str = "",
    senha: str = "",
    cliente_id_ignorado: str | None = None,
    telefone_obrigatorio: bool = False,
) -> dict:
    nome_limpo = normalizar_nome_cliente(nome)
    telefone_limpo = normalizar_telefone(telefone, obrigatorio=telefone_obrigatorio)
    email_limpo = normalizar_email(email)
    saldo_horas = float(saldo_horas or 0)
    saldo_dinheiro = float(saldo_dinheiro or 0)

    _validar_valor_nao_negativo(saldo_horas, "Saldo de horas")
    _validar_valor_nao_negativo(saldo_dinheiro, "Saldo em dinheiro")

    cliente_duplicado = _buscar_cliente_duplicado_por_telefone(telefone_limpo, cliente_id_ignorado)
    if cliente_duplicado:
        raise ValueError(
            f"Ja existe um cliente com este telefone: {cliente_duplicado.get('nome', 'Sem nome')}."
        )

    tem_coluna_email = clientes_tem_coluna_email()
    if email_limpo and not tem_coluna_email:
        raise ValueError("O banco ainda nao possui a coluna email. Execute a migracao SQL antes de usar este campo.")

    cliente_email_duplicado = _buscar_cliente_duplicado_por_email(email_limpo, cliente_id_ignorado)
    if cliente_email_duplicado:
        raise ValueError(
            f"Ja existe um cliente com este email: {cliente_email_duplicado.get('nome', 'Sem nome')}."
        )

    payload = {
        "nome": nome_limpo,
        "telefone": telefone_limpo,
        "saldo_horas": saldo_horas,
        "saldo_dinheiro": saldo_dinheiro,
    }
    if tem_coluna_email:
        payload["email"] = email_limpo or None

    if clientes_tem_colunas_login():
        usuario_limpo = normalizar_usuario_cliente(usuario or sugerir_usuario_cliente(nome_limpo, telefone_limpo))
        cliente_usuario_duplicado = _buscar_cliente_duplicado_por_usuario(usuario_limpo, cliente_id_ignorado)
        if cliente_usuario_duplicado:
            raise ValueError(
                f"Ja existe um cliente com este usuario: {cliente_usuario_duplicado.get('nome', 'Sem nome')}."
            )

        payload["usuario"] = usuario_limpo
        if senha:
            if len(senha.strip()) < 4:
                raise ValueError("Senha do cliente deve ter ao menos 4 caracteres.")
            payload["senha_hash"] = encode_bytea_text(_hash_password(senha.strip()))
            payload["senha_algoritmo"] = "bcrypt"
    return payload


def criar_cliente(
    nome: str,
    telefone: str,
    email: str = "",
    saldo_horas: float = 0,
    saldo_dinheiro: float = 0,
    usuario: str = "",
    senha: str = "",
):
    payload = _montar_payload_cliente(
        nome,
        telefone,
        email,
        saldo_horas,
        saldo_dinheiro,
        usuario=usuario,
        senha=senha,
        telefone_obrigatorio=True,
    )
    if clientes_tem_colunas_login() and not payload.get("senha_hash"):
        raise ValueError("Informe uma senha para o login do cliente.")
    return supabase.table("clientes").insert(payload).execute()


def listar_clientes():
    return (
        supabase.table("clientes")
        .select("*")
        .is_("deleted_at", "null")
        .order("nome")
        .execute()
    )


def filtrar_clientes_por_termo(clientes: list[dict], termo: str, limite: int | None = None) -> list[dict]:
    termo_limpo = " ".join((termo or "").split())
    filtrados = [cliente for cliente in (clientes or []) if _cliente_corresponde_termo(cliente, termo_limpo)]
    filtrados.sort(key=lambda cliente: _pontuacao_busca_cliente(cliente, termo_limpo))

    if limite is not None:
        return filtrados[:limite]

    return filtrados


def buscar_clientes_por_nome(termo: str):
    termo_limpo = " ".join((termo or "").split())
    if not termo_limpo:
        return listar_clientes()

    res = listar_clientes()
    clientes = res.data if res and res.data else []
    filtrados = filtrar_clientes_por_termo(clientes, termo_limpo)

    return SimpleNamespace(data=filtrados)


def buscar_cliente_por_id(cliente_id: str):
    return (
        supabase.table("clientes")
        .select("*")
        .eq("id", cliente_id)
        .is_("deleted_at", "null")
        .single()
        .execute()
    )


def atualizar_cliente(cliente_id: str, data: dict):
    cliente_atual = buscar_cliente_por_id(cliente_id)
    cliente_atual_data = cliente_atual.data or {}
    telefone_atual = cliente_atual_data.get("telefone") or ""
    email_atual = cliente_atual_data.get("email") or ""
    telefone_novo = data.get("telefone", telefone_atual)

    payload = _montar_payload_cliente(
        data.get("nome", cliente_atual_data.get("nome", "")),
        telefone_novo,
        data.get("email", email_atual),
        data.get("saldo_horas", cliente_atual_data.get("saldo_horas", 0)),
        data.get("saldo_dinheiro", cliente_atual_data.get("saldo_dinheiro", 0)),
        usuario=data.get("usuario", cliente_atual_data.get("usuario", "")),
        senha=data.get("senha", ""),
        cliente_id_ignorado=cliente_id,
        telefone_obrigatorio=bool(_somente_digitos(telefone_atual)),
    )
    return (
        supabase.table("clientes")
        .update(payload)
        .eq("id", cliente_id)
        .is_("deleted_at", "null")
        .execute()
    )


def autenticar_cliente(usuario: str, senha: str):
    usuario_limpo = normalizar_usuario_cliente(usuario)
    senha_limpa = senha or ""
    if not senha_limpa:
        return None

    if not clientes_tem_colunas_login():
        raise RuntimeError("Login de cliente ainda nao esta habilitado no banco. Execute a migracao de clientes.")

    res = (
        supabase.table("clientes")
        .select("*")
        .eq("usuario", usuario_limpo)
        .is_("deleted_at", "null")
        .limit(1)
        .execute()
    )
    if not res.data:
        return None

    cliente = res.data[0]
    senha_hash = decode_bytea_text(cliente.get("senha_hash"))
    if not _check_password(senha_hash, senha_limpa):
        return None

    (
        supabase.table("clientes")
        .update({"ultimo_login_em": utc_now_iso()})
        .eq("id", cliente["id"])
        .execute()
    )
    return _sanitize_cliente(cliente)


def obter_conta_cliente(cliente_id: str):
    cliente = buscar_cliente_por_id(cliente_id)
    if not cliente.data:
        return None
    return _sanitize_cliente(cliente.data)


def excluir_cliente(cliente_id: str):
    return (
        supabase.table("clientes")
        .update({"deleted_at": utc_now_iso()})
        .eq("id", cliente_id)
        .is_("deleted_at", "null")
        .execute()
    )


def adicionar_saldo_horas(cliente_id: str, horas: float, funcionario: str = "Sistema"):
    horas_normalizadas = round(as_float(horas), 2)
    if horas_normalizadas <= 0:
        raise ValueError("Informe uma quantidade de horas maior que zero.")

    cliente = buscar_cliente_por_id(cliente_id)
    cliente_data = cliente.data or {}
    saldo_atual = as_float(cliente_data.get("saldo_horas"))
    novo_saldo = round(saldo_atual + horas_normalizadas, 2)
    valor_financeiro = round(horas_normalizadas * PRECO_HORA, 2)

    resultado = (
        supabase.table("clientes")
        .update({"saldo_horas": novo_saldo})
        .eq("id", cliente_id)
        .is_("deleted_at", "null")
        .execute()
    )

    try:
        recarga = registrar_recarga_v2(
            cliente_id,
            "horas",
            horas_normalizadas,
            funcionario=funcionario,
            descricao=f"Venda direta de horas para {cliente_data.get('nome', 'cliente')}",
            valor_financeiro=valor_financeiro,
        )
        recarga_id = recarga.data[0]["id"] if recarga and recarga.data else None
        registrar_movimentacao(
            tipo="entrada",
            categoria="recarga",
            valor=valor_financeiro,
            descricao=f"Venda direta de horas ({horas_normalizadas}h) - {cliente_data.get('nome', 'Cliente')}",
            funcionario=funcionario,
            cliente_id=cliente_id,
            recarga_id=recarga_id,
        )
    except Exception as exc:
        print(f"Aviso: saldo de horas atualizado, mas falhou o historico financeiro: {exc}")

    return resultado


def adicionar_saldo_dinheiro(cliente_id: str, valor: float, funcionario: str = "Sistema"):
    valor_normalizado = round(as_float(valor), 2)
    if valor_normalizado <= 0:
        raise ValueError("Informe um valor maior que zero.")

    cliente = buscar_cliente_por_id(cliente_id)
    cliente_data = cliente.data or {}
    saldo_atual = as_float(cliente_data.get("saldo_dinheiro"))
    novo_saldo = round(saldo_atual + valor_normalizado, 2)

    resultado = (
        supabase.table("clientes")
        .update({"saldo_dinheiro": novo_saldo})
        .eq("id", cliente_id)
        .is_("deleted_at", "null")
        .execute()
    )

    try:
        recarga = registrar_recarga_v2(
            cliente_id,
            "dinheiro",
            valor_normalizado,
            funcionario=funcionario,
            descricao=f"Recarga de saldo para {cliente_data.get('nome', 'cliente')}",
        )
        recarga_id = recarga.data[0]["id"] if recarga and recarga.data else None
        registrar_movimentacao(
            tipo="entrada",
            categoria="recarga",
            valor=valor_normalizado,
            descricao=f"Recarga de saldo - {cliente_data.get('nome', 'Cliente')}",
            funcionario=funcionario,
            cliente_id=cliente_id,
            recarga_id=recarga_id,
        )
    except Exception as exc:
        print(f"Aviso: saldo em dinheiro atualizado, mas falhou o historico financeiro: {exc}")

    return resultado


def comprar_horas_com_saldo(cliente_id: str, horas: float):
    horas_normalizadas = round(as_float(horas), 2)
    if horas_normalizadas <= 0:
        raise ValueError("Informe uma quantidade de horas maior que zero.")

    preco_total = round(horas_normalizadas * PRECO_HORA, 2)
    cliente = buscar_cliente_por_id(cliente_id)
    cliente_data = cliente.data or {}
    saldo_din_atual = as_float(cliente_data.get("saldo_dinheiro"))
    saldo_horas_atual = as_float(cliente_data.get("saldo_horas"))

    if saldo_din_atual < preco_total:
        raise ValueError(
            f"Saldo insuficiente (R$ {saldo_din_atual:.2f}). Necessario R$ {preco_total:.2f}."
        )

    resultado = (
        supabase.table("clientes")
        .update(
            {
                "saldo_dinheiro": round(saldo_din_atual - preco_total, 2),
                "saldo_horas": round(saldo_horas_atual + horas_normalizadas, 2),
            }
        )
        .eq("id", cliente_id)
        .is_("deleted_at", "null")
        .execute()
    )

    try:
        registrar_recarga_v2(
            cliente_id,
            "horas_por_saldo",
            horas_normalizadas,
            descricao=f"Conversao de saldo para horas - {cliente_data.get('nome', 'Cliente')}",
            valor_financeiro=preco_total,
        )
    except Exception as exc:
        print(f"Aviso: conversao registrada no saldo do cliente, mas falhou o historico: {exc}")

    return resultado
