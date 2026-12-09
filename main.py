from core.autenticacao import AuthService
from core.database import Banco
from core.servicos import CondominioService
from ui.app import App
from ui.login import TelaLogin


def main():
    banco = Banco("condominio.db")
    auth = AuthService(banco)
    while True:
        login = TelaLogin(auth)
        login.mainloop()
        if login.sessao is None:      # janela de login fechada
            break
        app = App(CondominioService(banco, login.sessao), auth)
        app.mainloop()
        if not app.deslogou:          # janela principal fechada
            break


if __name__ == "__main__":
    main()
