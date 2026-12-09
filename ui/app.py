"""Interface Tkinter. Não contém regra de negócio: só chama CondominioService."""
import tkinter as tk
from datetime import date, datetime
from functools import wraps
from tkinter import filedialog, messagebox, simpledialog, ttk

from core import boleto_pdf, exportacao, exportacao_xlsx, importacao, remessa
from core.dashboard import montar_dashboard
from core.seguranca import PERFIS
from core.calculos import formatar_brl, parse_decimal
from core.servicos import CATEGORIA_FUNDO, TIPOS_MORADOR
from core.validacao import formatar_cpf
from ui import graficos


def seguro(fn):
    @wraps(fn)
    def interno(self, *a, **k):
        try:
            return fn(self, *a, **k)
        except (ValueError, OSError) as e:
            messagebox.showerror("Atenção", str(e))
    return interno


def ler_data(txt) -> date:
    try:
        return datetime.strptime(txt.strip(), "%d/%m/%Y").date()
    except ValueError:
        raise ValueError("Data inválida. Use dd/mm/aaaa.")


def competencia_atual():
    return date.today().strftime("%Y-%m")


def rotulo_unidade(u):
    return f'{u["numero"]} {u["bloco"]}'.strip()


class Tabela(ttk.Frame):
    def __init__(self, master, colunas):
        super().__init__(master)
        self.chaves = [c[0] for c in colunas]
        self.tree = ttk.Treeview(self, columns=self.chaves, show="headings", selectmode="browse")
        for chave, titulo, largura in colunas:
            self.tree.heading(chave, text=titulo)
            self.tree.column(chave, width=largura, anchor="w")
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def carregar(self, linhas):
        self.tree.delete(*self.tree.get_children())
        for i, l in enumerate(linhas):
            self.tree.insert("", "end", iid=str(l.get("id", i)), values=[l[c] for c in self.chaves])

    def selecionado(self):
        s = self.tree.selection()
        return int(s[0]) if s else None


class Aba(ttk.Frame):
    def __init__(self, master, servico):
        super().__init__(master, padding=8)
        self.svc = servico

    def ao_exibir(self):
        pass

    def barra(self):
        f = ttk.Frame(self)
        f.pack(fill="x", pady=(0, 6))
        return f

    def campo(self, barra, rotulo, largura=12, valor=""):
        ttk.Label(barra, text=rotulo).pack(side="left", padx=(0, 3))
        e = ttk.Entry(barra, width=largura)
        e.insert(0, valor)
        e.pack(side="left", padx=(0, 10))
        return e

    def botao(self, barra, texto, cmd, escrita=False):
        b = ttk.Button(barra, text=texto, command=cmd)
        if escrita and not self.svc.pode("escrita"):
            b.state(["disabled"])
        b.pack(side="left", padx=(0, 6))

    def escolher_arquivo(self, salvar, nome="", tipos=None, ext=".csv"):
        tipos = tipos or [("CSV", "*.csv")]
        if salvar:
            return filedialog.asksaveasfilename(defaultextension=ext, filetypes=tipos, initialfile=nome)
        return filedialog.askopenfilename(filetypes=tipos)

    def mostrar_importacao(self, rel):
        msg = f"{rel.importados} registro(s) importado(s)."
        if rel.erros:
            msg += f"\n{len(rel.erros)} erro(s):\n" + "\n".join(f"Linha {n}: {m}" for n, m in rel.erros[:10])
        messagebox.showinfo("Importação", msg)


class AbaUnidades(Aba):
    def __init__(self, master, servico):
        super().__init__(master, servico)
        b = self.barra()
        self.e_num = self.campo(b, "Unidade", 7)
        self.e_bloco = self.campo(b, "Bloco", 6)
        self.e_prop = self.campo(b, "Proprietário", 22)
        self.e_fr = self.campo(b, "Fração ideal", 8)
        b2 = self.barra()
        self.botao(b2, "Adicionar", self.adicionar, True)
        self.botao(b2, "Importar CSV", self.importar, True)
        self.botao(b2, "Exportar CSV", self.exportar)
        self.tab = Tabela(self, [("numero", "Unidade", 80), ("bloco", "Bloco", 80),
                                 ("proprietario", "Proprietário", 380), ("fracao_ideal", "Fração ideal", 120)])
        self.tab.pack(fill="both", expand=True)
        self.ao_exibir()

    def ao_exibir(self):
        self.tab.carregar(self.svc.listar_unidades())

    @seguro
    def adicionar(self):
        fr = parse_decimal(self.e_fr.get() or "0")
        self.svc.cadastrar_unidade(self.e_num.get(), self.e_bloco.get(), self.e_prop.get(), fr)
        for e in (self.e_num, self.e_bloco, self.e_prop, self.e_fr):
            e.delete(0, "end")
        self.ao_exibir()

    @seguro
    def importar(self):
        if p := self.escolher_arquivo(False):
            self.mostrar_importacao(importacao.importar_unidades(p, self.svc))
            self.ao_exibir()

    @seguro
    def exportar(self):
        if p := self.escolher_arquivo(True, "unidades.csv"):
            exportacao.exportar_unidades(p, self.svc)


