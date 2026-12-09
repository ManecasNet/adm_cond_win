"""Cadastro de usuários, login (com bloqueio por tentativas) e auditoria."""
import re
import sqlite3
from datetime import datetime, timedelta

from . import seguranca as seg
from .seguranca import PERFIS, Sessao

MSG_INVALIDO = "Usuário ou senha inválidos."
_HASH_FALSO = seg.hash_senha("senha-falsa-1")  # equaliza o tempo quando o usuário não existe


def validar_login(login: str) -> str:
    login = (login or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", login):
        raise ValueError("Login: 3 a 30 caracteres (letras, números, ponto, hífen ou sublinhado).")
    return login


class AuthService:
    MAX_TENTATIVAS = 5
    BLOQUEIO_MIN = 5

    def __init__(self, banco, agora=datetime.now):
        self.banco, self._agora = banco, agora

    def _ts(self):
        return self._agora().isoformat(timespec="seconds")

    def _sessao(self, u):
        return Sessao(u["id"], u["login"], u["nome"], u["perfil"])

    def _publico(self, u):
        return {k: v for k, v in u.items() if k != "senha_hash"}

    def possui_usuarios(self) -> bool:
        return self.banco.contar_usuarios() > 0

    def _criar(self, nome, login, perfil, senha):
        nome, login = (nome or "").strip(), validar_login(login)
        if not nome:
            raise ValueError("Informe o nome.")
        if perfil not in PERFIS:
            raise ValueError("Perfil inválido.")
        seg.validar_senha(senha)
        try:
            return self.banco.inserir_usuario(nome, login, perfil, seg.hash_senha(senha), self._ts())
        except sqlite3.IntegrityError:
            raise ValueError(f"O login '{login}' já existe.")

    def criar_primeiro_admin(self, nome, login, senha) -> Sessao:
        if self.possui_usuarios():
            raise PermissionError("Já existem usuários cadastrados.")
        uid = self._criar(nome, login, "admin", senha)
        self.banco.registrar_auditoria(self._ts(), validar_login(login), "primeiro_admin", "")
        return self._sessao(self.banco.obter_usuario(uid))

    def autenticar(self, login, senha) -> Sessao:
        login = (login or "").strip().lower()
        u = self.banco.obter_usuario_por_login(login)
        if u is None:
            seg.verificar_senha(senha or "", _HASH_FALSO)
            raise ValueError(MSG_INVALIDO)
        agora = self._agora()
        if u["bloqueado_ate"] and agora < datetime.fromisoformat(u["bloqueado_ate"]):
            falta = int((datetime.fromisoformat(u["bloqueado_ate"]) - agora).total_seconds() // 60) + 1
            raise ValueError(f"Conta temporariamente bloqueada. Tente novamente em {falta} min.")
        if not seg.verificar_senha(senha or "", u["senha_hash"]):
            t = u["tentativas"] + 1
            if t >= self.MAX_TENTATIVAS:
                self.banco.atualizar_usuario(u["id"], tentativas=0, bloqueado_ate=(
                    agora + timedelta(minutes=self.BLOQUEIO_MIN)).isoformat(timespec="seconds"))
                self.banco.registrar_auditoria(self._ts(), login, "conta_bloqueada", "")
            else:
                self.banco.atualizar_usuario(u["id"], tentativas=t)
            self.banco.registrar_auditoria(self._ts(), login, "login_falhou", "")
            raise ValueError(MSG_INVALIDO)
        if not u["ativo"]:
            raise ValueError("Usuário inativo. Procure o administrador.")
        self.banco.atualizar_usuario(u["id"], tentativas=0, bloqueado_ate=None, ultimo_acesso=self._ts())
        self.banco.registrar_auditoria(self._ts(), login, "login", "")
        return self._sessao(u)

    # ---- gestão (somente administradores)
    def criar_usuario(self, sessao, nome, login, perfil, senha):
        seg.exigir(sessao, "admin")
        uid = self._criar(nome, login, perfil, senha)
        self.banco.registrar_auditoria(self._ts(), sessao.login, "criar_usuario", f"{validar_login(login)} ({perfil})")
        return uid

    def listar_usuarios(self, sessao):
        seg.exigir(sessao, "admin")
        return [self._publico(u) for u in self.banco.listar_usuarios()]

    def _alvo(self, usuario_id):
        u = self.banco.obter_usuario(usuario_id)
        if not u:
            raise ValueError("Usuário não encontrado.")
        return u

    def _proteger_ultimo_admin(self, u):
        if u["perfil"] == "admin" and u["ativo"] and self.banco.contar_admins_ativos() <= 1:
            raise ValueError("Deve existir ao menos um administrador ativo.")

    def alterar_perfil(self, sessao, usuario_id, perfil):
        seg.exigir(sessao, "admin")
        u = self._alvo(usuario_id)
        if perfil not in PERFIS:
            raise ValueError("Perfil inválido.")
        if perfil != "admin":
            self._proteger_ultimo_admin(u)
        self.banco.atualizar_usuario(usuario_id, perfil=perfil)
        self.banco.registrar_auditoria(self._ts(), sessao.login, "alterar_perfil", f"{u['login']} -> {perfil}")

    def definir_ativo(self, sessao, usuario_id, ativo: bool):
        seg.exigir(sessao, "admin")
        u = self._alvo(usuario_id)
        if not ativo:
            if u["id"] == sessao.usuario_id:
                raise ValueError("Você não pode inativar a própria conta.")
            self._proteger_ultimo_admin(u)
        self.banco.atualizar_usuario(usuario_id, ativo=1 if ativo else 0)
        self.banco.registrar_auditoria(self._ts(), sessao.login, "ativar" if ativo else "inativar", u["login"])

    def redefinir_senha(self, sessao, usuario_id, nova):
        seg.exigir(sessao, "admin")
        u = self._alvo(usuario_id)
        seg.validar_senha(nova)
        self.banco.atualizar_usuario(usuario_id, senha_hash=seg.hash_senha(nova), tentativas=0, bloqueado_ate=None)
        self.banco.registrar_auditoria(self._ts(), sessao.login, "redefinir_senha", u["login"])

    def listar_auditoria(self, sessao, limite=200):
        seg.exigir(sessao, "admin")
        return self.banco.listar_auditoria(limite)

    # ---- qualquer usuário autenticado
    def trocar_senha(self, sessao, atual, nova):
        seg.exigir(sessao, "leitura")
        u = self._alvo(sessao.usuario_id)
        if not seg.verificar_senha(atual or "", u["senha_hash"]):
            raise ValueError("Senha atual incorreta.")
        seg.validar_senha(nova)
        self.banco.atualizar_usuario(u["id"], senha_hash=seg.hash_senha(nova))
        self.banco.registrar_auditoria(self._ts(), sessao.login, "trocar_senha", "")
