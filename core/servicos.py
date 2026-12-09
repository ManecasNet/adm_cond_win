"""Regras de negócio. É a única porta de entrada da interface."""
import re
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from functools import wraps

from . import calculos as calc
from .boleto import Boleto, Cedente
from .database import Banco
from .seguranca import Sessao, pode
from .validacao import validar_cpf

CATEGORIA_FUNDO = "Fundo de reserva"   # despesas com esta categoria saem do fundo e NÃO entram no rateio
TIPOS_MORADOR = ("proprietario", "inquilino")
CONFIG_PADRAO = {"multa_pct": "2", "juros_pct": "1", "fundo_reserva_pct": "10",
                 "cedente_nome": "", "cedente_cnpj": "", "banco": "237", "agencia": "", "conta": "",
                 "carteira": "09"}
_PCT = ("multa_pct", "juros_pct", "fundo_reserva_pct")
_COMPETENCIA = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def validar_competencia(c: str) -> str:
    c = (c or "").strip()
    if not _COMPETENCIA.match(c):
        raise ValueError("Competência inválida. Use AAAA-MM (ex.: 2026-10).")
    return c


def requer(permissao):
    """Exige a permissão da sessão (se houver) e registra a ação na auditoria.
    Sem sessão (scripts/testes) não há restrição; o aplicativo sempre informa a sessão."""
    def deco(fn):
        @wraps(fn)
        def interno(self, *a, **k):
            if self.sessao is not None and not pode(self.sessao.perfil, permissao):
                raise PermissionError("Seu perfil não tem permissão para esta ação.")
            r = fn(self, *a, **k)
            if self.sessao is not None:
                self.banco.registrar_auditoria(datetime.now().isoformat(timespec="seconds"), self.sessao.login,
                                               fn.__name__, ", ".join(str(x) for x in a[:3])[:200])
            return r
        return interno
    return deco


