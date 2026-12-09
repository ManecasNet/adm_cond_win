"""Persistência SQLite. Valores monetários são guardados em centavos (int)."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS unidades(
    id INTEGER PRIMARY KEY, numero TEXT NOT NULL, bloco TEXT NOT NULL DEFAULT '',
    proprietario TEXT NOT NULL DEFAULT '', fracao_ideal REAL NOT NULL DEFAULT 0,
    UNIQUE(numero, bloco));
CREATE TABLE IF NOT EXISTS moradores(
    id INTEGER PRIMARY KEY, unidade_id INTEGER NOT NULL REFERENCES unidades(id),
    nome TEXT NOT NULL, tipo TEXT NOT NULL, cpf TEXT NOT NULL DEFAULT '',
    telefone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS despesas(
    id INTEGER PRIMARY KEY, competencia TEXT NOT NULL, descricao TEXT NOT NULL,
    categoria TEXT NOT NULL DEFAULT '', valor_centavos INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cobrancas(
    id INTEGER PRIMARY KEY, unidade_id INTEGER NOT NULL REFERENCES unidades(id),
    competencia TEXT NOT NULL, valor_centavos INTEGER NOT NULL, vencimento TEXT NOT NULL,
    pago_em TEXT, valor_pago_centavos INTEGER, fundo_centavos INTEGER NOT NULL DEFAULT 0,
    UNIQUE(unidade_id, competencia));
CREATE TABLE IF NOT EXISTS config(chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usuarios(
    id INTEGER PRIMARY KEY, login TEXT NOT NULL UNIQUE, nome TEXT NOT NULL, perfil TEXT NOT NULL,
    senha_hash TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1, tentativas INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TEXT, ultimo_acesso TEXT, criado_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS auditoria(
    id INTEGER PRIMARY KEY, quando TEXT NOT NULL, usuario TEXT NOT NULL, acao TEXT NOT NULL,
    detalhe TEXT NOT NULL DEFAULT '');
"""

_JOIN = ("SELECT c.*, u.numero, u.bloco, u.proprietario FROM cobrancas c "
         "JOIN unidades u ON u.id = c.unidade_id ")