class AbaMoradores(Aba):
    def __init__(self, master, servico):
        super().__init__(master, servico)
        self.mapa, self.dados = {}, {}
        b = self.barra()
        ttk.Label(b, text="Unidade").pack(side="left", padx=(0, 3))
        self.cb_un = ttk.Combobox(b, width=9, state="readonly")
        self.cb_un.pack(side="left", padx=(0, 10))
        self.e_nome = self.campo(b, "Nome", 24)
        ttk.Label(b, text="Tipo").pack(side="left", padx=(0, 3))
        self.cb_tipo = ttk.Combobox(b, values=list(TIPOS_MORADOR), width=12, state="readonly")
        self.cb_tipo.current(0)
        self.cb_tipo.pack(side="left")
        b2 = self.barra()
        self.e_cpf = self.campo(b2, "CPF", 14)
        self.e_tel = self.campo(b2, "Telefone", 14)
        self.e_mail = self.campo(b2, "E-mail", 24)
        b3 = self.barra()
        self.botao(b3, "Adicionar", self.adicionar, True)
        self.botao(b3, "Ativar / Inativar selecionado", self.alternar, True)
        self.botao(b3, "Importar CSV", self.importar, True)
        self.botao(b3, "Exportar CSV", self.exportar)
        self.var_inativos = tk.BooleanVar(value=False)
        ttk.Checkbutton(b3, text="Mostrar inativos", variable=self.var_inativos,
                        command=self.ao_exibir).pack(side="left", padx=10)
        self.tab = Tabela(self, [("unidade", "Unidade", 70), ("nome", "Nome", 220), ("tipo", "Tipo", 90),
                                 ("cpf", "CPF", 110), ("telefone", "Telefone", 110), ("email", "E-mail", 200),
                                 ("situacao", "Situação", 70)])
        self.tab.pack(fill="both", expand=True)
        self.ao_exibir()

    def ao_exibir(self):
        unidades = self.svc.listar_unidades()
        self.mapa = {rotulo_unidade(u): u["id"] for u in unidades}
        self.cb_un["values"] = list(self.mapa)
        if self.mapa and not self.cb_un.get():
            self.cb_un.current(0)
        rows = self.svc.listar_moradores(somente_ativos=not self.var_inativos.get())
        self.dados = {m["id"]: m for m in rows}
        self.tab.carregar([{"id": m["id"], "unidade": rotulo_unidade(m), "nome": m["nome"], "tipo": m["tipo"],
                            "cpf": formatar_cpf(m["cpf"]), "telefone": m["telefone"], "email": m["email"],
                            "situacao": "Ativo" if m["ativo"] else "Inativo"} for m in rows])

    @seguro
    def adicionar(self):
        if self.cb_un.get() not in self.mapa:
            raise ValueError("Cadastre e selecione uma unidade.")
        self.svc.cadastrar_morador(self.mapa[self.cb_un.get()], self.e_nome.get(), self.cb_tipo.get(),
                                   self.e_cpf.get(), self.e_tel.get(), self.e_mail.get())
        for e in (self.e_nome, self.e_cpf, self.e_tel, self.e_mail):
            e.delete(0, "end")
        self.ao_exibir()

    @seguro
    def alternar(self):
        mid = self.tab.selecionado()
        if mid is None:
            raise ValueError("Selecione um morador.")
        self.svc.alterar_situacao_morador(mid, not self.dados[mid]["ativo"])
        self.ao_exibir()

    @seguro
    def importar(self):
        if p := self.escolher_arquivo(False):
            self.mostrar_importacao(importacao.importar_moradores(p, self.svc))
            self.ao_exibir()

    @seguro
    def exportar(self):
        if p := self.escolher_arquivo(True, "moradores.csv"):
            exportacao.exportar_moradores(p, self.svc)


