"""Validações de documentos."""
import re


def validar_cpf(texto) -> str:
    """Retorna só os dígitos ('' se vazio); levanta ValueError se inválido."""
    d = re.sub(r"\D", "", texto or "")
    if not d:
        return ""
    if len(d) != 11 or d == d[0] * 11:
        raise ValueError("CPF inválido.")
    for i in (9, 10):
        soma = sum(int(d[j]) * (i + 1 - j) for j in range(i))
        if (soma * 10) % 11 % 10 != int(d[i]):
            raise ValueError("CPF inválido.")
    return d


def formatar_cpf(d: str) -> str:
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d or "") == 11 else (d or "")