class Banco:
    def __init__(self, caminho: str = "condominio.db"):
        self.conn = sqlite3.connect(caminho)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self._migrar()

    def _migrar(self):
        """Atualiza bancos criados por versões anteriores."""
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(cobrancas)")}
        if "fundo_centavos" not in cols:
            with self.conn:
                self.conn.execute("ALTER TABLE cobrancas ADD COLUMN fundo_centavos INTEGER NOT NULL DEFAULT 0")

    def _rows(self, sql, params=()):
        return [dict(r) for r in self.conn.execute(sql, params)]

    # ---- unidades
    def inserir_unidade(self, numero, bloco, proprietario, fracao):
        with self.conn:
            return self.conn.execute(
                "INSERT INTO unidades(numero,bloco,proprietario,fracao_ideal) VALUES(?,?,?,?)",
                (numero, bloco, proprietario, fracao)).lastrowid

    def listar_unidades(self):
        return self._rows("SELECT * FROM unidades ORDER BY bloco, CAST(numero AS INTEGER), numero")

    def buscar_unidade(self, numero, bloco=""):
        r = self._rows("SELECT * FROM unidades WHERE numero=? AND bloco=?", (numero, bloco))
        return r[0] if r else None

    def obter_unidade(self, unidade_id):
        r = self._rows("SELECT * FROM unidades WHERE id=?", (unidade_id,))
        return r[0] if r else None

    # ---- moradores
    def inserir_morador(self, unidade_id, nome, tipo, cpf, telefone, email):
        with self.conn:
            return self.conn.execute(
                "INSERT INTO moradores(unidade_id,nome,tipo,cpf,telefone,email) VALUES(?,?,?,?,?,?)",
                (unidade_id, nome, tipo, cpf, telefone, email)).lastrowid

    def listar_moradores(self, unidade_id=None, somente_ativos=True):
        sql = ("SELECT m.*, u.numero, u.bloco FROM moradores m JOIN unidades u ON u.id=m.unidade_id WHERE 1=1")
        params = []
        if unidade_id is not None:
            sql += " AND m.unidade_id=?"
            params.append(unidade_id)
        if somente_ativos:
            sql += " AND m.ativo=1"
        return self._rows(sql + " ORDER BY u.bloco, CAST(u.numero AS INTEGER), m.tipo, m.nome", params)

    def definir_morador_ativo(self, morador_id, ativo):
        with self.conn:
            self.conn.execute("UPDATE moradores SET ativo=? WHERE id=?", (1 if ativo else 0, morador_id))

    # ---- configurações
    def obter_config(self):
        return {r["chave"]: r["valor"] for r in self.conn.execute("SELECT chave, valor FROM config")}

    def salvar_config(self, itens: dict):
        with self.conn:
            self.conn.executemany("INSERT INTO config(chave,valor) VALUES(?,?) "
                                  "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor", list(itens.items()))

    # ---- despesas
    def inserir_despesa(self, competencia, descricao, categoria, centavos):
        with self.conn:
            return self.conn.execute(
                "INSERT INTO despesas(competencia,descricao,categoria,valor_centavos) VALUES(?,?,?,?)",
                (competencia, descricao, categoria, centavos)).lastrowid

    def listar_despesas(self, competencia):
        return self._rows("SELECT * FROM despesas WHERE competencia=? ORDER BY id", (competencia,))

    def soma_despesas_categoria(self, categoria):
        return self.conn.execute("SELECT COALESCE(SUM(valor_centavos),0) FROM despesas "
                                 "WHERE lower(trim(categoria))=lower(trim(?))", (categoria,)).fetchone()[0]

    # ---- cobranças
    def inserir_cobrancas(self, linhas):
        """linhas: [(unidade_id, competencia, centavos, vencimento_iso, fundo_centavos)] — tudo ou nada."""
        with self.conn:
            self.conn.executemany(
                "INSERT INTO cobrancas(unidade_id,competencia,valor_centavos,vencimento,fundo_centavos) "
                "VALUES(?,?,?,?,?)", linhas)

    def listar_cobrancas(self, competencia):
        return self._rows(_JOIN + "WHERE c.competencia=? ORDER BY u.bloco, CAST(u.numero AS INTEGER)",
                          (competencia,))

    def obter_cobranca(self, cobranca_id):
        r = self._rows(_JOIN + "WHERE c.id=?", (cobranca_id,))
        return r[0] if r else None

    def cobrancas_em_aberto(self):
        return self._rows(_JOIN + "WHERE c.pago_em IS NULL ORDER BY c.vencimento")

    def marcar_pago(self, cobranca_id, data_iso, centavos):
        with self.conn:
            self.conn.execute("UPDATE cobrancas SET pago_em=?, valor_pago_centavos=? WHERE id=?",
                              (data_iso, centavos, cobranca_id))

    def fundo_arrecadado(self):
        return self.conn.execute("SELECT COALESCE(SUM(fundo_centavos),0) FROM cobrancas "
                                 "WHERE pago_em IS NOT NULL").fetchone()[0]

    # ---- usuários e auditoria
    _CAMPOS_USUARIO = {"nome", "perfil", "ativo", "senha_hash", "tentativas", "bloqueado_ate", "ultimo_acesso"}

    def inserir_usuario(self, nome, login, perfil, senha_hash, criado_em):
        with self.conn:
            return self.conn.execute(
                "INSERT INTO usuarios(nome,login,perfil,senha_hash,criado_em) VALUES(?,?,?,?,?)",
                (nome, login, perfil, senha_hash, criado_em)).lastrowid

    def obter_usuario(self, usuario_id):
        r = self._rows("SELECT * FROM usuarios WHERE id=?", (usuario_id,))
        return r[0] if r else None

    def obter_usuario_por_login(self, login):
        r = self._rows("SELECT * FROM usuarios WHERE login=?", (login,))
        return r[0] if r else None

    def listar_usuarios(self):
        return self._rows("SELECT * FROM usuarios ORDER BY login")

    def contar_usuarios(self):
        return self.conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]

    def contar_admins_ativos(self):
        return self.conn.execute("SELECT COUNT(*) FROM usuarios WHERE perfil='admin' AND ativo=1").fetchone()[0]

    def atualizar_usuario(self, usuario_id, **campos):
        if not campos or not set(campos) <= self._CAMPOS_USUARIO:
            raise ValueError("Campos de usuário inválidos.")
        sets = ", ".join(f"{k}=?" for k in campos)
        with self.conn:
            self.conn.execute(f"UPDATE usuarios SET {sets} WHERE id=?", (*campos.values(), usuario_id))

    def registrar_auditoria(self, quando, usuario, acao, detalhe=""):
        with self.conn:
            self.conn.execute("INSERT INTO auditoria(quando,usuario,acao,detalhe) VALUES(?,?,?,?)",
                              (quando, usuario, acao, detalhe))

    def listar_auditoria(self, limite=200):
        return self._rows("SELECT * FROM auditoria ORDER BY id DESC LIMIT ?", (limite,))

    def fechar(self):
        self.conn.close()