class AbaDespesas(Aba):
    def __init__(self, master, servico):
        super().__init__(master, servico)
        b = self.barra()
        self.e_comp = self.campo(b, "Competência (AAAA-MM)", 9, competencia_atual())
        self.e_desc = self.campo(b, "Descrição", 24)
        self.e_cat = self.campo(b, "Categoria", 14)
        self.e_val = self.campo(b, "Valor", 10)
        b2 = self.barra()
        self.botao(b2, "Adicionar", self.adicionar, True)
        self.botao(b2, "Listar competência", self.ao_exibir)
        self.botao(b2, "Importar CSV", self.importar, True)
        self.lbl_total = ttk.Label(b2, text="", font=("Segoe UI", 9, "bold"))
        self.lbl_total.pack(side="right")
        ttk.Label(self, foreground="#555",
                  text=f'Dica: despesas com categoria "{CATEGORIA_FUNDO}" saem do fundo e não entram no rateio.'
                  ).pack(anchor="w")
        self.tab = Tabela(self, [("descricao", "Descrição", 380), ("categoria", "Categoria", 160),
                                 ("valor", "Valor", 120)])
        self.tab.pack(fill="both", expand=True)
        self.ao_exibir()

    @seguro
    def ao_exibir(self):
        comp = self.e_comp.get()
        rows = self.svc.listar_despesas(comp)
        self.tab.carregar([{**r, "valor": formatar_brl(r["valor"])} for r in rows])
        r = self.svc.resumo_competencia(comp)
        self.lbl_total.config(text=f'Ordinárias: {formatar_brl(r["ordinarias"])}  |  '
                                   f'Fundo ({r["fundo_pct"]}%): {formatar_brl(r["fundo_previsto"])}  |  '
                                   f'A ratear: {formatar_brl(r["a_ratear"])}')

    @seguro
    def adicionar(self):
        self.svc.lancar_despesa(self.e_comp.get(), self.e_desc.get(), parse_decimal(self.e_val.get()),
                                self.e_cat.get())
        self.e_desc.delete(0, "end")
        self.e_val.delete(0, "end")
        self.ao_exibir()

    @seguro
    def importar(self):
        if p := self.escolher_arquivo(False):
            self.mostrar_importacao(importacao.importar_despesas(p, self.svc))
            self.ao_exibir()


