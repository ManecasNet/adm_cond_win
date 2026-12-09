import os, sys, unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import seguranca as seg
seg.ITERACOES = 1000  # testes rápidos
from core.autenticacao import AuthService
from core.dashboard import competencias_anteriores, montar_dashboard
from core.database import Banco
from core.servicos import CondominioService


class Relogio:
    def __init__(self):
        self.t = datetime(2026, 10, 28, 9, 0, 0)

    def __call__(self):
        return self.t


class TestAuth(unittest.TestCase):
    def setUp(self):
        self.rel = Relogio()
        self.banco = Banco(":memory:")
        self.auth = AuthService(self.banco, self.rel)
        self.adm = self.auth.criar_primeiro_admin("Síndico", "Sindico", "senha1234")

    def test_hash_e_politica(self):
        h = seg.hash_senha("abc12345")
        self.assertTrue(seg.verificar_senha("abc12345", h))
        self.assertFalse(seg.verificar_senha("abc12346", h))
        self.assertNotEqual(h, seg.hash_senha("abc12345"))  # sal aleatório
        self.assertNotIn("abc12345", h)
        for ruim in ("curta1", "somenteletras", "12345678"):
            with self.assertRaises(ValueError):
                seg.validar_senha(ruim)

    def test_primeiro_admin_so_uma_vez(self):
        self.assertEqual((self.adm.login, self.adm.perfil), ("sindico", "admin"))
        with self.assertRaises(PermissionError):
            self.auth.criar_primeiro_admin("X", "outro", "senha1234")

    def test_login_ok_e_erro_generico(self):
        self.assertEqual(self.auth.autenticar("SINDICO", "senha1234").nome, "Síndico")
        with self.assertRaises(ValueError) as a:
            self.auth.autenticar("sindico", "errada123")
        with self.assertRaises(ValueError) as b:
            self.auth.autenticar("naoexiste", "errada123")
        self.assertEqual(str(a.exception), str(b.exception))

    def test_bloqueio_apos_tentativas(self):
        for _ in range(5):
            with self.assertRaises(ValueError):
                self.auth.autenticar("sindico", "errada123")
        with self.assertRaises(ValueError) as e:
            self.auth.autenticar("sindico", "senha1234")  # certa, mas bloqueada
        self.assertIn("bloqueada", str(e.exception))
        self.rel.t += timedelta(minutes=6)
        self.assertEqual(self.auth.autenticar("sindico", "senha1234").login, "sindico")

    def test_gestao_e_permissoes(self):
        self.auth.criar_usuario(self.adm, "Ana", "ana", "operador", "senha1234")
        ana = self.auth.autenticar("ana", "senha1234")
        with self.assertRaises(PermissionError):
            self.auth.criar_usuario(ana, "B", "bia", "consulta", "senha1234")
        with self.assertRaises(PermissionError):
            self.auth.listar_usuarios(ana)
        with self.assertRaises(ValueError):
            self.auth.criar_usuario(self.adm, "Ana2", "ANA", "consulta", "senha1234")  # login duplicado
        self.assertTrue(all("senha_hash" not in u for u in self.auth.listar_usuarios(self.adm)))

    def test_ultimo_admin_protegido(self):
        with self.assertRaises(ValueError):
            self.auth.alterar_perfil(self.adm, self.adm.usuario_id, "consulta")
        with self.assertRaises(ValueError):
            self.auth.definir_ativo(self.adm, self.adm.usuario_id, False)
        uid = self.auth.criar_usuario(self.adm, "Ana", "ana", "operador", "senha1234")
        self.auth.definir_ativo(self.adm, uid, False)
        with self.assertRaises(ValueError):
            self.auth.autenticar("ana", "senha1234")  # inativo

    def test_trocar_e_redefinir_senha(self):
        with self.assertRaises(ValueError):
            self.auth.trocar_senha(self.adm, "errada123", "novasenha1")
        self.auth.trocar_senha(self.adm, "senha1234", "novasenha1")
        self.auth.autenticar("sindico", "novasenha1")
        uid = self.auth.criar_usuario(self.adm, "Ana", "ana", "operador", "senha1234")
        self.auth.redefinir_senha(self.adm, uid, "outrasenha9")
        self.auth.autenticar("ana", "outrasenha9")

    def test_auditoria(self):
        self.auth.autenticar("sindico", "senha1234")
        acoes = [a["acao"] for a in self.auth.listar_auditoria(self.adm)]
        self.assertIn("login", acoes)
        self.assertIn("primeiro_admin", acoes)


