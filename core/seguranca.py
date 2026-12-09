"""Senhas (PBKDF2-SHA256 com sal), perfis e permissões. Sem dependências externas."""
import hashlib
import hmac
import os
import re
from dataclasses import dataclass

ITERACOES = 600_000  # os testes reduzem este valor
PERFIS = ("admin", "operador", "consulta")
PERMISSOES = {"admin": {"leitura", "escrita", "admin"},
              "operador": {"leitura", "escrita"},
              "consulta": {"leitura"}}


@dataclass(frozen=True)
class Sessao:
    usuario_id: int
    login: str
    nome: str
    perfil: str


def pode(perfil: str, permissao: str) -> bool:
    return permissao in PERMISSOES.get(perfil, set())


def exigir(sessao, permissao: str):
    if sessao is None:
        raise PermissionError("É necessário estar autenticado.")
    if not pode(sessao.perfil, permissao):
        raise PermissionError("Seu perfil não tem permissão para esta ação.")


def validar_senha(senha: str):
    if len(senha or "") < 8 or not re.search(r"[A-Za-z]", senha) or not re.search(r"\d", senha):
        raise ValueError("A senha deve ter no mínimo 8 caracteres, com letras e números.")


def hash_senha(senha: str) -> str:
    sal = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, ITERACOES)
    return f"pbkdf2_sha256${ITERACOES}${sal.hex()}${h.hex()}"


def verificar_senha(senha: str, armazenado: str) -> bool:
    try:
        _, it, sal, h = armazenado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), int(it))
        return hmac.compare_digest(calc.hex(), h)
    except (ValueError, AttributeError):
        return False