class AbaCobrancas(Aba):
    def __init__(self, master, servico):
        super().__init__(master, servico)
        b = self.barra()
        self.e_comp = self.campo(b, "Competência", 9, competencia_atual())
        self.e_venc = self.campo(b, "Vencimento", 11, date.today().replace(day=10).strftime("%d/%m/%Y"))
        ttk.Label(b, text="Rateio").pack(side="left", padx=(0, 3))
        self.cb = ttk.Combobox(b, values=["Fração ideal", "Igual"], width=12, state="readonly")
        self.cb.current(0)
        self.cb.pack(side="left")
        self.lbl_fundo = ttk.Label(b, font=("Segoe UI", 9, "bold"))
        self.lbl_fundo.pack(side="right")
        b2 = self.barra()
        self.botao(b2, "Gerar cobranças", self.gerar, True)
        self.botao(b2, "Listar", self.atualizar)
        self.botao(b2, "Registrar pagamento (hoje)", self.pagar, True)
        b3 = self.barra()
        self.botao(b3, "Boletos PDF (selecionada ou todas em aberto)", self.boletos)
        self.botao(b3, "Remessa CNAB 400", self.remessa)
        self.botao(b3, "Excel (.xlsx)", self.excel)
        self.botao(b3, "CSV", self.exportar)
        self.tab = Tabela(self, [("unidade", "Unidade", 80), ("proprietario", "Proprietário", 230),
                                 ("valor", "Valor", 100), ("fundo", "Fundo reserva", 100),
                                 ("vencimento", "Vencimento", 90), ("situacao", "Situação", 80),
                                 ("valor_pago", "Valor pago", 100)])
        self.tab.pack(fill="both", expand=True)

    def ao_exibir(self):
        self.lbl_fundo.config(text=f"Saldo do fundo de reserva: {formatar_brl(self.svc.saldo_fundo())}")

    @seguro
    def atualizar(self):
        rows = self.svc.listar_cobrancas(self.e_comp.get())
        self.tab.carregar([{
            "id": c["id"], "unidade": rotulo_unidade(c), "proprietario": c["proprietario"],
            "valor": formatar_brl(c["valor"]), "fundo": formatar_brl(c["fundo"]),
            "vencimento": c["vencimento"].strftime("%d/%m/%Y"),
            "situacao": "Paga" if c["pago_em"] else "Em aberto",
            "valor_pago": formatar_brl(c["valor_pago"]) if c["valor_pago"] is not None else ""} for c in rows])
        self.ao_exibir()

    @seguro
    def gerar(self):
        criterio = "igual" if self.cb.get() == "Igual" else "fracao"
        self.svc.gerar_cobrancas(self.e_comp.get(), ler_data(self.e_venc.get()), criterio)
        self.atualizar()

    @seguro
    def pagar(self):
        cid = self.tab.selecionado()
        if cid is None:
            raise ValueError("Selecione uma cobrança.")
        enc = self.svc.registrar_pagamento(cid, date.today())
        messagebox.showinfo("Pagamento", f"Total pago: {formatar_brl(enc.total)}\n"
                            f"Multa: {formatar_brl(enc.multa)} | Juros: {formatar_brl(enc.juros)}")
        self.atualizar()

    def _boletos(self):
        sel = self.tab.selecionado()
        return self.svc.montar_boletos(self.e_comp.get(), [sel] if sel is not None else None)

    @seguro
    def boletos(self):
        bs = self._boletos()
        if p := self.escolher_arquivo(True, f"boletos_{self.e_comp.get()}.pdf", [("PDF", "*.pdf")], ".pdf"):
            boleto_pdf.gerar_boletos_pdf(p, bs)
            messagebox.showinfo("Boletos", f"{len(bs)} boleto(s) gerado(s).")

    @seguro
    def remessa(self):
        bs = self._boletos()
        if p := self.escolher_arquivo(True, f"remessa_{self.e_comp.get()}.rem", [("Remessa", "*.rem")], ".rem"):
            n = remessa.gerar_remessa(p, bs)
            messagebox.showinfo("Remessa", f"{n} título(s) na remessa.\nConfira o layout com o manual do seu banco "
                                           "antes de enviar.")

    @seguro
    def excel(self):
        if p := self.escolher_arquivo(True, f"condominio_{self.e_comp.get()}.xlsx",
                                      [("Excel", "*.xlsx")], ".xlsx"):
            exportacao_xlsx.exportar_xlsx(p, self.svc, self.e_comp.get())

    @seguro
    def exportar(self):
        if p := self.escolher_arquivo(True, f"cobrancas_{self.e_comp.get()}.csv"):
            exportacao.exportar_cobrancas(p, self.svc, self.e_comp.get())


class AbaInadimplencia(Aba):
    def __init__(self, master, servico):
        super().__init__(master, servico)
        b = self.barra()
        self.botao(b, "Atualizar", self.ao_exibir)
        self.botao(b, "Exportar CSV", self.exportar)
        self.tab = Tabela(self, [("unidade", "Unidade", 90), ("competencia", "Competência", 90),
                                 ("vencimento", "Vencimento", 90), ("dias", "Atraso (d)", 70),
                                 ("valor", "Valor", 100), ("multa", "Multa", 90),
                                 ("juros", "Juros", 90), ("total", "Total", 110)])
        self.tab.pack(fill="both", expand=True)
        self.ao_exibir()

    @seguro
    def ao_exibir(self):
        self.tab.carregar([{
            "id": c["id"], "unidade": rotulo_unidade(c), "competencia": c["competencia"],
            "vencimento": c["vencimento"].strftime("%d/%m/%Y"), "dias": c["encargos"].dias_atraso,
            "valor": formatar_brl(c["valor"]), "multa": formatar_brl(c["encargos"].multa),
            "juros": formatar_brl(c["encargos"].juros), "total": formatar_brl(c["encargos"].total)}
            for c in self.svc.inadimplentes()])

    @seguro
    def exportar(self):
        if p := self.escolher_arquivo(True, "inadimplentes.csv"):
            exportacao.exportar_inadimplentes(p, self.svc)


