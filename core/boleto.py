"""Boleto bancário padrão FEBRABAN: código de barras (44) e linha digitável (47).
Funções puras. O 'campo livre' (25 dígitos) é específico de cada banco: a implementação
abaixo segue o layout do Bradesco (237); para outros bancos, ajuste campo_livre()."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from . import calculos as calc


def _dig(valor, tam):
    return re.sub(r"\D", "", str(valor)).zfill(tam)[-tam:]


def modulo10(num: str) -> int:
    soma, peso = 0, 2
    for ch in reversed(num):
        p = int(ch) * peso
        soma += p // 10 + p % 10
        peso = 1 if peso == 2 else 2
    return (10 - soma % 10) % 10


def modulo11_barras(num: str) -> int:
    soma, peso = 0, 2
    for ch in reversed(num):
        soma += int(ch) * peso
        peso = 2 if peso == 9 else peso + 1
    dv = 11 - soma % 11
    return 1 if dv in (0, 10, 11) else dv


def fator_vencimento(venc: date) -> str:
    """Base 07/10/1997; após o fator 9999 (21/02/2025) reinicia em 1000 (22/02/2025)."""
    if venc >= date(2025, 2, 22):
        f = (venc - date(2025, 2, 22)).days + 1000
        if f > 9999:
            f = (f - 1000) % 9000 + 1000
    else:
        f = (venc - date(1997, 10, 7)).days
    return str(f).zfill(4)


@dataclass(frozen=True)
class Cedente:
    nome: str
    cnpj: str
    banco: str
    agencia: str
    conta: str
    carteira: str


@dataclass(frozen=True)
class Boleto:
    cobranca_id: int
    cedente: Cedente
    sacado_nome: str
    sacado_cpf: str
    unidade: str
    competencia: str
    valor: Decimal
    vencimento: date
    instrucoes: tuple = ()

    @property
    def nosso_numero(self) -> str:
        return _dig(self.cobranca_id, 11)

    @property
    def campo_livre(self) -> str:
        c = self.cedente  # Bradesco: agência(4) carteira(2) nosso nº(11) conta(7) zero(1)
        return _dig(c.agencia, 4) + _dig(c.carteira, 2) + self.nosso_numero + _dig(c.conta, 7) + "0"

    @property
    def codigo_barras(self) -> str:
        sem_dv = (_dig(self.cedente.banco, 3) + "9" + fator_vencimento(self.vencimento)
                  + str(calc.para_centavos(self.valor)).zfill(10) + self.campo_livre)
        corpo = sem_dv[:4] + str(modulo11_barras(sem_dv)) + sem_dv[4:]
        assert len(corpo) == 44
        return corpo

    @property
    def linha_digitavel(self) -> str:
        cb = self.codigo_barras
        c1, c2, c3 = cb[0:4] + cb[19:24], cb[24:34], cb[34:44]
        c1, c2, c3 = (c + str(modulo10(c)) for c in (c1, c2, c3))
        return f"{c1[:5]}.{c1[5:]} {c2[:5]}.{c2[5:]} {c3[:5]}.{c3[5:]} {cb[4]} {cb[5:19]}"
