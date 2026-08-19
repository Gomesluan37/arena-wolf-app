import customtkinter as ctk
import sys
try:
    import winsound
except ImportError:  # pragma: no cover - winsound is Windows-only
    winsound = None
import threading
from tkinter import messagebox
from datetime import datetime, timezone
from pathlib import Path


if __name__ == "__main__" and __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.cliente_service import (
    listar_clientes, criar_cliente, buscar_clientes_por_nome,
    buscar_cliente_por_id as buscar_cliente_service_por_id,
    atualizar_cliente, adicionar_saldo_horas, adicionar_saldo_dinheiro,
    excluir_cliente, comprar_horas_com_saldo, filtrar_clientes_por_termo,
    PRECO_HORA, formatar_telefone_exibicao, sugerir_usuario_cliente
)
from app.services.sessao_service import listar_maquinas, iniciar_sessao
from app.services.encerrar_sessao_service import encerrar_sessao
from app.services.recarga_service import listar_recargas_por_cliente
from app.services.caixa_service import (
    registrar_movimentacao, listar_movimentacoes_hoje, obter_resumo_hoje
)
from app.services.auth_service import (
    autenticar_usuario, criar_funcionario_inicial,
    listar_funcionarios, criar_novo_funcionario, excluir_funcionario
)
from app.services.report_service import (
    obter_dados_mensais, gerar_ranking_maquinas, gerar_ranking_clientes,
    gerar_financeiro_mensal, exportar_para_excel
)
from app.services.schema_compat import parse_datetime
from app.services.wolf_lock_service import (
    enfileirar_comando_seguranca,
    ensure_security_row,
    listar_status_seguranca,
)

MODO_SIMPLES = True