class AbaConfig(Aba):
    CAMPOS = [("cedente_nome", "Beneficiário (condomínio)", 40), ("cedente_cnpj", "CNPJ", 20),
              ("banco", "Banco (3 dígitos)", 6), ("agencia", "Agência", 8), ("conta", "Conta", 12),
              ("carteira", "Carteira", 6), ("fundo_reserva_pct", "Fundo de reserva (%)", 6),
              ("multa_pct", "Multa (%)", 6), ("juros_pct", "Juros ao mês (%)", 6)]

    def __init__(self, master, servico):
        super().__init__(master, servico)
        self.entradas = {}
        for i, (chave, rotulo, larg) in enumerate(self.CAMPOS):
            ttk.Label(self, text=rotulo).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            e = ttk.Entry(self, width=larg)
            e.grid(row=i, column=1, sticky="w")
            self.entradas[chave] = e
        ttk.Button(self, text="Salvar", command=self.salvar).grid(row=len(self.CAMPOS), column=1,
                                                                  sticky="w", pady=10)
        self.lbl = ttk.Label(self, foreground="#555", wraplength=600, text=(
            "O fundo de reserva é somado automaticamente ao rateio mensal. "
            "Os dados do beneficiário são usados nos boletos e na remessa."))
        self.lbl.grid(row=len(self.CAMPOS) + 1, column=0, columnspan=2, sticky="w")
        self.ao_exibir()

    def ao_exibir(self):
        cfg = self.svc.config()
        for k, e in self.entradas.items():
            e.delete(0, "end")
            e.insert(0, cfg[k])

    @seguro
    def salvar(self):
        self.svc.salvar_config(**{k: e.get() for k, e in self.entradas.items()})
        self.ao_exibir()
        messagebox.showinfo("Configurações", "Configurações salvas.")


