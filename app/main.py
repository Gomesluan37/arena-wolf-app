from app.ui.dashboard import DashboardApp
from app.ui.login_window_modern import LoginWindow


def iniciar_sistema(funcionario):
    """Inicia o dashboard após login bem sucedido."""
    app = DashboardApp(funcionario)
    app.mainloop()


if __name__ == "__main__":
    login = LoginWindow(callback=iniciar_sistema)
    login.mainloop()