class DashboardApp(ctk.CTk):
    def __init__(self, funcionario):
        super().__init__()

        self.funcionario_atual = funcionario

        self.title(f"ARENA WOLF - {funcionario.get('nome')}")
        self.geometry("1400x800")
        self.configure(fg_color="#081225")

        self._loading_data = False
        self._loading_label = None
        self._original_title = self.title()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.clientes_cache = []
        self.maquinas_cache = []
        self.cards_refs = {}
        self.maquinas_encerrando = set()
        self.alertas_disparados = {} # machine_id -> set([10, 5, 1])
        self.termo_busca = ""
        self.filtro_tipo = "Todos"

        self._montar_topo()
        self._montar_grid()

        self.carregar_dados()
        self.atualizar_cronometros()

    def _run_task(self, func, *, on_done=None):
        def worker():
            try:
                result = func()
            except Exception as exc:
                if on_done:
                    self.after(0, lambda: on_done(None, exc))
                else:
                    self.after(0, lambda: messagebox.showerror("Erro", str(exc)))
            else:
                if on_done:
                    self.after(0, lambda: on_done(result, None))
        threading.Thread(target=worker, daemon=True).start()

    def _montar_topo(self):
        topo = ctk.CTkFrame(self, fg_color="#0b1730", corner_radius=12)
        topo.pack(fill="x", padx=15, pady=15)

        titulo = ctk.CTkLabel(
            topo,
            text="🐺 ARENA WOLF",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="white"
        )
        titulo.pack(side="left", padx=15, pady=15)

        # Controles de Filtro
        frame_filtros = ctk.CTkFrame(topo, fg_color="transparent")
        frame_filtros.pack(side="left", padx=20)

        self.entry_busca = ctk.CTkEntry(
            frame_filtros, 
            placeholder_text="🔍 Buscar máquina...",
            width=220,
            height=35,
            border_width=1,
            fg_color="#1e293b"
        )
        self.entry_busca.pack(side="left", padx=5)
        self.entry_busca.bind("<KeyRelease>", self._on_busca_changed)

        self.combo_tipo = ctk.CTkComboBox(
            frame_filtros,
            values=["Todos", "PC", "PS5"],
            command=self._on_filtro_changed,
            width=100,
            height=35
        )
        self.combo_tipo.set("Todos")
        self.combo_tipo.pack(side="left", padx=5)

        pode_ver_relatorios = self.funcionario_atual.get("cargo") == "admin"

        botoes = ctk.CTkFrame(topo, fg_color="transparent")
        botoes.pack(side="right", padx=15, pady=10)

        btn_novo_cliente = ctk.CTkButton(
            botoes,
            text="Novo Cliente",
            command=self.abrir_janela_cadastro_cliente,
            fg_color="#22c55e",
            hover_color="#16a34a",
            width=140
        )
        btn_novo_cliente.pack(side="left", padx=6)

        btn_atualizar = ctk.CTkButton(
            botoes,
            text="Atualizar",
            command=self.carregar_dados,
            fg_color="#3b82f6",
            hover_color="#2563eb",
            width=120
        )
        btn_atualizar.pack(side="left", padx=6)

        btn_seguranca = ctk.CTkButton(
            botoes,
            text="Seguranca Windows",
            command=self.abrir_janela_seguranca_windows,
            fg_color="#0f766e" if pode_ver_relatorios else "#475569",
            hover_color="#0d5f59" if pode_ver_relatorios else "#475569",
            state="normal" if pode_ver_relatorios else "disabled",
            width=170
        )
        btn_seguranca.pack(side="left", padx=6)

        btn_gerenciar = ctk.CTkButton(
            botoes,
            text="Gerenciar Clientes",
            command=self.abrir_janela_gerenciar_clientes,
            fg_color="#8b5cf6",
            hover_color="#7c3aed",
            width=160
        )
        btn_gerenciar.pack(side="left", padx=6)

        btn_caixa = ctk.CTkButton(
            botoes,
            text="💰 Caixa",
            command=self.abrir_janela_caixa,
            fg_color="#10b981",
            hover_color="#059669",
            width=140
        )
        if not MODO_SIMPLES:
            btn_caixa.pack(side="left", padx=6)

        # Restrição administrativa nos relatórios
        btn_relatorios = ctk.CTkButton(
            botoes,
            text="📊 Relatórios",
            command=self.abrir_janela_relatorios,
            fg_color="#f59e0b" if pode_ver_relatorios else "#475569",
            hover_color="#d97706" if pode_ver_relatorios else "#475569",
            state="normal" if pode_ver_relatorios else "disabled",
            width=140
        )
        if not MODO_SIMPLES:
            btn_relatorios.pack(side="left", padx=6)

        btn_funcionarios = ctk.CTkButton(
            botoes,
            text="👥 Funcionários",
            command=self.abrir_janela_funcionarios,
            fg_color="#6366f1" if pode_ver_relatorios else "#475569", # Roxo para combinar com gestão
            hover_color="#4f46e5" if pode_ver_relatorios else "#475569",
            state="normal" if pode_ver_relatorios else "disabled",
            width=140
        )
        if not MODO_SIMPLES:
            btn_funcionarios.pack(side="left", padx=6)

        # Badge do Usuário
        ctk.CTkLabel(
            topo, 
            text=f"👤 {self.funcionario_atual.get('nome')}", 
            font=("Arial", 12, "italic"),
            text_color="#94a3b8"
        ).pack(side="right", padx=10)

    def _montar_grid(self):
        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.pack(fill="both", expand=True, padx=15, pady=(0, 15))

    def carregar_dados(self):
        """Busca dados no banco e renderiza os cards filtrados."""
        if self._loading_data:
            return
        self._loading_data = True
        self.cards_refs.clear()
        for widget in self.container.winfo_children():
            widget.destroy()

        self._show_loading_placeholder()

        self._run_task(self._fetch_dados, on_done=self._on_dados_carregados)

    def _fetch_dados(self):
        res_clientes = listar_clientes()
        res_maquinas = listar_maquinas()
        return res_clientes, res_maquinas

    def _on_dados_carregados(self, result, error):
        self._loading_data = False
        if error:
            self._clear_loading_placeholder()
            messagebox.showerror("Erro ao carregar dados", str(error))
            return

        res_clientes, res_maquinas = result

        self.clientes_cache = res_clientes.data if res_clientes and res_clientes.data else []
        self.maquinas_cache = res_maquinas.data if res_maquinas and res_maquinas.data else []

        self._render_cards()

    def _render_cards(self):
        self.cards_refs.clear()
        for widget in self.container.winfo_children():
            widget.destroy()

        self._clear_loading_placeholder()

        maquinas_filtradas = [
            m for m in self.maquinas_cache
            if (self.termo_busca.lower() in m.get("nome", "").lower()) and
               (self.filtro_tipo == "Todos" or m.get("tipo", "PC").upper() == self.filtro_tipo.upper())
        ] if self.maquinas_cache else []

        if not maquinas_filtradas:
            ctk.CTkLabel(
                self.container,
                text="Nenhuma máquina cadastrada ou filtro sem resultados.",
                font=ctk.CTkFont(size=16),
                text_color="#94a3b8"
            ).grid(row=0, column=0, columnspan=5, pady=40)
            return

        colunas = 5
        for i, maquina in enumerate(maquinas_filtradas):
            linha = i // colunas
            coluna = i % colunas
            card = self._criar_card_maquina(maquina)
            card.grid(row=linha, column=coluna, padx=8, pady=8, sticky="nsew")

        for c in range(colunas):
            self.container.grid_columnconfigure(c, weight=1)

    def _show_loading_placeholder(self):
        if self._loading_label:
            return
        self._loading_label = ctk.CTkLabel(
            self.container,
            text="Carregando máquinas e clientes...",
            font=ctk.CTkFont(size=16),
            text_color="#94a3b8"
        )
        self._loading_label.grid(row=0, column=0, columnspan=5, pady=60)

    def _clear_loading_placeholder(self):
        if self._loading_label:
            self._loading_label.destroy()
            self._loading_label = None

    def _on_busca_changed(self, event):
        self.termo_busca = self.entry_busca.get()
        self.carregar_dados()

    def _on_filtro_changed(self, escolha):
        self.filtro_tipo = escolha
        self.carregar_dados()

    def atualizar_cronometros(self):
        try:
            for maquina in self.maquinas_cache:
                maquina_id = maquina["id"]
                refs = self.cards_refs.get(maquina_id)

                if not refs:
                    continue

                status = maquina.get("status", "livre")
                inicio = maquina.get("inicio")
                cliente_id = maquina.get("cliente_id")

                if status == "ocupada" and inicio and cliente_id:
                    # Verificar se ainda esta na lista de cache (evita processar maq ja liberada)
                    corrente = next((m for m in self.maquinas_cache if m["id"] == maquina_id), None)
                    if not corrente or corrente.get("status") != "ocupada":
                        continue

                    cliente = self._buscar_cliente_por_id(cliente_id)
                    saldo_inicial = float(cliente.get("saldo_horas") or 0) if cliente else 0.0

                    tempo_horas = self._calcular_tempo_horas(inicio)
                    saldo_restante_horas = max(0.0, saldo_inicial - tempo_horas)

                    refs["tempo_label"].configure(
                        text=self._formatar_hms(saldo_restante_horas)
                    )
                    refs["saldo_label"].configure(
                        text=f"Usado: {self._formatar_hms(tempo_horas)}"
                    )

                    # Alertar tempo baixo (10, 5, 1 min)
                    minutos_restantes = round(saldo_restante_horas * 60, 2)
                    self._verificar_alertas(maquina_id, maquina.get("nome", "PC"), minutos_restantes, refs)

                    if saldo_restante_horas <= 0:
                        refs["saldo_label"].configure(text_color="#ff4d4d")
                        refs["card_frame"].configure(fg_color="#7f1d1d")
                        refs["led"].configure(text_color="#ef4444")

                        if maquina_id not in self.maquinas_encerrando:
                            self.maquinas_encerrando.add(maquina_id)
                            self._auto_encerrar(maquina_id, maquina.get("nome", "Máquina"))
                    else:
                        refs["saldo_label"].configure(text_color="#94a3b8")
                else:
                    # Limpar alertas ao liberar
                    if maquina_id in self.alertas_disparados:
                        del self.alertas_disparados[maquina_id]

                    refs["status_label"].configure(text="LIVRE", text_color="white")
                    refs["led"].configure(text_color="#22c55e") # Verde
                    refs["card_frame"].configure(fg_color="#14532d") # Verde escuro
                    refs["cliente_label"].configure(text="👤 -")
                    refs["tempo_label"].configure(text="00:00:00", text_color="#facc15")
                    refs["saldo_label"].configure(text="Consumido: -", text_color="#94a3b8")

        except Exception as e:
            print(f"Erro ao atualizar cronômetros: {e}")

        self.after(1000, self.atualizar_cronometros)

    def _auto_encerrar(self, maquina_id, maquina_nome):
        # Limpar alertas
        if maquina_id in self.alertas_disparados:
            del self.alertas_disparados[maquina_id]
        
        # Verificar novamente antes de disparar
        try:
            resultado = encerrar_sessao(maquina_id)

            # Notificar apenas se houve um encerramento real
            if "aviso" not in resultado:
                self.carregar_dados()
                self.after(
                    100,
                    lambda: messagebox.showwarning(
                        "Saldo encerrado",
                        f"{maquina_nome} foi encerrada automaticamente.\n"
                        f"Saldo restante: {self._formatar_hms(resultado.get('saldo_restante', 0))}"
                    )
                )
        except Exception as e:
            print(f"Erro no auto-encerramento de {maquina_nome}: {e}")
        finally:
            if maquina_id in self.maquinas_encerrando:
                self.maquinas_encerrando.remove(maquina_id)

    def _criar_card_maquina(self, maquina):
        status = maquina.get("status", "livre")
        nome = maquina.get("nome", "PC")
        tipo = maquina.get("tipo", "PC")
        cliente_id = maquina.get("cliente_id")
        inicio = maquina.get("inicio")

        # Cores Premium
        bg_card = "#14532d" if status == "livre" else "#7f1d1d" # Verde/Vermelho escuro
        led_status = "#22c55e" if status == "livre" else "#ef4444"
        texto_status = "LIVRE" if status == "livre" else "OCUPADO"

        # Frame Principal (Slim)
        frame = ctk.CTkFrame(self.container, fg_color=bg_card, corner_radius=12, width=230, height=190)
        frame.grid_propagate(False)

        # Header: Nome + Tipo
        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 0))

        icone = "🖥️" if tipo.upper() == "PC" else "🎮"
        lbl_nome = ctk.CTkLabel(header, text=f"{icone} {nome}", font=ctk.CTkFont(size=18, weight="bold"), text_color="white")
        lbl_nome.pack(side="left")

        lbl_tipo = ctk.CTkLabel(header, text=tipo.upper(), font=ctk.CTkFont(size=11), text_color="#94a3b8")
        lbl_tipo.pack(side="right")

        # Status Badge (LED)
        status_frame = ctk.CTkFrame(frame, fg_color="transparent")
        status_frame.pack(fill="x", padx=10, pady=2)
        
        led = ctk.CTkLabel(status_frame, text="●", text_color=led_status, font=("Arial", 14))
        led.pack(side="left")
        
        lbl_st = ctk.CTkLabel(status_frame, text=texto_status, font=ctk.CTkFont(size=12, weight="bold"), text_color="white")
        lbl_st.pack(side="left", padx=5)

        # Tempo em destaque (Central)
        if status == "ocupada" and inicio and cliente_id:
            cliente = self._buscar_cliente_por_id(cliente_id)
            saldo_inicial = float(cliente.get("saldo_horas") or 0) if cliente else 0.0
            tempo_horas = self._calcular_tempo_horas(inicio)
            saldo_restante = max(0.0, saldo_inicial - tempo_horas)
            
            tempo_txt = self._formatar_hms(saldo_restante)
            consumido_txt = f"Usado: {self._formatar_hms(tempo_horas)}"
            cliente_txt = f"👤 {cliente.get('nome', 'N/I')[:15]}"
        else:
            tempo_txt = "00:00:00"
            consumido_txt = "Consumido: -"
            cliente_txt = "👤 -"

        lbl_tempo = ctk.CTkLabel(frame, text=tempo_txt, font=ctk.CTkFont(size=32, weight="bold"), text_color="#facc15")
        lbl_tempo.pack(pady=(5, 0))

        lbl_consumido = ctk.CTkLabel(frame, text=consumido_txt, font=ctk.CTkFont(size=11), text_color="#94a3b8")
        lbl_consumido.pack()

        lbl_cliente = ctk.CTkLabel(frame, text=cliente_txt, font=ctk.CTkFont(size=13), text_color="white", wraplength=180)
        lbl_cliente.pack(pady=2)

        # Botao Controle
        btn_abrir = ctk.CTkButton(
            frame, 
            text="CONTROLE", 
            command=lambda m=maquina: self.abrir_janela_maquina(m),
            height=28,
            fg_color="#3b82f6",
            hover_color="#2563eb",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        btn_abrir.pack(side="bottom", fill="x", padx=10, pady=10)

        # Salvar refs para cronometro
        self.cards_refs[maquina["id"]] = {
            "card_frame": frame,
            "tempo_label": lbl_tempo,
            "saldo_label": lbl_consumido,
            "status_label": lbl_st,
            "cliente_label": lbl_cliente,
            "led": led
        }

        return frame

    def _buscar_cliente_por_id(self, cliente_id):
        for cliente in self.clientes_cache:
            if cliente["id"] == cliente_id:
                return cliente
        return None

    def _nome_cliente_por_id(self, cliente_id):
        cliente = self._buscar_cliente_por_id(cliente_id)
        return cliente["nome"] if cliente else "Não identificado"

    def _verificar_alertas(self, maquina_id, maquina_nome, minutos, refs):
        """Dispara alertas visuais e sonoros nos limiares de 10, 5 e 1 minuto."""
        if maquina_id not in self.alertas_disparados:
            self.alertas_disparados[maquina_id] = set()

        patamares = [10, 5, 1]
        
        # Mudar cor para Amarelo se < 10 min
        if minutos <= 10:
            refs["card_frame"].configure(fg_color="#854d0e") # Amarelo/Dourado escuro
            refs["status_label"].configure(text_color="#fde047")
            refs["tempo_label"].configure(text_color="#fde047")
            refs["led"].configure(text_color="#fde047")
        else:
            refs["card_frame"].configure(fg_color="#7f1d1d") # Vermelho escuro
            refs["status_label"].configure(text_color="white")
            refs["tempo_label"].configure(text_color="#facc15")
            refs["led"].configure(text_color="#ef4444") # Vermelho brilhante

        for p in patamares:
            if minutos <= p and p not in self.alertas_disparados[maquina_id]:
                self.alertas_disparados[maquina_id].add(p)
                self._disparar_notificacao(maquina_nome, p)

    def _disparar_notificacao(self, maquina_nome, minutos):
        """Exibe popup e toca som padrao do Windows."""
        try:
            if winsound:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)

            # Popup aviso (sem travar o cronometro)
            self.after(100, lambda: messagebox.showinfo(
                "Aviso de Tempo",
                f"Atenção! Faltam apenas {minutos} minuto(s) para o tempo de {maquina_nome} encerrar."
            ))
        except Exception as e:
            print(f"Erro ao disparar som/popup: {e}")

    def _calcular_tempo_horas(self, inicio_str):
        try:
            inicio_dt = parse_datetime(inicio_str)
            if not inicio_dt:
                return 0.0

            agora = datetime.now(timezone.utc)
            total_segundos = max(0, int((agora - inicio_dt).total_seconds()))
            return total_segundos / 3600
        except Exception:
            return 0.0

    def _formatar_hms(self, horas_float):
        total_segundos = int(max(0, horas_float * 3600))
        horas = total_segundos // 3600
        minutos = (total_segundos % 3600) // 60
        segundos = total_segundos % 60
        return f"{horas:02d}:{minutos:02d}:{segundos:02d}"

    def abrir_janela_cadastro_cliente(self):
        janela = ctk.CTkToplevel(self)
        janela.title("Novo Cliente")
        janela.geometry("420x620")
        janela.configure(fg_color="#0b1730")

        titulo = ctk.CTkLabel(
            janela,
            text="Cadastrar Cliente",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color="white"
        )
        titulo.pack(pady=(20, 16))

        entry_nome = ctk.CTkEntry(janela, placeholder_text="Nome", width=320, height=40)
        entry_nome.pack(pady=10)

        entry_telefone = ctk.CTkEntry(
            janela,
            placeholder_text="Telefone / WhatsApp com DDD",
            width=320,
            height=40
        )
        entry_telefone.pack(pady=10)

        ctk.CTkLabel(
            janela,
            text="Ex.: 11999998888 ou 5511999998888",
            text_color="#94a3b8",
            font=ctk.CTkFont(size=12)
        ).pack(pady=(0, 8))

        entry_email = ctk.CTkEntry(
            janela,
            placeholder_text="Email (opcional)",
            width=320,
            height=40
        )
        entry_email.pack(pady=10)

        entry_usuario = ctk.CTkEntry(
            janela,
            placeholder_text="Login do cliente (opcional)",
            width=320,
            height=40
        )
        entry_usuario.pack(pady=10)

        entry_senha = ctk.CTkEntry(
            janela,
            placeholder_text="Senha do cliente",
            show="*",
            width=320,
            height=40
        )
        entry_senha.pack(pady=10)

        entry_saldo_horas = ctk.CTkEntry(janela, placeholder_text="Saldo horas (ex: 2)", width=320, height=40)
        entry_saldo_horas.pack(pady=10)

        entry_saldo_dinheiro = ctk.CTkEntry(janela, placeholder_text="Saldo dinheiro (ex: 20)", width=320, height=40)
        entry_saldo_dinheiro.pack(pady=10)

        def salvar_cliente():
            nome = entry_nome.get().strip()
            telefone = entry_telefone.get().strip()
            email = entry_email.get().strip()
            usuario = entry_usuario.get().strip()
            senha = entry_senha.get().strip()
            saldo_horas_txt = entry_saldo_horas.get().strip()
            saldo_dinheiro_txt = entry_saldo_dinheiro.get().strip()

            if not nome:
                messagebox.showerror("Erro", "Informe o nome do cliente.")
                return

            if not telefone:
                messagebox.showerror("Erro", "Informe o telefone/WhatsApp com DDD.")
                return

            if not senha:
                messagebox.showerror("Erro", "Informe uma senha para o cliente acessar a conta.")
                return

            try:
                saldo_horas = float(saldo_horas_txt) if saldo_horas_txt else 0.0
                saldo_dinheiro = float(saldo_dinheiro_txt) if saldo_dinheiro_txt else 0.0
            except ValueError:
                messagebox.showerror("Erro", "Saldo em horas e dinheiro devem ser números válidos.")
                return

            try:
                usuario_final = usuario or sugerir_usuario_cliente(nome, telefone)
                criar_cliente(nome, telefone, email, saldo_horas, saldo_dinheiro, usuario_final, senha)
                messagebox.showinfo(
                    "Sucesso",
                    f"Cliente cadastrado com sucesso.\nLogin do cliente: {usuario_final}"
                )
                janela.destroy()
                self.carregar_dados()
            except Exception as e:
                messagebox.showerror("Erro ao cadastrar", str(e))

        btn_salvar = ctk.CTkButton(
            janela,
            text="Salvar Cliente",
            command=salvar_cliente,
            fg_color="#22c55e",
            hover_color="#16a34a",
            width=220,
            height=42
        )
        btn_salvar.pack(pady=20)

    def abrir_janela_maquina(self, maquina):
        janela = ctk.CTkToplevel(self)
        janela.title(f"Controle - {maquina['nome']}")
        janela.geometry("540x430")
        janela.configure(fg_color="#081225")

        maquina_id = maquina["id"]

        titulo = ctk.CTkLabel(
            janela,
            text=f"{maquina['nome']} - {maquina['tipo']}",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="white"
        )
        titulo.pack(pady=(22, 10))

        lbl_status = ctk.CTkLabel(
            janela,
            text=f"Status atual: {maquina.get('status', 'livre')}",
            font=ctk.CTkFont(size=16),
            text_color="#dbeafe"
        )
        lbl_status.pack(pady=6)

        valores_clientes = [
            f"{c['nome']} | saldo_horas={c.get('saldo_horas', 0)} | id={c['id']}"
            for c in self.clientes_cache
        ]

        combo_clientes = ctk.CTkComboBox(
            janela,
            values=valores_clientes if valores_clientes else ["Sem clientes"],
            width=440
        )
        combo_clientes.pack(pady=16)

        def acao_iniciar():
            if not self.clientes_cache:
                messagebox.showerror("Erro", "Nenhum cliente cadastrado.")
                return

            selecionado = combo_clientes.get()
            if "id=" not in selecionado:
                messagebox.showerror("Erro", "Selecione um cliente válido.")
                return

            cliente_id = selecionado.split("id=")[-1].strip()
            cliente = self._buscar_cliente_por_id(cliente_id)

            if not cliente:
                messagebox.showerror("Erro", "Cliente não encontrado.")
                return

            saldo_horas = float(cliente.get("saldo_horas") or 0)

            if saldo_horas <= 0:
                messagebox.showerror("Sem saldo", "Este cliente não possui saldo de horas.")
                return

            def task():
                iniciar_sessao(cliente_id, maquina_id)
                return maquina

            def done(result, error):
                if error:
                    messagebox.showerror("Erro ao iniciar", str(error))
                    return
                messagebox.showinfo("Sucesso", f"Sessão iniciada em {result['nome']}.")
                janela.destroy()
                self.carregar_dados()

            self._run_task(task, on_done=done)

        def acao_encerrar():
            def task():
                return encerrar_sessao(maquina_id)

            def done(resultado, error):
                if error:
                    messagebox.showerror("Erro ao encerrar", str(error))
                    return

                tempo_usado = resultado.get("tempo_usado", 0)
                saldo_restante = resultado.get("saldo_restante", 0)

                horas = int(tempo_usado)
                minutos = int((tempo_usado - horas) * 60)

                messagebox.showinfo(
                    "Sessão encerrada",
                    f"Tempo usado: {horas}h {minutos}min\n"
                    f"Saldo restante: {self._formatar_hms(saldo_restante)}"
                )

                janela.destroy()
                self.carregar_dados()

            self._run_task(task, on_done=done)

        btn_iniciar = ctk.CTkButton(
            janela,
            text="Iniciar Sessão",
            command=acao_iniciar,
            fg_color="#16a34a",
            hover_color="#15803d",
            width=240,
            height=42
        )
        btn_iniciar.pack(pady=12)

        btn_encerrar = ctk.CTkButton(
            janela,
            text="Encerrar Sessão",
            command=acao_encerrar,
            fg_color="#ef2222",
            hover_color="#dc2626",
            width=240,
            height=42
        )
        btn_encerrar.pack(pady=12)

    def abrir_janela_gerenciar_clientes(self):
        GerenciarClientesWindow(self)

    def abrir_janela_caixa(self):
        CaixaWindow(self)

    def abrir_janela_relatorios(self):
        RelatoriosWindow(self)

    def abrir_janela_funcionarios(self):
        GerenciarFuncionariosWindow(self)


class GerenciarFuncionariosWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Gerenciar Funcionários")
        self.geometry("600x600")
        self.configure(fg_color="#081225")
        self.grab_set()

        self._montar_ui()
        self.carregar_dados()

    def _montar_ui(self):
        topo = ctk.CTkFrame(self, fg_color="#0b1739", corner_radius=12)
        topo.pack(fill="x", padx=20, pady=20)
        ctk.CTkLabel(topo, text="Novo Funcionário", font=("Arial", 16, "bold")).pack(pady=10)

        # Campos
        self.entry_nome = ctk.CTkEntry(topo, placeholder_text="Nome Completo", width=250)
        self.entry_nome.pack(pady=5)
        
        self.entry_user = ctk.CTkEntry(topo, placeholder_text="Usuário", width=250)
        self.entry_user.pack(pady=5)
        
        self.entry_senha = ctk.CTkEntry(topo, placeholder_text="Senha", width=250)
        self.entry_senha.pack(pady=5)
        
        self.combo_cargo = ctk.CTkComboBox(topo, values=["operador", "admin"], width=250)
        self.combo_cargo.set("operador")
        self.combo_cargo.pack(pady=5)

        btn_add = ctk.CTkButton(topo, text="Cadastrar Funcionário", fg_color="#10b981", command=self.salvar)
        btn_add.pack(pady=20)

        # Lista
        ctk.CTkLabel(self, text="Funcionários Atuais", font=("Arial", 14, "bold")).pack(pady=10)
        self.container = ctk.CTkScrollableFrame(self, fg_color="#0f172a")
        self.container.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def carregar_dados(self):
        for widget in self.container.winfo_children():
            widget.destroy()

        funcionarios = listar_funcionarios()
        for f in funcionarios:
            linha = ctk.CTkFrame(self.container, fg_color="#1e293b", height=50)
            linha.pack(fill="x", pady=2, padx=5)

            status = f["cargo"].upper()
            txt = f"{f['nome']} ({f['usuario']}) - {status}"
            ctk.CTkLabel(linha, text=txt).pack(side="left", padx=15, pady=10)

            # Botao Excluir (Não deixa excluir o próprio admin)
            if f["id"] != self.master.funcionario_atual["id"]:
                btn_del = ctk.CTkButton(
                    linha, text="🗑️", fg_color="#ef4444", width=30, 
                    command=lambda i=f["id"]: self.remover(i)
                )
                btn_del.pack(side="right", padx=10, pady=10)

    def salvar(self):
        try:
            data = {
                "nome": self.entry_nome.get(),
                "usuario": self.entry_user.get(),
                "senha": self.entry_senha.get(),
                "cargo": self.combo_cargo.get()
            }
            if not data["nome"] or not data["usuario"] or not data["senha"]:
                raise Exception("Preencha todos os campos!")

            criar_novo_funcionario(data)
            messagebox.showinfo("Sucesso", "Funcionário cadastrado!")
            # Limpar campos
            self.entry_nome.delete(0, 'end')
            self.entry_user.delete(0, 'end')
            self.entry_senha.delete(0, 'end')
            self.carregar_dados()
        except Exception as e:
            messagebox.showerror("Erro", str(e))

    def remover(self, id_f):
        if messagebox.askyesno("Confirmar", "Deseja realmente excluir este funcionário?"):
            excluir_funcionario(id_f)
            self.carregar_dados()


class RelatoriosWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Relatórios e Estatísticas - Mês Todo")
        self.geometry("1000x800")
        self.configure(fg_color="#081225")
        self.grab_set()

        self._montar_ui()
        self.carregar_dados()

    def _montar_ui(self):
        # Header
        topo = ctk.CTkFrame(self, fg_color="#0b1739", corner_radius=12)
        topo.pack(fill="x", padx=20, pady=20)

        ctk.CTkLabel(topo, text="📊 Relatório de Desempenho Mensal", font=("Arial", 22, "bold")).pack(side="left", padx=20, pady=20)
        
        btn_export = ctk.CTkButton(topo, text="📥 Exportar Excel", fg_color="#10b981", command=self.exportar_excel)
        btn_export.pack(side="right", padx=20, pady=20)

        # TabView
        self.tabview = ctk.CTkTabview(self, fg_color="#0f172a")
        self.tabview.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        self.tabview.add("📊 Geral")
        self.tabview.add("🏆 Rankings")
        self.tabview.add("📈 Financeiro")

        # Configurar Tab Geral
        self.frame_geral = ctk.CTkScrollableFrame(self.tabview.tab("📊 Geral"), fg_color="transparent")
        self.frame_geral.pack(fill="both", expand=True)

        # Configurar Tab Rankings
        self.frame_rankings = ctk.CTkScrollableFrame(self.tabview.tab("🏆 Rankings"), fg_color="transparent")
        self.frame_rankings.pack(fill="both", expand=True)

        # Configurar Tab Financeiro
        self.frame_financeiro = ctk.CTkScrollableFrame(self.tabview.tab("📈 Financeiro"), fg_color="transparent")
        self.frame_financeiro.pack(fill="both", expand=True)

    def carregar_dados(self):
        self.dados = obter_dados_mensais()
        
        # 1. Tab Geral
        self._set_geral()
        
        # 2. Tab Rankings
        self._set_rankings()
        
        # 3. Tab Financeiro
        self._set_financeiro()

    def _set_geral(self):
        for w in self.frame_geral.winfo_children(): w.destroy()
        
        # KPIs
        total_movs = sum(m["valor"] for m in self.dados["movimentacoes"] if m["tipo"] == "entrada")
        total_horas_cons = sum(s.get("tempo_usado_min", 0) for s in self.dados["sessoes"]) / 60
        total_recargas = sum(r["valor"] for r in self.dados["recargas"] if r["tipo"] == "horas")

        self._kpi_widget(self.frame_geral, "Faturamento Mensal", f"R$ {total_movs:,.2f}", "#10b981")
        self._kpi_widget(self.frame_geral, "Horas Consumidas", f"{total_horas_cons:,.1f}h", "#3b82f6")
        self._kpi_widget(self.frame_geral, "Recargas Realizadas", f"{len(self.dados['recargas'])}", "#f59e0b")

    def _set_rankings(self):
        for w in self.frame_rankings.winfo_children(): w.destroy()
        
        # Máquinas
        ctk.CTkLabel(self.frame_rankings, text="🖥️ Máquinas Mais Usadas (minutos)", font=("Arial", 16, "bold")).pack(pady=10)
        rank_maq = gerar_ranking_maquinas(self.dados)
        for m in rank_maq[:10]:
            linha = ctk.CTkFrame(self.frame_rankings, fg_color="#1e293b", height=40)
            linha.pack(fill="x", pady=2, padx=10)
            ctk.CTkLabel(linha, text=m["nome"]).pack(side="left", padx=10)
            ctk.CTkLabel(linha, text=f"{m['minutos']} min", font=("Arial", 12, "bold")).pack(side="right", padx=10)

        # Clientes
        ctk.CTkLabel(self.frame_rankings, text="👤 Clientes Que Mais Usam (horas)", font=("Arial", 16, "bold")).pack(pady=(20, 10))
        rank_cli = gerar_ranking_clientes(self.dados)
        for c in rank_cli[:10]:
            linha = ctk.CTkFrame(self.frame_rankings, fg_color="#1e293b", height=40)
            linha.pack(fill="x", pady=2, padx=10)
            ctk.CTkLabel(linha, text=c["nome"]).pack(side="left", padx=10)
            ctk.CTkLabel(linha, text=f"{c['horas']} h", font=("Arial", 12, "bold")).pack(side="right", padx=10)

    def _set_financeiro(self):
        for w in self.frame_financeiro.winfo_children(): w.destroy()
        ctk.CTkLabel(self.frame_financeiro, text="📅 Faturamento Diário (Últimos 30 dias)", font=("Arial", 16, "bold")).pack(pady=10)
        
        financeiro = gerar_financeiro_mensal(self.dados)
        for f in financeiro:
            linha = ctk.CTkFrame(self.frame_financeiro, fg_color="#1e293b", height=40)
            linha.pack(fill="x", pady=1, padx=10)
            ctk.CTkLabel(linha, text=f["data"]).pack(side="left", padx=10)
            ctk.CTkLabel(linha, text=f"R$ {f['valor']:,.2f}", text_color="#10b981", font=("Arial", 12, "bold")).pack(side="right", padx=10)

    def _kpi_widget(self, parent, titulo, valor, cor):
        f = ctk.CTkFrame(parent, fg_color="#1e293b", corner_radius=10)
        f.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(f, text=titulo, font=("Arial", 14)).pack(side="left", padx=20, pady=15)
        ctk.CTkLabel(f, text=valor, font=("Arial", 20, "bold"), text_color=cor).pack(side="right", padx=20, pady=15)

    def exportar_excel(self):
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = f"relatorio_arena_wolf_{timestamp}.xlsx"
            exportar_para_excel(self.dados, path)
            messagebox.showinfo("Sucesso", f"Relatório exportado com sucesso!\nArquivo: {path}")
        except Exception as e:
            messagebox.showerror("Erro ao exportar", str(e))


class CaixaWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Fluxo de Caixa")
        self.geometry("900x700")
        self.configure(fg_color="#081225")
        self.grab_set()

        self._montar_ui()
        self.carregar_dados()

    def _montar_ui(self):
        # Resumo Superior
        self.frame_resumo = ctk.CTkFrame(self, fg_color="#0b1739", corner_radius=12)
        self.frame_resumo.pack(fill="x", padx=20, pady=20)

        self.lbl_entradas = ctk.CTkLabel(self.frame_resumo, text="Entradas: R$ 0,00", font=("Arial", 18, "bold"), text_color="#10b981")
        self.lbl_entradas.pack(side="left", padx=30, pady=20)

        self.lbl_saidas = ctk.CTkLabel(self.frame_resumo, text="Saídas: R$ 0,00", font=("Arial", 18, "bold"), text_color="#ef4444")
        self.lbl_saidas.pack(side="left", padx=30, pady=20)

        self.lbl_total = ctk.CTkLabel(self.frame_resumo, text="Saldo: R$ 0,00", font=("Arial", 22, "bold"), text_color="#3b82f6")
        self.lbl_total.pack(side="right", padx=30, pady=20)

        # Acoes
        frame_acoes = ctk.CTkFrame(self, fg_color="transparent")
        frame_acoes.pack(fill="x", padx=20, pady=5)

        btn_venda = ctk.CTkButton(frame_acoes, text="+ Venda Avulsa", fg_color="#10b981", command=self.nova_venda_avulsa)
        btn_venda.pack(side="left", padx=5)

        btn_sangria = ctk.CTkButton(frame_acoes, text="- Sangria / Saída", fg_color="#ef4444", command=self.nova_sangria)
        btn_sangria.pack(side="left", padx=5)

        # Tabela (Scrollable)
        ctk.CTkLabel(self, text="Movimentações de Hoje", font=("Arial", 16, "bold")).pack(pady=10)
        self.lista_container = ctk.CTkScrollableFrame(self, fg_color="#0f172a")
        self.lista_container.pack(fill="both", expand=True, padx=20, pady=20)

    def carregar_dados(self):
        resumo = obter_resumo_hoje()
        self.lbl_entradas.configure(text=f"Entradas: R$ {resumo['entradas']:.2f}")
        self.lbl_saidas.configure(text=f"Saídas: R$ {resumo['saidas']:.2f}")
        self.lbl_total.configure(text=f"Saldo: R$ {resumo['saldo']:.2f}")

        for widget in self.lista_container.winfo_children():
            widget.destroy()

        res_movs = listar_movimentacoes_hoje()
        movs = res_movs.data if res_movs and res_movs.data else []

        for m in movs:
            linha = ctk.CTkFrame(self.lista_container, fg_color="#1e293b", corner_radius=8)
            linha.pack(fill="x", pady=2, padx=5)

            cor = "#10b981" if m["tipo"] == "entrada" else "#ef4444"
            simbolo = "+" if m["tipo"] == "entrada" else "-"
            
            data_hora = m["criado_em"][11:16]
            txt = f"[{data_hora}] {m['categoria'].upper()} | {m['descricao']}"
            
            lbl_info = ctk.CTkLabel(linha, text=txt, font=("Arial", 12))
            lbl_info.pack(side="left", padx=15, pady=10)

            lbl_valor = ctk.CTkLabel(linha, text=f"{simbolo} R$ {m['valor']:.2f}", font=("Arial", 14, "bold"), text_color=cor)
            lbl_valor.pack(side="right", padx=15, pady=10)

    def nova_venda_avulsa(self):
        val = self._pedir_valor("Nova Venda Avulsa", "Informe o valor da venda:")
        if val:
            desc = self._pedir_texto("Descrição", "O que foi vendido?")
            funcionario = self._pedir_texto("Funcionário", "Quem está vendendo?")
            registrar_movimentacao("entrada", "avulso", val, desc, funcionario or "Sistema")
            self.carregar_dados()

    def nova_sangria(self):
        val = self._pedir_valor("Realizar Sangria", "Quanto deseja retirar do caixa?")
        if val:
            desc = self._pedir_texto("Motivo", "Qual o motivo da retirada?")
            funcionario = self._pedir_texto("Funcionário", "Quem está retirando?")
            registrar_movimentacao("saida", "sangria", val, desc, funcionario or "Sistema")
            self.carregar_dados()

    def _pedir_valor(self, titulo, prompt):
        from tkinter import simpledialog
        res = simpledialog.askfloat(titulo, prompt)
        return res

    def _pedir_texto(self, titulo, prompt):
        from tkinter import simpledialog
        res = simpledialog.askstring(titulo, prompt)
        return res


class GerenciarClientesWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.funcionario_atual = getattr(master, "funcionario_atual", {})
        self.title("Gerenciar Clientes")
        self.geometry("900x600")
        self.configure(fg_color="#081225")
        self.grab_set()

        self.clientes = []

        self._montar_ui()
        self.carregar_clientes()

    def _montar_ui(self):
        # Topo com Busca
        topo = ctk.CTkFrame(self, fg_color="transparent")
        topo.pack(fill="x", padx=20, pady=20)

        self.entry_busca = ctk.CTkEntry(
            topo,
            placeholder_text="Buscar por nome, telefone ou email...",
            width=400,
            height=40
        )
        self.entry_busca.pack(side="left", padx=(0, 10))
        self.entry_busca.bind("<KeyRelease>", lambda e: self.carregar_clientes())

        btn_limpar = ctk.CTkButton(
            topo,
            text="Limpar",
            command=self._limpar_busca,
            width=100,
            height=40,
            fg_color="#4b5563"
        )
        btn_limpar.pack(side="left")

        # Lista de Clientes (Scrollable Frame)
        self.lista_container = ctk.CTkScrollableFrame(
            self,
            fg_color="#0b1730",
            corner_radius=12
        )
        self.lista_container.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def _limpar_busca(self):
        self.entry_busca.delete(0, "end")
        self.carregar_clientes()

    def carregar_clientes(self):
        termo = self.entry_busca.get().strip()

        for widget in self.lista_container.winfo_children():
            widget.destroy()

        try:
            if termo:
                res = buscar_clientes_por_nome(termo)
            else:
                res = listar_clientes()

            self.clientes = res.data if res and res.data else []

            for cliente in self.clientes:
                self._adicionar_linha_cliente(cliente)

        except Exception as e:
            print(f"Erro ao carregar clientes: {e}")

    def _adicionar_linha_cliente(self, cliente):
        linha = ctk.CTkFrame(self.lista_container, fg_color="#111827", corner_radius=8)
        linha.pack(fill="x", pady=5, padx=5)

        telefone = formatar_telefone_exibicao(cliente.get("telefone", ""))
        email = cliente.get("email") or "Sem email"
        usuario = cliente.get("usuario") or "Sem login"
        info = (
            f"{cliente['nome']} | Login: {usuario} | WhatsApp: {telefone} | Email: {email} | "
            f"Horas: {cliente.get('saldo_horas', 0)} | "
            f"Dinheiro: R$ {cliente.get('saldo_dinheiro', 0)}"
        )
        lbl = ctk.CTkLabel(
            linha,
            text=info,
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="white",
            wraplength=620,
            justify="left"
        )
        lbl.pack(side="left", padx=15, pady=10)

        # Botoes de Acao
        btn_hist = ctk.CTkButton(
            linha,
            text="Histórico",
            width=90,
            fg_color="#3b82f6",
            command=lambda c=cliente: self.abrir_historico(c)
        )
        btn_hist.pack(side="right", padx=5, pady=10)

        btn_saldo = ctk.CTkButton(
            linha,
            text="+ Saldo",
            width=90,
            fg_color="#10b981",
            command=lambda c=cliente: self.abrir_add_saldo(c)
        )
        btn_saldo.pack(side="right", padx=5, pady=10)

        btn_edit = ctk.CTkButton(
            linha,
            text="Editar",
            width=80,
            fg_color="#f59e0b",
            hover_color="#d97706",
            command=lambda c=cliente: self.abrir_edicao(c)
        )
        btn_edit.pack(side="right", padx=5, pady=10)

        btn_del = ctk.CTkButton(
            linha,
            text="Excluir",
            width=80,
            fg_color="#ef4444",
            hover_color="#dc2626",
            command=lambda c=cliente: self.confirmar_exclusao(c)
        )
        btn_del.pack(side="right", padx=5, pady=10)

    def confirmar_exclusao(self, cliente):
        if messagebox.askyesno("Confirmar Exclusão", f"Tem certeza que deseja excluir o cliente '{cliente['nome']}'?\nEsta ação não pode ser desfeita."):
            try:
                excluir_cliente(cliente['id'])
                messagebox.showinfo("Sucesso", "Cliente excluído!")
                self.carregar_clientes()
            except Exception as e:
                messagebox.showerror("Erro ao excluir", str(e))

    def abrir_edicao(self, cliente):
        EditarClienteWindow(self, cliente, self.carregar_clientes)

    def abrir_add_saldo(self, cliente):
        AdicionarSaldoWindow(self, cliente, self.carregar_clientes)

    def abrir_historico(self, cliente):
        HistoricoRecargasWindow(self, cliente)


class EditarClienteWindow(ctk.CTkToplevel):
    def __init__(self, master, cliente, callback):
        super().__init__(master)
        self.title(f"Editar - {cliente['nome']}")
        self.geometry("400x660")
        self.configure(fg_color="#0b1730")
        self.grab_set()

        self.cliente = cliente
        self.callback = callback

        ctk.CTkLabel(self, text="Editar Cliente", font=("Arial", 20, "bold")).pack(pady=20)

        self.entry_nome = ctk.CTkEntry(self, width=300, placeholder_text="Nome")
        self.entry_nome.insert(0, cliente['nome'])
        self.entry_nome.pack(pady=10)

        self.entry_tel = ctk.CTkEntry(self, width=300, placeholder_text="Telefone / WhatsApp")
        telefone_exibicao = cliente.get('telefone', '')
        if telefone_exibicao:
            telefone_exibicao = formatar_telefone_exibicao(telefone_exibicao)
        self.entry_tel.insert(0, telefone_exibicao)
        self.entry_tel.pack(pady=10)

        self.entry_email = ctk.CTkEntry(self, width=300, placeholder_text="Email (opcional)")
        self.entry_email.insert(0, cliente.get('email', '') or "")
        self.entry_email.pack(pady=10)

        self.entry_usuario = ctk.CTkEntry(self, width=300, placeholder_text="Login do cliente")
        self.entry_usuario.insert(0, cliente.get('usuario', '') or "")
        self.entry_usuario.pack(pady=10)

        self.entry_senha = ctk.CTkEntry(self, width=300, placeholder_text="Nova senha (deixe vazio para manter)", show="*")
        self.entry_senha.pack(pady=10)

        self.entry_horas = ctk.CTkEntry(self, width=300, placeholder_text="Saldo Horas")
        self.entry_horas.insert(0, str(cliente.get('saldo_horas', 0)))
        self.entry_horas.pack(pady=10)

        self.entry_dinheiro = ctk.CTkEntry(self, width=300, placeholder_text="Saldo Dinheiro")
        self.entry_dinheiro.insert(0, str(cliente.get('saldo_dinheiro', 0)))
        self.entry_dinheiro.pack(pady=10)

        btn_salvar = ctk.CTkButton(
            self,
            text="Salvar Alterações",
            fg_color="#22c55e",
            command=self.salvar
        )
        btn_salvar.pack(pady=30)

    def salvar(self):
        try:
            data = {
                "nome": self.entry_nome.get().strip(),
                "telefone": self.entry_tel.get().strip(),
                "email": self.entry_email.get().strip(),
                "usuario": self.entry_usuario.get().strip(),
                "senha": self.entry_senha.get().strip(),
                "saldo_horas": float(self.entry_horas.get()),
                "saldo_dinheiro": float(self.entry_dinheiro.get())
            }
            atualizar_cliente(self.cliente['id'], data)
            messagebox.showinfo("Sucesso", "Cliente atualizado!")
            self.callback()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Erro", str(e))


class AdicionarSaldoWindow(ctk.CTkToplevel):
    def __init__(self, master, cliente, callback):
        super().__init__(master)
        self.title(f"Add Saldo - {cliente['nome']}")
        self.geometry("400x350")
        self.configure(fg_color="#0b1730")
        self.grab_set()

        self.cliente = cliente
        self.callback = callback

        ctk.CTkLabel(self, text=f"Recarga: {cliente['nome']}", font=("Arial", 18, "bold")).pack(pady=20)

        self.tabview = ctk.CTkTabview(self, width=350, height=150)
        self.tabview.pack(padx=20, pady=10)
        self.tabview.add("Horas")
        self.tabview.add("Dinheiro")

        # Aba Horas (com opcao de usar saldo din)
        tab_horas = self.tabview.tab("Horas")
        self.entry_horas = ctk.CTkEntry(tab_horas, placeholder_text="Quantidade de horas", width=250)
        self.entry_horas.pack(pady=10)

        self.check_pagar_saldo = ctk.CTkCheckBox(
            tab_horas, 
            text=f"Pagar com saldo em conta (R$ {cliente.get('saldo_dinheiro', 0):.2f})",
            font=("Arial", 12)
        )
        self.check_pagar_saldo.pack(pady=10)

        # Aba Dinheiro
        tab_din = self.tabview.tab("Dinheiro")
        self.entry_dinheiro = ctk.CTkEntry(tab_din, placeholder_text="Valor em R$", width=250)
        self.entry_dinheiro.pack(pady=20)

        btn_confirmar = ctk.CTkButton(
            self,
            text="Confirmar Recarga",
            fg_color="#10b981",
            command=self.confirmar
        )
        btn_confirmar.pack(pady=20)

    def _obter_nome_funcionario(self):
        funcionario = getattr(self.master, "funcionario_atual", None)
        if not funcionario and hasattr(self.master, "master"):
            funcionario = getattr(self.master.master, "funcionario_atual", None)
        if isinstance(funcionario, dict):
            return funcionario.get("nome", "Sistema")
        return "Sistema"

    def confirmar(self):
        aba = self.tabview.get()
        try:
            if aba == "Horas":
                v = float(self.entry_horas.get())
                usar_saldo = self.check_pagar_saldo.get()
                
                if usar_saldo:
                    comprar_horas_com_saldo(self.cliente['id'], v)
                    messagebox.showinfo("Sucesso", f"R$ {v * PRECO_HORA:.2f} descontados do saldo e {v}h adicionadas!")
                else:
                    # Usa automaticamente o funcionario logado
                    func = self._obter_nome_funcionario()
                    adicionar_saldo_horas(self.cliente['id'], v, func)
            else:
                v = float(self.entry_dinheiro.get())
                # Usa automaticamente o funcionario logado
                func = self._obter_nome_funcionario()
                adicionar_saldo_dinheiro(self.cliente['id'], v, func)

            messagebox.showinfo("Sucesso", "Operação realizada!")
            self.callback()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Erro", str(e))


class HistoricoRecargasWindow(ctk.CTkToplevel):
    def __init__(self, master, cliente):
        super().__init__(master)
        self.title(f"Histórico - {cliente['nome']}")
        self.geometry("500x500")
        self.configure(fg_color="#0b1730")
        self.grab_set()

        ctk.CTkLabel(self, text="Histórico de Recargas", font=("Arial", 18, "bold")).pack(pady=20)

        container = ctk.CTkScrollableFrame(self, fg_color="#111827")
        container.pack(fill="both", expand=True, padx=20, pady=20)

        try:
            res = listar_recargas_por_cliente(cliente['id'])
            recargas = res.data if res and res.data else []

            if not recargas:
                ctk.CTkLabel(container, text="Nenhuma recarga encontrada.").pack(pady=20)
            else:
                for r in recargas:
                    data_str = r['criado_em'][:19].replace("T", " ")
                    txt = f"[{data_str}] {r['tipo'].capitalize()}: +{r['valor']}"
                    ctk.CTkLabel(container, text=txt, font=("Consolas", 12)).pack(anchor="w", padx=10, pady=2)

        except Exception as e:
            ctk.CTkLabel(container, text=f"Erro ao carregar: {e}", text_color="red").pack(pady=20)


def _dashboard_machine_visual(self, status):
    status_normalizado = (status or "livre").lower()
    visuais = {
        "livre": {
            "card": "#14532d",
            "led": "#22c55e",
            "texto": "LIVRE",
            "tempo": "00:00:00",
            "tempo_color": "#facc15",
            "saldo": "Consumido: -",
            "cliente": "-",
        },
        "ocupada": {
            "card": "#7f1d1d",
            "led": "#ef4444",
            "texto": "OCUPADA",
            "tempo": "00:00:00",
            "tempo_color": "#facc15",
            "saldo": "Consumido: -",
            "cliente": "-",
        },
        "manutencao": {
            "card": "#78350f",
            "led": "#f59e0b",
            "texto": "MANUTENCAO",
            "tempo": "--:--:--",
            "tempo_color": "#f59e0b",
            "saldo": "Em manutencao",
            "cliente": "Uso bloqueado",
        },
        "indisponivel": {
            "card": "#334155",
            "led": "#94a3b8",
            "texto": "INDISPONIVEL",
            "tempo": "--:--:--",
            "tempo_color": "#e2e8f0",
            "saldo": "Fora de operacao",
            "cliente": "Uso bloqueado",
        },
        "inativa": {
            "card": "#3f3f46",
            "led": "#a1a1aa",
            "texto": "INATIVA",
            "tempo": "--:--:--",
            "tempo_color": "#e4e4e7",
            "saldo": "Sem operacao",
            "cliente": "Uso bloqueado",
        },
    }
    return visuais.get(status_normalizado, visuais["livre"])