class TestPermissoesServico(unittest.TestCase):
    def test_perfis_no_servico(self):
        banco = Banco(":memory:")
        auth = AuthService(banco)
        adm = auth.criar_primeiro_admin("Adm", "adm", "senha1234")
        for login, perfil in (("oper", "operador"), ("cons", "consulta")):
            auth.criar_usuario(adm, login, login, perfil, "senha1234")
        op, co = auth.autenticar("oper", "senha1234"), auth.autenticar("cons", "senha1234")
        s_adm, s_op, s_co = (CondominioService(banco, x) for x in (adm, op, co))
        s_op.cadastrar_unidade("101", "A", "Ana", 1)
        with self.assertRaises(PermissionError):
            s_co.cadastrar_unidade("102", "A", "Beto", 1)
        with self.assertRaises(PermissionError):
            s_op.salvar_config(multa_pct="3")
        s_adm.salvar_config(multa_pct="3")
        self.assertEqual(len(s_co.listar_unidades()), 1)  # leitura liberada
        self.assertTrue(s_co.pode("leitura") and not s_co.pode("escrita"))
        acoes = [(a["usuario"], a["acao"]) for a in auth.listar_auditoria(adm)]
        self.assertIn(("oper", "cadastrar_unidade"), acoes)
        self.assertNotIn(("cons", "cadastrar_unidade"), acoes)


class TestDashboard(unittest.TestCase):
    def test_competencias(self):
        self.assertEqual(competencias_anteriores("2026-02", 4), ["2025-11", "2025-12", "2026-01", "2026-02"])

    def test_indicadores(self):
        s = CondominioService(Banco(":memory:"))
        s.salvar_config(fundo_reserva_pct="10")
        for n, f in (("101", 0.5), ("102", 0.3), ("103", 0.2)):
            s.cadastrar_unidade(n, "A", f"Dono {n}", f)
        s.lancar_despesa("2026-09", "Limpeza", Decimal("600"), "Serviços")
        s.lancar_despesa("2026-09", "Luz", Decimal("400"), "Energia")
        s.gerar_cobrancas("2026-09", date(2026, 9, 10))
        cobs = s.listar_cobrancas("2026-09")
        s.registrar_pagamento(cobs[0]["id"], date(2026, 9, 10))
        d = montar_dashboard(s, "2026-09", hoje=date(2026, 9, 20))
        k = d["kpis"]
        self.assertEqual((k["cobrado"], k["despesas"]), (Decimal("1100.00"), Decimal("1000.00")))
        self.assertEqual((k["n_cobrancas"], k["n_pagas"]), (3, 1))
        self.assertAlmostEqual(k["adimplencia_pct"], 33.33, places=1)
        self.assertEqual(k["inad_unidades"], 2)
        self.assertEqual(k["fundo_saldo"], Decimal("50.00"))
        self.assertEqual(d["serie"][-1]["competencia"], "2026-09")
        self.assertEqual(len(d["serie"]), 6)
        self.assertEqual(d["despesas_categoria"][0], ("Serviços", Decimal("600.00")))
        self.assertEqual(d["aging"][0][1], 2)  # 10 dias de atraso → faixa 1-30
        self.assertEqual(d["top_inadimplentes"][0]["unidade"], "102 A")


if __name__ == "__main__":
    unittest.main()