class AbaDashboard(Aba):
    def __init__(self, master, servico):
        super().__init__(master, servico)
        b = self.barra()
        self.e_comp = self.campo(b, "Competência (AAAA-MM)", 9, competencia_atual())
        self.botao(b, "Atualizar", self.ao_exibir)
        self.dados = None
        grade = ttk.Frame(self)
        grade.pack(fill="x")
        self.cards = {}
        for i, (chave, titulo) in enumerate([
                ("cobrado", "Cobrado no mês"), ("recebido", "Recebido"), ("em_aberto", "Em aberto"),
                ("adimplencia", "Adimplência (unidades)"), ("despesas", "Despesas ordinárias"),
                ("inadimplencia", "Inadimplência total"), ("fundo", "Fundo de reserva (saldo)")]):
            f = tk.Frame(grade, bg="#f4f6f8", highlightbackground="#d5d9de", highlightthickness=1, padx=10, pady=6)
            f.grid(row=i // 4, column=i % 4, sticky="nsew", padx=4, pady=4)
            grade.columnconfigure(i % 4, weight=1)
            tk.Label(f, text=titulo, bg="#f4f6f8", fg="#555", font=("Segoe UI", 8)).pack(anchor="w")
            v = tk.Label(f, text="—", bg="#f4f6f8", font=("Segoe UI", 14, "bold"))
            v.pack(anchor="w")
            sub = tk.Label(f, text="", bg="#f4f6f8", fg="#777", font=("Segoe UI", 8))
            sub.pack(anchor="w")
            self.cards[chave] = (v, sub)
        meio = ttk.Frame(self)
        meio.pack(fill="both", expand=True, pady=(6, 0))
        self.c_serie = tk.Canvas(meio, bg="white", height=200, highlightthickness=1, highlightbackground="#d5d9de")
        self.c_desp = tk.Canvas(meio, bg="white", height=200, highlightthickness=1, highlightbackground="#d5d9de")
        self.c_aging = tk.Canvas(meio, bg="white", height=180, highlightthickness=1, highlightbackground="#d5d9de")
        self.c_serie.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=4, pady=4)
        self.c_desp.grid(row=0, column=2, sticky="nsew", padx=4, pady=4)
        self.c_aging.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        self.top = Tabela(meio, [("unidade", "Unidade", 70), ("nome", "Maiores inadimplentes", 220),
                                 ("dias", "Atraso (d)", 70), ("total", "Total devido", 110)])
        self.top.grid(row=1, column=1, columnspan=2, sticky="nsew", padx=4, pady=4)
        for col, peso in ((0, 3), (1, 2), (2, 3)):
            meio.columnconfigure(col, weight=peso)
        meio.rowconfigure(0, weight=1)
        meio.rowconfigure(1, weight=1)
        for c in (self.c_serie, self.c_desp, self.c_aging):
            c.bind("<Configure>", lambda e: self.after_idle(self.desenhar))

    @seguro
    def ao_exibir(self):
        self.dados = montar_dashboard(self.svc, self.e_comp.get().strip())
        k = self.dados["kpis"]
        ad = k["adimplencia_pct"]
        textos = {
            "cobrado": (formatar_brl(k["cobrado"]), f'{k["n_cobrancas"]} cobrança(s)', "#1F4E78"),
            "recebido": (formatar_brl(k["recebido"]), f'{k["n_pagas"]} paga(s)', "#2e7d32"),
            "em_aberto": (formatar_brl(k["em_aberto"]), f'{k["n_cobrancas"] - k["n_pagas"]} pendente(s)', "#b26a00"),
            "adimplencia": ("—" if ad is None else f"{ad:.0f}%", "pagaram a competência", "#2e7d32" if (ad or 0) >= 80 else "#b00020"),
            "despesas": (formatar_brl(k["despesas"]), "base do rateio", "#333"),
            "inadimplencia": (formatar_brl(k["inad_total"]), f'{k["inad_unidades"]} unidade(s) em atraso', "#b00020" if k["inad_unidades"] else "#2e7d32"),
            "fundo": (formatar_brl(k["fundo_saldo"]), "acumulado", "#333")}
        for chave, (valor, sub, cor) in textos.items():
            self.cards[chave][0].config(text=valor, fg=cor)
            self.cards[chave][1].config(text=sub)
        self.top.carregar([{"id": i, "unidade": u["unidade"], "nome": u["nome"], "dias": u["dias"],
                            "total": formatar_brl(u["total"])} for i, u in enumerate(self.dados["top_inadimplentes"])])
        self.desenhar()

    def desenhar(self):
        d = self.dados
        if not d:
            return
        graficos.barras_agrupadas(self.c_serie, "Cobrado × recebido × em aberto (6 meses)",
                                  [x["competencia"] for x in d["serie"]],
                                  [("Cobrado", [x["cobrado"] for x in d["serie"]]),
                                   ("Recebido", [x["recebido"] for x in d["serie"]]),
                                   ("Em aberto", [x["em_aberto"] for x in d["serie"]])])
        graficos.barras_horizontais(self.c_desp, "Despesas por categoria", d["despesas_categoria"], "#4C72B0",
                                    formatar_brl)
        graficos.barras_horizontais(self.c_aging, "Inadimplência por faixa de atraso",
                                    [(f"{f} ({q})", v) for f, q, v in d["aging"] if q], "#C44E52", formatar_brl)


