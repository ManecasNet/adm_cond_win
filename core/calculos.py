"""Cálculos puros (sem banco, sem interface): dinheiro, rateio e encargos."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP

CENT = Decimal("0.01")


def q(valor) -> Decimal:
    return Decimal(valor).quantize(CENT, ROUND_HALF_UP)


def parse_decimal(texto) -> Decimal:
    """Aceita '1.234,56', '1234,56' ou '1234.56'."""
    s = str(texto).strip().replace("R$", "").replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValueError(f"Valor inválido: '{texto}'")


def para_centavos(valor) -> int:
    return int(q(valor) * 100)


def de_centavos(centavos: int) -> Decimal:
    return (Decimal(centavos) / 100).quantize(CENT)


def formatar_brl(valor) -> str:
    s = f"{q(valor):,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def ratear(total, pesos: dict) -> dict:
    """Divide `total` proporcionalmente aos pesos; a soma é sempre exata."""
    total = q(total)
    soma = sum((Decimal(p) for p in pesos.values()), Decimal(0))
    if not pesos or soma <= 0:
        raise ValueError("Não há pesos válidos para o rateio.")
    partes = {k: (total * Decimal(p) / soma).quantize(CENT, ROUND_DOWN) for k, p in pesos.items()}
    resto = total - sum(partes.values())
    for k in sorted(pesos, key=lambda x: pesos[x], reverse=True):
        if resto <= 0:
            break
        partes[k] += CENT
        resto -= CENT
    return partes


@dataclass(frozen=True)
class Encargos:
    dias_atraso: int
    multa: Decimal
    juros: Decimal
    total: Decimal


def calcular_encargos(valor, vencimento: date, pagamento: date,
                      multa_pct=Decimal("2"), juros_mes_pct=Decimal("1")) -> Encargos:
    """Multa única + juros simples pro rata die (mês de 30 dias)."""
    valor = q(valor)
    dias = (pagamento - vencimento).days
    if dias <= 0:
        return Encargos(0, Decimal("0.00"), Decimal("0.00"), valor)
    multa = q(valor * Decimal(multa_pct) / 100)
    juros = q(valor * Decimal(juros_mes_pct) / 100 * Decimal(dias) / 30)
    return Encargos(dias, multa, juros, valor + multa + juros)