class CondominioService:
    def __init__(self, banco: Banco, sessao: Sessao | None = None):
        self.banco, self.sessao = banco, sessao

    def pode(self, permissao: str) -> bool:
        return self.sessao is None or pode(self.sessao.perfil, permissao)

    # ---- configurações
    def config(self) -> dict:
        return {**CONFIG_PADRAO, **self.banco.obter_config()}

    @requer("admin")
    def salvar_config(self, **itens):
        limpos = {}
        for k, v in itens.items():
            if k not in CONFIG_PADRAO:
                raise ValueError(f"Configuração desconhecida: {k}")
            v = str(v).strip()
            if k in _PCT:
                d = calc.parse_decimal(v or "0")
                if not 0 <= d <= 100:
                    raise ValueError("Percentuais devem estar entre 0 e 100.")
                v = str(d)
            elif k == "banco" and v and not re.fullmatch(r"\d{3}", v):
                raise ValueError("O código do banco deve ter 3 dígitos.")
            elif k == "cedente_cnpj" and v:
                v = re.sub(r"\D", "", v)
                if len(v) != 14:
                    raise ValueError("O CNPJ deve ter 14 dígitos.")
            limpos[k] = v
        self.banco.salvar_config(limpos)

    @property
    def multa_pct(self) -> Decimal:
        return Decimal(self.config()["multa_pct"])

    @property
    def juros_mes_pct(self) -> Decimal:
        return Decimal(self.config()["juros_pct"])

    # ---- unidades
    @requer("escrita")
    def cadastrar_unidade(self, numero, bloco="", proprietario="", fracao_ideal=0):
        numero = str(numero).strip()
        if not numero:
            raise ValueError("Informe o número da unidade.")
        fracao = Decimal(str(fracao_ideal or 0))
        if fracao < 0:
            raise ValueError("A fração ideal não pode ser negativa.")
        try:
            return self.banco.inserir_unidade(numero, str(bloco).strip(),
                                              str(proprietario).strip(), float(fracao))
        except sqlite3.IntegrityError:
            raise ValueError(f"Unidade {numero} {bloco} já cadastrada.")

    def listar_unidades(self):
        return self.banco.listar_unidades()

    def buscar_unidade(self, numero, bloco=""):
        return self.banco.buscar_unidade(str(numero).strip(), str(bloco).strip())

    # ---- moradores e inquilinos
    @requer("escrita")
    def cadastrar_morador(self, unidade_id, nome, tipo="proprietario", cpf="", telefone="", email=""):
        nome, tipo = str(nome).strip(), str(tipo).strip().lower()
        if not nome:
            raise ValueError("Informe o nome.")
        if tipo not in TIPOS_MORADOR:
            raise ValueError("Tipo inválido: use 'proprietario' ou 'inquilino'.")
        if not self.banco.obter_unidade(unidade_id):
            raise ValueError("Unidade não encontrada.")
        email = str(email).strip()
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("E-mail inválido.")
        return self.banco.inserir_morador(unidade_id, nome, tipo, validar_cpf(cpf),
                                          str(telefone).strip(), email)

    def listar_moradores(self, unidade_id=None, somente_ativos=True):
        return self.banco.listar_moradores(unidade_id, somente_ativos)

    @requer("escrita")
    def alterar_situacao_morador(self, morador_id, ativo: bool):
        self.banco.definir_morador_ativo(morador_id, ativo)

    def _sacado(self, unidade_id, nome_padrao):
        """Pagador do boleto: proprietário ativo cadastrado (com CPF); senão o nome da unidade."""
        for m in self.banco.listar_moradores(unidade_id):
            if m["tipo"] == "proprietario":
                return m["nome"], m["cpf"]
        return nome_padrao or "Condômino", ""

    # ---- despesas
    @requer("escrita")
    def lancar_despesa(self, competencia, descricao, valor, categoria=""):
        competencia = validar_competencia(competencia)
        valor = calc.q(valor)
        if not str(descricao).strip():
            raise ValueError("Informe a descrição da despesa.")
        if valor <= 0:
            raise ValueError("O valor deve ser maior que zero.")
        return self.banco.inserir_despesa(competencia, str(descricao).strip(),
                                          str(categoria).strip(), calc.para_centavos(valor))

    def listar_despesas(self, competencia):
        rows = self.banco.listar_despesas(validar_competencia(competencia))
        return [{**r, "valor": calc.de_centavos(r["valor_centavos"])} for r in rows]

    @staticmethod
    def _eh_fundo(d):
        return d["categoria"].strip().lower() == CATEGORIA_FUNDO.lower()

    def total_despesas(self, competencia) -> Decimal:
        """Despesas ordinárias (base do rateio). Exclui saídas do fundo de reserva."""
        return sum((d["valor"] for d in self.listar_despesas(competencia) if not self._eh_fundo(d)),
                   Decimal("0.00"))

    # ---- fundo de reserva
    def saldo_fundo(self) -> Decimal:
        entradas = calc.de_centavos(self.banco.fundo_arrecadado())
        saidas = calc.de_centavos(self.banco.soma_despesas_categoria(CATEGORIA_FUNDO))
        return entradas - saidas

    def resumo_competencia(self, competencia) -> dict:
        competencia = validar_competencia(competencia)
        ordin = self.total_despesas(competencia)
        pct = Decimal(self.config()["fundo_reserva_pct"])
        cobs = self.listar_cobrancas(competencia)
        zero = Decimal("0.00")
        return {
            "competencia": competencia, "ordinarias": ordin, "fundo_pct": pct,
            "fundo_previsto": calc.q(ordin * pct / 100), "a_ratear": ordin + calc.q(ordin * pct / 100),
            "saidas_fundo": sum((d["valor"] for d in self.listar_despesas(competencia) if self._eh_fundo(d)), zero),
            "cobrado": sum((c["valor"] for c in cobs), zero),
            "recebido": sum((c["valor_pago"] for c in cobs if c["pago_em"]), zero),
            "em_aberto": sum((c["valor"] for c in cobs if not c["pago_em"]), zero),
            "saldo_fundo": self.saldo_fundo()}

    # ---- cobranças
    @requer("escrita")
    def gerar_cobrancas(self, competencia, vencimento: date, criterio="fracao"):
        """Rateia as despesas ordinárias + fundo de reserva (% configurável) entre as unidades."""
        competencia = validar_competencia(competencia)
        if self.banco.listar_cobrancas(competencia):
            raise ValueError(f"As cobranças de {competencia} já foram geradas.")
        ordin = self.total_despesas(competencia)
        if ordin <= 0:
            raise ValueError("Não há despesas ordinárias lançadas nesta competência.")
        unidades = self.banco.listar_unidades()
        if not unidades:
            raise ValueError("Não há unidades cadastradas.")
        if criterio == "igual":
            pesos = {u["id"]: Decimal(1) for u in unidades}
        else:
            pesos = {u["id"]: Decimal(str(u["fracao_ideal"])) for u in unidades}
            if sum(pesos.values()) <= 0:
                raise ValueError("A soma das frações ideais é zero. Cadastre-as ou use rateio igual.")
        fundo_total = calc.q(ordin * Decimal(self.config()["fundo_reserva_pct"]) / 100)
        p_ord = calc.ratear(ordin, pesos)
        p_fun = calc.ratear(fundo_total, pesos) if fundo_total > 0 else {k: Decimal(0) for k in pesos}
        self.banco.inserir_cobrancas([
            (uid, competencia, calc.para_centavos(p_ord[uid] + p_fun[uid]), vencimento.isoformat(),
             calc.para_centavos(p_fun[uid])) for uid in pesos if p_ord[uid] + p_fun[uid] > 0])
        return {uid: p_ord[uid] + p_fun[uid] for uid in pesos}

    def _converter(self, r):
        return {**r, "valor": calc.de_centavos(r["valor_centavos"]),
                "fundo": calc.de_centavos(r["fundo_centavos"]),
                "vencimento": date.fromisoformat(r["vencimento"]),
                "pago_em": date.fromisoformat(r["pago_em"]) if r["pago_em"] else None,
                "valor_pago": calc.de_centavos(r["valor_pago_centavos"])
                if r["valor_pago_centavos"] is not None else None}

    def listar_cobrancas(self, competencia):
        return [self._converter(r) for r in self.banco.listar_cobrancas(validar_competencia(competencia))]

    @requer("escrita")
    def registrar_pagamento(self, cobranca_id, data_pagamento: date):
        r = self.banco.obter_cobranca(cobranca_id)
        if not r:
            raise ValueError("Cobrança não encontrada.")
        c = self._converter(r)
        if c["pago_em"]:
            raise ValueError("Esta cobrança já está paga.")
        enc = calc.calcular_encargos(c["valor"], c["vencimento"], data_pagamento,
                                     self.multa_pct, self.juros_mes_pct)
        self.banco.marcar_pago(cobranca_id, data_pagamento.isoformat(), calc.para_centavos(enc.total))
        return enc

    def inadimplentes(self, hoje: date | None = None):
        hoje = hoje or date.today()
        multa, juros = self.multa_pct, self.juros_mes_pct
        saida = []
        for r in self.banco.cobrancas_em_aberto():
            c = self._converter(r)
            if c["vencimento"] < hoje:
                c["encargos"] = calc.calcular_encargos(c["valor"], c["vencimento"], hoje, multa, juros)
                saida.append(c)
        return saida

    # ---- boletos
    def montar_boletos(self, competencia, cobranca_ids=None, somente_abertos=True):
        cfg = self.config()
        faltando = [n for k, n in [("cedente_nome", "nome do beneficiário"), ("banco", "banco"),
                                   ("agencia", "agência"), ("conta", "conta"), ("carteira", "carteira")]
                    if not cfg[k].strip()]
        if faltando:
            raise ValueError("Preencha em Configurações: " + ", ".join(faltando) + ".")
        ced = Cedente(cfg["cedente_nome"], cfg["cedente_cnpj"], cfg["banco"], cfg["agencia"],
                      cfg["conta"], cfg["carteira"])
        boletos = []
        for c in self.listar_cobrancas(competencia):
            if (cobranca_ids and c["id"] not in cobranca_ids) or (somente_abertos and c["pago_em"]):
                continue
            nome, cpf = self._sacado(c["unidade_id"], c["proprietario"])
            instr = [f"Taxa condominial {c['competencia'][5:]}/{c['competencia'][:4]}.",
                     f"Após o vencimento: multa de {cfg['multa_pct']}% e juros de {cfg['juros_pct']}% ao mês."]
            if c["fundo"] > 0:
                instr.append(f"Inclui fundo de reserva: {calc.formatar_brl(c['fundo'])}.")
            boletos.append(Boleto(c["id"], ced, nome, cpf, f'{c["numero"]} {c["bloco"]}'.strip(),
                                  c["competencia"], c["valor"], c["vencimento"], tuple(instr)))
        if not boletos:
            raise ValueError("Nenhuma cobrança em aberto para emitir.")
        return boletos