def _dashboard_atualizar_cronometros(self):
    try:
        for maquina in self.maquinas_cache:
            maquina_id = maquina["id"]
            refs = self.cards_refs.get(maquina_id)

            if not refs:
                continue

            status = (maquina.get("status") or "livre").lower()
            inicio = maquina.get("inicio")
            cliente_id = maquina.get("cliente_id")

            if status == "ocupada" and inicio and cliente_id:
                corrente = next((m for m in self.maquinas_cache if m["id"] == maquina_id), None)
                if not corrente or corrente.get("status") != "ocupada":
                    continue

                cliente = self._buscar_cliente_por_id(cliente_id)
                saldo_inicial = float(cliente.get("saldo_horas") or 0) if cliente else 0.0

                tempo_horas = self._calcular_tempo_horas(inicio)
                saldo_restante_horas = max(0.0, saldo_inicial - tempo_horas)

                refs["status_label"].configure(text="OCUPADA", text_color="white")
                refs["tempo_label"].configure(
                    text=self._formatar_hms(saldo_restante_horas),
                    text_color="#facc15",
                )
                refs["saldo_label"].configure(
                    text=f"Usado: {self._formatar_hms(tempo_horas)}"
                )
                refs["cliente_label"].configure(text=cliente.get("nome", "-") if cliente else "-")

                minutos_restantes = round(saldo_restante_horas * 60, 2)
                self._verificar_alertas(maquina_id, maquina.get("nome", "PC"), minutos_restantes, refs)

                if saldo_restante_horas <= 0:
                    refs["saldo_label"].configure(text_color="#ff4d4d")
                    refs["card_frame"].configure(fg_color="#7f1d1d")
                    refs["led"].configure(text_color="#ef4444")

                    if maquina_id not in self.maquinas_encerrando:
                        self.maquinas_encerrando.add(maquina_id)
                        self._auto_encerrar(maquina_id, maquina.get("nome", "Maquina"))
                else:
                    refs["saldo_label"].configure(text_color="#94a3b8")
                continue

            if maquina_id in self.alertas_disparados:
                del self.alertas_disparados[maquina_id]

            visual = self._machine_visual(status)
            refs["status_label"].configure(text=visual["texto"], text_color="white")
            refs["led"].configure(text_color=visual["led"])
            refs["card_frame"].configure(fg_color=visual["card"])
            refs["cliente_label"].configure(text=visual["cliente"])
            refs["tempo_label"].configure(text=visual["tempo"], text_color=visual["tempo_color"])
            refs["saldo_label"].configure(text=visual["saldo"], text_color="#94a3b8")

    except Exception as e:
        print(f"Erro ao atualizar cronometros: {e}")

    self.after(1000, self.atualizar_cronometros)


def _dashboard_criar_card_maquina(self, maquina):
    status = (maquina.get("status") or "livre").lower()
    nome = maquina.get("nome", "PC")
    tipo = maquina.get("tipo", "PC")
    cliente_id = maquina.get("cliente_id")
    inicio = maquina.get("inicio")
    visual = self._machine_visual(status)

    frame = ctk.CTkFrame(self.container, fg_color=visual["card"], corner_radius=12, width=230, height=190)
    frame.grid_propagate(False)

    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", padx=10, pady=(10, 0))

    lbl_nome = ctk.CTkLabel(
        header,
        text=nome,
        font=ctk.CTkFont(size=18, weight="bold"),
        text_color="white",
    )
    lbl_nome.pack(side="left")

    lbl_tipo = ctk.CTkLabel(header, text=tipo.upper(), font=ctk.CTkFont(size=11), text_color="#94a3b8")
    lbl_tipo.pack(side="right")

    status_frame = ctk.CTkFrame(frame, fg_color="transparent")
    status_frame.pack(fill="x", padx=10, pady=2)

    led = ctk.CTkLabel(status_frame, text="o", text_color=visual["led"], font=("Arial", 14))
    led.pack(side="left")

    lbl_st = ctk.CTkLabel(
        status_frame,
        text=visual["texto"],
        font=ctk.CTkFont(size=12, weight="bold"),
        text_color="white",
    )
    lbl_st.pack(side="left", padx=5)

    if status == "ocupada" and inicio and cliente_id:
        cliente = self._buscar_cliente_por_id(cliente_id)
        saldo_inicial = float(cliente.get("saldo_horas") or 0) if cliente else 0.0
        tempo_horas = self._calcular_tempo_horas(inicio)
        saldo_restante = max(0.0, saldo_inicial - tempo_horas)

        tempo_txt = self._formatar_hms(saldo_restante)
        consumido_txt = f"Usado: {self._formatar_hms(tempo_horas)}"
        cliente_txt = cliente.get("nome", "N/I")[:15] if cliente else "-"
        tempo_color = "#facc15"
    else:
        tempo_txt = visual["tempo"]
        consumido_txt = visual["saldo"]
        cliente_txt = visual["cliente"]
        tempo_color = visual["tempo_color"]

    lbl_tempo = ctk.CTkLabel(frame, text=tempo_txt, font=ctk.CTkFont(size=32, weight="bold"), text_color=tempo_color)
    lbl_tempo.pack(pady=(5, 0))

    lbl_consumido = ctk.CTkLabel(frame, text=consumido_txt, font=ctk.CTkFont(size=11), text_color="#94a3b8")
    lbl_consumido.pack()

    lbl_cliente = ctk.CTkLabel(frame, text=cliente_txt, font=ctk.CTkFont(size=13), text_color="white", wraplength=180)
    lbl_cliente.pack(pady=2)

    btn_abrir = ctk.CTkButton(
        frame,
        text="CONTROLE",
        command=lambda m=maquina: self.abrir_janela_maquina(m),
        height=28,
        fg_color="#3b82f6",
        hover_color="#2563eb",
        font=ctk.CTkFont(size=12, weight="bold"),
    )
    btn_abrir.pack(side="bottom", fill="x", padx=10, pady=10)

    self.cards_refs[maquina["id"]] = {
        "card_frame": frame,
        "tempo_label": lbl_tempo,
        "saldo_label": lbl_consumido,
        "status_label": lbl_st,
        "cliente_label": lbl_cliente,
        "led": led,
    }

    return frame


