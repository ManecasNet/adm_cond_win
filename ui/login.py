"""Tela de login (e criação do primeiro administrador)."""
import tkinter as tk
from tkinter import ttk


class TelaLogin(tk.Tk):
    def __init__(self, auth):
        super().__init__()
        self.auth, self.sessao = auth, None
        self.primeiro = not auth.possui_usuarios()
        self.title("Administração de Condomínio — Entrar")
        self.resizable(False, False)
        f = ttk.Frame(self, padding=28)
        f.pack()
        ttk.Label(f, text="Administração de Condomínio", font=("Segoe UI", 15, "bold")).grid(
            row=0, column=0, columnspan=2, pady=(0, 4))
        ttk.Label(f, foreground="#555", text=("Primeiro acesso: crie o administrador do sistema."
                                              if self.primeiro else "Entre com seu usuário e senha.")
                  ).grid(row=1, column=0, columnspan=2, pady=(0, 14))
        self.campos, linha = {}, 2
        itens = ([("nome", "Nome", False)] if self.primeiro else []) + [("login", "Usuário", False),
                                                                          ("senha", "Senha", True)]
        if self.primeiro:
            itens.append(("conf", "Confirmar senha", True))
        for chave, rotulo, oculto in itens:
            ttk.Label(f, text=rotulo).grid(row=linha, column=0, sticky="w", pady=4, padx=(0, 10))
            e = ttk.Entry(f, width=28, show="•" if oculto else "")
            e.grid(row=linha, column=1, pady=4)
            e.bind("<Return>", self.enviar)
            self.campos[chave] = e
            linha += 1
        self.msg = ttk.Label(f, foreground="#b00020", wraplength=300, justify="left")
        self.msg.grid(row=linha, column=0, columnspan=2, pady=(6, 0), sticky="w")
        ttk.Button(f, text="Criar e entrar" if self.primeiro else "Entrar", command=self.enviar).grid(
            row=linha + 1, column=0, columnspan=2, pady=(12, 0), sticky="ew")
        if self.primeiro:
            ttk.Label(f, foreground="#555", wraplength=300, text="A senha deve ter 8+ caracteres, com letras e números."
                      ).grid(row=linha + 2, column=0, columnspan=2, pady=(8, 0), sticky="w")
        self.update_idletasks()
        x = (self.winfo_screenwidth() - self.winfo_width()) // 2
        y = (self.winfo_screenheight() - self.winfo_height()) // 3
        self.geometry(f"+{x}+{y}")
        next(iter(self.campos.values())).focus()

    def enviar(self, _evento=None):
        v = {k: e.get() for k, e in self.campos.items()}
        try:
            if self.primeiro:
                if v["senha"] != v["conf"]:
                    raise ValueError("As senhas não conferem.")
                self.sessao = self.auth.criar_primeiro_admin(v["nome"], v["login"], v["senha"])
            else:
                self.sessao = self.auth.autenticar(v["login"], v["senha"])
        except ValueError as e:
            self.msg.config(text=str(e))
            self.campos["senha"].delete(0, "end")
            if "conf" in self.campos:
                self.campos["conf"].delete(0, "end")
            return
        self.destroy()