class AbaUsuarios(Aba):
    def __init__(self, master, servico, auth):
        super().__init__(master, servico)
        self.auth, self.dados = auth, {}
        b = self.barra()
        self.e_nome = self.campo(b, "Nome", 22)
        self.e_login = self.campo(b, "Login", 14)
        ttk.Label(b, text="Perfil").pack(side="left", padx=(0, 3))
        self.cb = ttk.Combobox(b, values=list(PERFIS), width=10, state="readonly")
        self.cb.current(1)
        self.cb.pack(side="left", padx=(0, 10))
        self.e_senha = self.campo(b, "Senha", 14)
        self.e_senha.config(show="•")
        b2 = self.barra()
        self.botao(b2, "Adicionar usuário", self.adicionar)
        self.botao(b2, "Aplicar perfil ao selecionado", self.perfil)
        self.botao(b2, "Ativar / Inativar", self.alternar)
        self.botao(b2, "Redefinir senha", self.redefinir)
        self.tab = Tabela(self, [("login", "Login", 110), ("nome", "Nome", 220), ("perfil", "Perfil", 90),
                                 ("situacao", "Situação", 80), ("ultimo", "Último acesso", 140)])
        self.tab.pack(fill="both", expand=True)
        ttk.Label(self, text="Auditoria (últimas ações)", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 2))
        self.aud = Tabela(self, [("quando", "Data/hora", 140), ("usuario", "Usuário", 100),
                                 ("acao", "Ação", 160), ("detalhe", "Detalhe", 380)])
        self.aud.pack(fill="both", expand=True)

    @property
    def sessao(self):
        return self.svc.sessao

    @seguro
    def ao_exibir(self):
        us = self.auth.listar_usuarios(self.sessao)
        self.dados = {u["id"]: u for u in us}
        self.tab.carregar([{"id": u["id"], "login": u["login"], "nome": u["nome"], "perfil": u["perfil"],
                            "situacao": "Ativo" if u["ativo"] else "Inativo",
                            "ultimo": (u["ultimo_acesso"] or "—").replace("T", " ")} for u in us])
        self.aud.carregar([{"id": a["id"], "quando": a["quando"].replace("T", " "), "usuario": a["usuario"],
                            "acao": a["acao"], "detalhe": a["detalhe"]} for a in self.auth.listar_auditoria(self.sessao)])

    def _sel(self):
        uid = self.tab.selecionado()
        if uid is None:
            raise ValueError("Selecione um usuário.")
        return uid

    @seguro
    def adicionar(self):
        self.auth.criar_usuario(self.sessao, self.e_nome.get(), self.e_login.get(), self.cb.get(), self.e_senha.get())
        for e in (self.e_nome, self.e_login, self.e_senha):
            e.delete(0, "end")
        self.ao_exibir()

    @seguro
    def perfil(self):
        self.auth.alterar_perfil(self.sessao, self._sel(), self.cb.get())
        self.ao_exibir()

    @seguro
    def alternar(self):
        uid = self._sel()
        self.auth.definir_ativo(self.sessao, uid, not self.dados[uid]["ativo"])
        self.ao_exibir()

    @seguro
    def redefinir(self):
        uid = self._sel()
        nova = simpledialog.askstring("Redefinir senha", f"Nova senha para {self.dados[uid]['login']}:",
                                      show="•", parent=self)
        if nova:
            self.auth.redefinir_senha(self.sessao, uid, nova)
            messagebox.showinfo("Usuários", "Senha redefinida.")
            self.ao_exibir()


class App(tk.Tk):
    def __init__(self, servico, auth):
        super().__init__()
        self.svc, self.auth, self.deslogou = servico, auth, False
        sessao = servico.sessao
        self.title("Administração de Condomínio")
        self.geometry("1060x700")
        topo = ttk.Frame(self, padding=(10, 6))
        topo.pack(fill="x")
        ttk.Label(topo, text=f"{sessao.nome}  ({sessao.perfil})", font=("Segoe UI", 9, "bold")).pack(side="left")
        ttk.Button(topo, text="Sair", command=self.sair).pack(side="right")
        ttk.Button(topo, text="Alterar minha senha", command=self.trocar_senha).pack(side="right", padx=6)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        abas = [(AbaDashboard, "Dashboard"), (AbaUnidades, "Unidades"), (AbaMoradores, "Moradores"),
                (AbaDespesas, "Despesas"), (AbaCobrancas, "Cobranças"), (AbaInadimplencia, "Inadimplência")]
        if servico.pode("admin"):
            abas += [(AbaConfig, "Configurações"), (AbaUsuarios, "Usuários")]
        for cls, titulo in abas:
            aba = cls(nb, servico, auth) if cls is AbaUsuarios else cls(nb, servico)
            nb.add(aba, text=titulo)
        nb.bind("<<NotebookTabChanged>>", lambda e: nb.nametowidget(nb.select()).ao_exibir())
        self.after(200, lambda: nb.nametowidget(nb.select()).ao_exibir())

    def sair(self):
        self.deslogou = True
        self.destroy()

    def trocar_senha(self):
        pedir = lambda t: simpledialog.askstring("Alterar senha", t, show="•", parent=self)
        atual = pedir("Senha atual:")
        if not atual:
            return
        nova = pedir("Nova senha (8+ caracteres, letras e números):")
        if not nova or nova != pedir("Repita a nova senha:"):
            messagebox.showerror("Atenção", "As senhas novas não conferem.")
            return
        try:
            self.auth.trocar_senha(self.svc.sessao, atual, nova)
            messagebox.showinfo("Senha", "Senha alterada.")
        except ValueError as e:
            messagebox.showerror("Atenção", str(e))