def _dashboard_abrir_janela_maquina(self, maquina):
    def valor_float(valor):
        try:
            return float(valor or 0)
        except (TypeError, ValueError):
            return 0.0

    def obter_nome_funcionario():
        if isinstance(getattr(self, "funcionario_atual", None), dict):
            return self.funcionario_atual.get("nome", "Sistema")
        return "Sistema"

    def atualizar_cliente_no_cache(cliente_atualizado):
        if not cliente_atualizado:
            return

        for indice, cliente_cache in enumerate(self.clientes_cache):
            if cliente_cache.get("id") == cliente_atualizado.get("id"):
                self.clientes_cache[indice] = cliente_atualizado
                return

        self.clientes_cache.append(cliente_atualizado)

    def buscar_cliente_atualizado(cliente_id):
        try:
            resultado = buscar_cliente_service_por_id(cliente_id)
        except Exception:
            return None
        return resultado.data or None

    def formatar_texto_resumo(cliente):
        if not cliente:
            return (
                "Nenhum cliente selecionado.\n"
                "Digite nome, iniciais ou telefone e escolha uma opcao."
            )

        telefone = formatar_telefone_exibicao(cliente.get("telefone", ""))
        email = cliente.get("email") or "Sem email"
        return (
            f"Cliente: {cliente.get('nome', 'Cliente')}\n"
            f"Horas disponiveis: {valor_float(cliente.get('saldo_horas')):.2f}h\n"
            f"Saldo em dinheiro: R$ {valor_float(cliente.get('saldo_dinheiro')):.2f}\n"
            f"WhatsApp: {telefone}\n"
            f"Email: {email}"
        )

    def ler_valor_positivo(entry_widget, nome_campo):
        texto = entry_widget.get().strip().replace(",", ".")
        if not texto:
            raise ValueError(f"Informe {nome_campo}.")

        valor = float(texto)
        if valor <= 0:
            raise ValueError(f"{nome_campo} deve ser maior que zero.")

        return valor

    janela = ctk.CTkToplevel(self)
    janela.title(f"Controle - {maquina['nome']}")
    janela.geometry("640x720")
    janela.configure(fg_color="#081225")
    janela.grab_set()

    conteudo = ctk.CTkScrollableFrame(
        janela,
        fg_color="transparent",
        scrollbar_button_color="#64748b",
        scrollbar_button_hover_color="#94a3b8",
    )
    conteudo.pack(fill="both", expand=True, padx=0, pady=0)

    maquina_id = maquina["id"]
    status_atual = (maquina.get("status") or "livre").lower()
    pode_iniciar = status_atual == "livre"
    pode_encerrar = status_atual == "ocupada"
    controles_liberados = bool(self.clientes_cache) and pode_iniciar
    estado_cliente = {"selecionado": None, "filtrados": []}

    titulo = ctk.CTkLabel(
        conteudo,
        text=f"{maquina['nome']} - {maquina['tipo']}",
        font=ctk.CTkFont(size=22, weight="bold"),
        text_color="white",
    )
    titulo.pack(pady=(22, 10))

    lbl_status = ctk.CTkLabel(
        conteudo,
        text=f"Status atual: {status_atual.upper()}",
        font=ctk.CTkFont(size=16),
        text_color="#dbeafe",
    )
    lbl_status.pack(pady=6)

    ctk.CTkLabel(
        conteudo,
        text="Busque por nome, iniciais ou telefone do cliente.",
        font=ctk.CTkFont(size=13),
        text_color="#94a3b8",
    ).pack(pady=(8, 6))

    entry_busca_cliente = ctk.CTkEntry(
        conteudo,
        width=520,
        height=40,
        placeholder_text="Ex.: alan, af, 11999998888",
        state="normal" if self.clientes_cache else "disabled",
    )
    entry_busca_cliente.pack(pady=(0, 10))

    frame_sugestoes = ctk.CTkScrollableFrame(
        conteudo,
        width=560,
        height=150,
        fg_color="#0b1730",
        corner_radius=12,
    )
    frame_sugestoes.pack(fill="x", padx=24, pady=(0, 12))

    frame_resumo = ctk.CTkFrame(conteudo, fg_color="#0b1730", corner_radius=12)
    frame_resumo.pack(fill="x", padx=24, pady=(0, 12))

    ctk.CTkLabel(
        frame_resumo,
        text="Resumo do cliente",
        font=ctk.CTkFont(size=15, weight="bold"),
        text_color="white",
    ).pack(anchor="w", padx=16, pady=(12, 4))

    lbl_resumo_cliente = ctk.CTkLabel(
        frame_resumo,
        text=formatar_texto_resumo(None),
        justify="left",
        text_color="#dbeafe",
        font=ctk.CTkFont(size=13),
    )
    lbl_resumo_cliente.pack(anchor="w", padx=16, pady=(0, 14))

    frame_recarga = ctk.CTkFrame(conteudo, fg_color="#0b1730", corner_radius=12)
    frame_recarga.pack(fill="x", padx=24, pady=(0, 12))

    ctk.CTkLabel(
        frame_recarga,
        text="Recarga rapida para esta locacao",
        font=ctk.CTkFont(size=15, weight="bold"),
        text_color="white",
    ).pack(anchor="w", padx=16, pady=(12, 6))

    ctk.CTkLabel(
        frame_recarga,
        text=f"Referencia atual: R$ {PRECO_HORA:.2f} por hora.",
        font=ctk.CTkFont(size=12),
        text_color="#94a3b8",
    ).pack(anchor="w", padx=16, pady=(0, 10))

    linha_horas = ctk.CTkFrame(frame_recarga, fg_color="transparent")
    linha_horas.pack(fill="x", padx=16, pady=(0, 8))

    entry_horas_rapidas = ctk.CTkEntry(
        linha_horas,
        width=150,
        height=38,
        placeholder_text="Horas",
        state="normal" if controles_liberados else "disabled",
    )
    entry_horas_rapidas.pack(side="left", padx=(0, 8))

    linha_saldo_conta = ctk.CTkFrame(frame_recarga, fg_color="transparent")
    linha_saldo_conta.pack(fill="x", padx=16, pady=(0, 8))

    linha_dinheiro = ctk.CTkFrame(frame_recarga, fg_color="transparent")
    linha_dinheiro.pack(fill="x", padx=16, pady=(0, 14))

    entry_dinheiro_rapido = ctk.CTkEntry(
        linha_dinheiro,
        width=150,
        height=38,
        placeholder_text="Saldo em dinheiro",
        state="normal" if controles_liberados else "disabled",
    )
    entry_dinheiro_rapido.pack(side="left", padx=(0, 8))

    if not pode_iniciar:
        aviso = "Esta maquina nao pode iniciar sessao agora."
        if status_atual == "ocupada":
            aviso = "Esta maquina ja possui uma sessao em andamento."
        elif status_atual == "manutencao":
            aviso = "Esta maquina esta em manutencao."
        elif status_atual == "indisponivel":
            aviso = "Esta maquina esta indisponivel."
        elif status_atual == "inativa":
            aviso = "Esta maquina esta inativa."
        ctk.CTkLabel(conteudo, text=aviso, text_color="#fca5a5").pack(pady=(0, 10))
    elif not self.clientes_cache:
        ctk.CTkLabel(
            conteudo,
            text="Nenhum cliente cadastrado. Cadastre um cliente para iniciar a locacao.",
            text_color="#fca5a5",
        ).pack(pady=(0, 10))

    def atualizar_resumo_cliente():
        lbl_resumo_cliente.configure(text=formatar_texto_resumo(estado_cliente["selecionado"]))

    def selecionar_cliente(cliente, preencher_busca=True):
        estado_cliente["selecionado"] = cliente
        if preencher_busca:
            entry_busca_cliente.delete(0, "end")
            entry_busca_cliente.insert(0, cliente.get("nome", ""))
        atualizar_resumo_cliente()
        renderizar_sugestoes()

    def renderizar_sugestoes():
        for widget in frame_sugestoes.winfo_children():
            widget.destroy()

        termo = entry_busca_cliente.get().strip()
        clientes_filtrados = filtrar_clientes_por_termo(self.clientes_cache, termo, limite=8)
        estado_cliente["filtrados"] = clientes_filtrados

        if not self.clientes_cache:
            ctk.CTkLabel(
                frame_sugestoes,
                text="Sem clientes cadastrados.",
                text_color="#94a3b8",
            ).pack(pady=20)
            return

        if not clientes_filtrados:
            ctk.CTkLabel(
                frame_sugestoes,
                text="Nenhum cliente encontrado para este filtro.",
                text_color="#94a3b8",
            ).pack(pady=20)
            return

        for cliente in clientes_filtrados:
            telefone = formatar_telefone_exibicao(cliente.get("telefone", ""))
            selecionado = (
                estado_cliente["selecionado"] is not None
                and estado_cliente["selecionado"].get("id") == cliente.get("id")
            )

            item = ctk.CTkFrame(
                frame_sugestoes,
                fg_color="#1d4ed8" if selecionado else "#111827",
                corner_radius=10,
            )
            item.pack(fill="x", padx=4, pady=4)

            info = (
                f"{cliente.get('nome', 'Cliente')} | "
                f"{valor_float(cliente.get('saldo_horas')):.2f}h | "
                f"R$ {valor_float(cliente.get('saldo_dinheiro')):.2f} | "
                f"{telefone}"
            )

            ctk.CTkLabel(
                item,
                text=info,
                font=ctk.CTkFont(size=12, weight="bold" if selecionado else "normal"),
                text_color="white",
            ).pack(side="left", padx=12, pady=10)

            ctk.CTkButton(
                item,
                text="Selecionar" if not selecionado else "Selecionado",
                width=110,
                height=30,
                fg_color="#2563eb" if not selecionado else "#0f766e",
                hover_color="#1d4ed8" if not selecionado else "#0f766e",
                state="normal" if self.clientes_cache else "disabled",
                command=lambda c=cliente: selecionar_cliente(c),
            ).pack(side="right", padx=10, pady=8)

    def obter_cliente_selecionado():
        if not self.clientes_cache:
            messagebox.showerror("Erro", "Nenhum cliente cadastrado.")
            return None

        cliente = estado_cliente["selecionado"]
        if not cliente:
            messagebox.showerror("Erro", "Selecione um cliente nas sugestoes.")
            return None

        return cliente

    def sincronizar_cliente(cliente_id):
        cliente_atualizado = buscar_cliente_atualizado(cliente_id)
        if cliente_atualizado:
            atualizar_cliente_no_cache(cliente_atualizado)
            estado_cliente["selecionado"] = cliente_atualizado
            atualizar_resumo_cliente()
            renderizar_sugestoes()
        return cliente_atualizado

    def acao_iniciar():
        cliente = obter_cliente_selecionado()
        if not cliente:
            return

        saldo_horas = valor_float(cliente.get("saldo_horas"))
        if saldo_horas <= 0:
            messagebox.showerror(
                "Sem saldo",
                "Este cliente nao possui saldo de horas. Use a recarga rapida abaixo para adicionar horas ou usar o saldo em conta.",
            )
            return

        cliente_id = cliente["id"]

        def task():
            iniciar_sessao(cliente_id, maquina_id)
            return {"maquina": maquina, "cliente_id": cliente_id}

        def done(result, error):
            if error:
                messagebox.showerror("Erro ao iniciar", str(error))
                return
            sincronizar_cliente(result["cliente_id"])
            messagebox.showinfo("Sucesso", f"Sessao iniciada em {result['maquina']['nome']}.")
            janela.destroy()
            self.carregar_dados()

        self._run_task(task, on_done=done)

    def acao_adicionar_horas(iniciar_apos=False, usar_saldo=False):
        cliente = obter_cliente_selecionado()
        if not cliente:
            return

        if not pode_iniciar:
            messagebox.showerror("Erro", "Esta maquina nao pode iniciar locacao agora.")
            return

        try:
            horas = ler_valor_positivo(entry_horas_rapidas, "a quantidade de horas")
        except Exception as exc:
            messagebox.showerror("Erro", str(exc))
            return

        cliente_id = cliente["id"]
        funcionario = obter_nome_funcionario()

        def task():
            if usar_saldo:
                comprar_horas_com_saldo(cliente_id, horas)
            else:
                adicionar_saldo_horas(cliente_id, horas, funcionario)

            cliente_atualizado = buscar_cliente_atualizado(cliente_id)
            resultado = {
                "cliente": cliente_atualizado,
                "sessao_iniciada": False,
                "erro_inicio": None,
            }

            if iniciar_apos:
                try:
                    iniciar_sessao(cliente_id, maquina_id)
                    resultado["sessao_iniciada"] = True
                except Exception as exc:
                    resultado["erro_inicio"] = str(exc)

            return resultado

        def done(resultado, error):
            if error:
                messagebox.showerror("Erro", str(error))
                return

            if resultado.get("cliente"):
                atualizar_cliente_no_cache(resultado["cliente"])
                estado_cliente["selecionado"] = resultado["cliente"]
                atualizar_resumo_cliente()
                renderizar_sugestoes()

            entry_horas_rapidas.delete(0, "end")

            if resultado.get("sessao_iniciada"):
                messagebox.showinfo(
                    "Sucesso",
                    "Saldo atualizado e sessao iniciada com sucesso.",
                )
                janela.destroy()
                self.carregar_dados()
                return

            if resultado.get("erro_inicio"):
                messagebox.showwarning(
                    "Saldo atualizado",
                    "O saldo foi atualizado, mas nao foi possivel iniciar a sessao agora:\n"
                    f"{resultado['erro_inicio']}",
                )
                return

            if usar_saldo:
                messagebox.showinfo("Sucesso", "Horas compradas com saldo em conta.")
            else:
                messagebox.showinfo("Sucesso", "Horas adicionadas com sucesso.")

        self._run_task(task, on_done=done)

    def acao_adicionar_dinheiro():
        cliente = obter_cliente_selecionado()
        if not cliente:
            return

        if not pode_iniciar:
            messagebox.showerror("Erro", "Esta maquina nao pode iniciar locacao agora.")
            return

        try:
            valor = ler_valor_positivo(entry_dinheiro_rapido, "o valor do saldo em dinheiro")
        except Exception as exc:
            messagebox.showerror("Erro", str(exc))
            return

        cliente_id = cliente["id"]
        funcionario = obter_nome_funcionario()

        def task():
            adicionar_saldo_dinheiro(cliente_id, valor, funcionario)
            return buscar_cliente_atualizado(cliente_id)

        def done(cliente_atualizado, error):
            if error:
                messagebox.showerror("Erro", str(error))
                return

            if cliente_atualizado:
                atualizar_cliente_no_cache(cliente_atualizado)
                estado_cliente["selecionado"] = cliente_atualizado
                atualizar_resumo_cliente()
                renderizar_sugestoes()

            entry_dinheiro_rapido.delete(0, "end")
            messagebox.showinfo("Sucesso", "Saldo em dinheiro adicionado com sucesso.")

        self._run_task(task, on_done=done)

    def acao_encerrar():
        def task():
            return encerrar_sessao(maquina_id)

        def done(resultado, error):
            if error:
                messagebox.showerror("Erro ao encerrar", str(error))
                return

            if resultado.get("aviso"):
                messagebox.showinfo("Aviso", resultado["aviso"])
                janela.destroy()
                self.carregar_dados()
                return

            tempo_usado = resultado.get("tempo_usado", 0)
            saldo_restante = resultado.get("saldo_restante", 0)

            horas = int(tempo_usado)
            minutos = int((tempo_usado - horas) * 60)

            messagebox.showinfo(
                "Sessao encerrada",
                f"Tempo usado: {horas}h {minutos}min\n"
                f"Saldo restante: {self._formatar_hms(saldo_restante)}",
            )

            janela.destroy()
            self.carregar_dados()

        self._run_task(task, on_done=done)

    btn_add_horas = ctk.CTkButton(
        linha_horas,
        text="Adicionar horas",
        command=lambda: acao_adicionar_horas(iniciar_apos=False, usar_saldo=False),
        fg_color="#0f766e",
        hover_color="#0d5f59",
        width=150,
        height=38,
        state="normal" if controles_liberados else "disabled",
    )
    btn_add_horas.pack(side="left", padx=4)

    btn_add_horas_iniciar = ctk.CTkButton(
        linha_horas,
        text="Adicionar e iniciar",
        command=lambda: acao_adicionar_horas(iniciar_apos=True, usar_saldo=False),
        fg_color="#16a34a",
        hover_color="#15803d",
        width=170,
        height=38,
        state="normal" if controles_liberados else "disabled",
    )
    btn_add_horas_iniciar.pack(side="left", padx=4)

    btn_usar_saldo_iniciar = ctk.CTkButton(
        linha_saldo_conta,
        text="Usar saldo em conta e iniciar",
        command=lambda: acao_adicionar_horas(iniciar_apos=True, usar_saldo=True),
        fg_color="#7c3aed",
        hover_color="#6d28d9",
        width=230,
        height=38,
        state="normal" if controles_liberados else "disabled",
    )
    btn_usar_saldo_iniciar.pack(side="left", padx=4)

    btn_add_dinheiro = ctk.CTkButton(
        linha_dinheiro,
        text="Adicionar saldo em dinheiro",
        command=acao_adicionar_dinheiro,
        fg_color="#2563eb",
        hover_color="#1d4ed8",
        width=220,
        height=38,
        state="normal" if controles_liberados else "disabled",
    )
    btn_add_dinheiro.pack(side="left", padx=4)

    btn_iniciar = ctk.CTkButton(
        conteudo,
        text="Iniciar Sessao",
        command=acao_iniciar,
        fg_color="#16a34a",
        hover_color="#15803d",
        width=240,
        height=42,
        state="normal" if controles_liberados else "disabled",
    )
    btn_iniciar.pack(pady=12)

    btn_encerrar = ctk.CTkButton(
        conteudo,
        text="Encerrar Sessao",
        command=acao_encerrar,
        fg_color="#ef2222",
        hover_color="#dc2626",
        width=240,
        height=42,
        state="normal" if pode_encerrar else "disabled",
    )
    btn_encerrar.pack(pady=12)

    def ao_mudar_busca(_event=None):
        estado_cliente["selecionado"] = None
        atualizar_resumo_cliente()
        renderizar_sugestoes()

    def selecionar_primeiro_resultado(_event=None):
        if estado_cliente["filtrados"]:
            selecionar_cliente(estado_cliente["filtrados"][0])
        return "break"

    entry_busca_cliente.bind("<KeyRelease>", ao_mudar_busca)
    entry_busca_cliente.bind("<Return>", selecionar_primeiro_resultado)
    renderizar_sugestoes()
    atualizar_resumo_cliente()

    cliente_atual_maquina = self._buscar_cliente_por_id(maquina.get("cliente_id"))
    if cliente_atual_maquina:
        selecionar_cliente(cliente_atual_maquina)
    elif self.clientes_cache:
        entry_busca_cliente.focus()


