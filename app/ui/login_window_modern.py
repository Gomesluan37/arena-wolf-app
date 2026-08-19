import customtkinter as ctk
from tkinter import messagebox

from app.services.auth_service import autenticar_usuario, criar_funcionario_inicial
from app.services.schema_check_service import run_schema_preflight


class LoginWindow(ctk.CTk):
    def __init__(self, callback):
        super().__init__()
        self.title("ARENA WOLF - Login")
        self.geometry("400x450")
        self.configure(fg_color="#081225")

        self.callback = callback
        self.schema_report = None

        self._montar_ui()
        self._validar_ambiente_inicial()

    def _montar_ui(self):
        container = ctk.CTkFrame(self, fg_color="#0b1730", corner_radius=15)
        container.pack(expand=True, fill="both", padx=40, pady=40)

        ctk.CTkLabel(
            container,
            text="Acesso Restrito",
            font=("Arial", 20, "bold"),
            text_color="white",
        ).pack(pady=(30, 20))

        self.entry_user = ctk.CTkEntry(container, placeholder_text="Usuario", width=250, height=40)
        self.entry_user.pack(pady=10)

        self.entry_password = ctk.CTkEntry(
            container,
            placeholder_text="Senha",
            show="*",
            width=250,
            height=40,
        )
        self.entry_password.pack(pady=10)

        btn_login = ctk.CTkButton(
            container,
            text="ENTRAR",
            command=self.validar,
            width=250,
            height=45,
            fg_color="#3b82f6",
            font=("Arial", 14, "bold"),
        )
        btn_login.pack(pady=30)

    def _validar_ambiente_inicial(self):
        self.schema_report = run_schema_preflight()
        if self.schema_report.get("ok"):
            criar_funcionario_inicial()
            return

        titulo = "Erro de conexao" if self.schema_report.get("kind") == "connectivity" else "Schema do banco"
        self.after(100, lambda: messagebox.showerror(titulo, self.schema_report["message"]))

    def validar(self):
        user = self.entry_user.get()
        passw = self.entry_password.get()

        self.schema_report = run_schema_preflight()
        if not self.schema_report.get("ok"):
            titulo = "Erro de conexao" if self.schema_report.get("kind") == "connectivity" else "Schema do banco"
            messagebox.showerror(titulo, self.schema_report["message"])
            return

        try:
            funcionario = autenticar_usuario(user, passw)
        except RuntimeError as exc:
            messagebox.showerror("Erro de conexao", str(exc))
            return

        if funcionario:
            self.destroy()
            self.callback(funcionario)
        else:
            messagebox.showerror("Erro", "Usuario ou senha incorretos.")