def _dashboard_abrir_janela_seguranca_windows(self):
    if self.funcionario_atual.get("cargo") != "admin":
        messagebox.showerror("Acesso negado", "Somente administradores podem controlar o Wolf Lock.")
        return

    janela = ctk.CTkToplevel(self)
    janela.title("Seguranca Windows - Wolf Lock")
    janela.geometry("980x680")
    janela.configure(fg_color="#081225")
    janela.grab_set()

    topo = ctk.CTkFrame(janela, fg_color="#0b1730", corner_radius=12)
    topo.pack(fill="x", padx=16, pady=16)

    ctk.CTkLabel(
        topo,
        text="WOLF LOCK - Seguranca Windows",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color="white",
    ).pack(side="left", padx=16, pady=14)

    lbl_info = ctk.CTkLabel(
        topo,
        text="Fase 1: rollout limitado por WOLF_LOCK_TEST_MACHINE",
        font=ctk.CTkFont(size=12),
        text_color="#94a3b8",
    )
    lbl_info.pack(side="left", padx=10)

    container = ctk.CTkScrollableFrame(janela, fg_color="#0f172a", corner_radius=12)
    container.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    def nome_admin():
        return self.funcionario_atual.get("nome") or self.funcionario_atual.get("usuario") or "Admin"

    def carregar_linhas():
        for widget in container.winfo_children():
            widget.destroy()

        try:
            maquinas = [m for m in (self.maquinas_cache or []) if (m.get("tipo") or "").upper() == "PC"]
            status_rows = {row["computer_name"].lower(): row for row in listar_status_seguranca()}
            for maquina in maquinas:
                ensure_security_row(maquina.get("nome") or "")
            status_rows = {row["computer_name"].lower(): row for row in listar_status_seguranca()}
        except Exception as exc:
            ctk.CTkLabel(container, text=f"Erro ao carregar Wolf Lock: {exc}", text_color="#fca5a5").pack(pady=20)
            return

        if not maquinas:
            ctk.CTkLabel(container, text="Nenhum PC encontrado.", text_color="#94a3b8").pack(pady=20)
            return

        header = ctk.CTkFrame(container, fg_color="transparent")
        header.pack(fill="x", padx=8, pady=(8, 4))
        for text, width in [
            ("PC", 90),
            ("Online", 80),
            ("Usuario", 130),
            ("Modo", 120),
            ("USB", 80),
            ("Politica", 120),
            ("Ultima comunicacao", 160),
        ]:
            ctk.CTkLabel(header, text=text, width=width, anchor="w", text_color="#93c5fd").pack(side="left", padx=4)

        for maquina in maquinas:
            computer_name = maquina.get("nome") or ""
            row = status_rows.get(computer_name.lower(), {})
            online = row.get("status") == "online"
            policy_status = row.get("policy_status") or "unknown"
            modo = "CLIENTE" if row.get("client_mode") else "MANUTENCAO" if row.get("maintenance_mode") else "INCOMPLETO"
            if policy_status == "incomplete":
                modo = "INCOMPLETO"

            linha = ctk.CTkFrame(container, fg_color="#111827", corner_radius=8)
            linha.pack(fill="x", padx=8, pady=5)

            cells = [
                (computer_name, 90, "white"),
                ("Online" if online else "Offline", 80, "#22c55e" if online else "#94a3b8"),
                (row.get("current_user") or "-", 130, "#dbeafe"),
                (modo, 120, "#22c55e" if modo == "CLIENTE" else "#f59e0b" if modo == "MANUTENCAO" else "#facc15"),
                ("ON" if row.get("usb_storage_enabled") else "OFF", 80, "#22c55e" if row.get("usb_storage_enabled") else "#fca5a5"),
                (row.get("installed_policy_version") or row.get("policy_version") or "-", 120, "#dbeafe"),
                ((row.get("last_heartbeat") or "-")[:19].replace("T", " "), 160, "#94a3b8"),
            ]
            for text, width, color in cells:
                ctk.CTkLabel(linha, text=text, width=width, anchor="w", text_color=color).pack(side="left", padx=4, pady=10)

            def enviar(comando, pc=computer_name):
                if comando == "RESTART_PC":
                    if not messagebox.askyesno("Confirmar", f"Reiniciar {pc} em 10 segundos?"):
                        return

                def task():
                    return enfileirar_comando_seguranca(pc, comando, requested_by=nome_admin())

                def done(_result, error):
                    if error:
                        messagebox.showerror("Wolf Lock", str(error))
                        return
                    messagebox.showinfo("Wolf Lock", f"Comando {comando} enviado para {pc}.")
                    carregar_linhas()

                self._run_task(task, on_done=done)

            acoes = ctk.CTkFrame(linha, fg_color="transparent")
            acoes.pack(side="right", padx=8, pady=6)

            botoes = [
                ("Cliente", "CLIENT_MODE", "#16a34a"),
                ("Manut.", "MAINTENANCE_MODE", "#f59e0b"),
                ("Reaplicar", "APPLY_POLICIES", "#2563eb"),
                ("USB ON", "ENABLE_USB_STORAGE", "#0f766e"),
                ("USB OFF", "DISABLE_USB_STORAGE", "#b91c1c"),
                ("Explorer", "RESTART_EXPLORER", "#475569"),
                ("Reiniciar", "RESTART_PC", "#7f1d1d"),
            ]
            for texto, comando, cor in botoes:
                ctk.CTkButton(
                    acoes,
                    text=texto,
                    command=lambda c=comando, e=enviar: e(c),
                    width=78,
                    height=30,
                    fg_color=cor,
                ).pack(side="left", padx=2)

    ctk.CTkButton(
        topo,
        text="Atualizar",
        command=carregar_linhas,
        fg_color="#2563eb",
        width=110,
    ).pack(side="right", padx=16)

    carregar_linhas()


DashboardApp._machine_visual = _dashboard_machine_visual
DashboardApp.atualizar_cronometros = _dashboard_atualizar_cronometros
DashboardApp._criar_card_maquina = _dashboard_criar_card_maquina
DashboardApp.abrir_janela_maquina = _dashboard_abrir_janela_maquina
DashboardApp.abrir_janela_seguranca_windows = _dashboard_abrir_janela_seguranca_windows


def _executar_login():
    from app.ui.login_window_modern import LoginWindow

    def iniciar_sistema(funcionario):
        app = DashboardApp(funcionario)
        app.mainloop()

    login = LoginWindow(callback=iniciar_sistema)
    login.mainloop()


if __name__ == "__main__":
    _executar_login()
