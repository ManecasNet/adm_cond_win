import os, sys, tempfile, unittest
from datetime import date
from decimal import Decimal
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import boleto as bol, boleto_pdf, calculos as calc, exportacao, exportacao_xlsx, importacao, remessa
from core.database import Banco
from core.servicos import CondominioService
from core.validacao import validar_cpf


def novo_servico(fundo="0"):
    s = CondominioService(Banco(":memory:"))
    s.salvar_config(fundo_reserva_pct=fundo, cedente_nome="Condominio Teste", cedente_cnpj="11.222.333/0001-81",
                    banco="237", agencia="1234", conta="56789", carteira="09")
    for n, f in [("101", "0,5"), ("102", "0,3"), ("103", "0,2")]:
        s.cadastrar_unidade(n, "A", f"Dono {n}", calc.parse_decimal(f))
    return s


class TestCalculos(unittest.TestCase):
    def test_rateio_soma_exata(self):
        self.assertEqual(sum(calc.ratear(Decimal("100.00"), {1: 1, 2: 1, 3: 1}).values()), Decimal("100.00"))

    def test_encargos(self):
        e = calc.calcular_encargos(Decimal("500"), date(2026, 10, 10), date(2026, 10, 25))
        self.assertEqual((e.dias_atraso, e.multa, e.juros), (15, Decimal("10.00"), Decimal("2.50")))

    def test_parse_e_formato(self):
        self.assertEqual(calc.parse_decimal("1.234,56"), Decimal("1234.56"))
        self.assertEqual(calc.formatar_brl("1234.5"), "R$ 1.234,50")

    def test_cpf(self):
        self.assertEqual(validar_cpf("529.982.247-25"), "52998224725")
        self.assertEqual(validar_cpf(""), "")
        with self.assertRaises(ValueError):
            validar_cpf("111.111.111-11")
        with self.assertRaises(ValueError):
            validar_cpf("529.982.247-24")


class TestBoleto(unittest.TestCase):
    def test_vetor_febraban(self):  # exemplo público: 00190.50095 40144.816069 06809.350314 3 37370000000100
        self.assertEqual([bol.modulo10(x) for x in ("001905009", "4014481606", "0680935031")], [5, 9, 4])
        cl = "05009" + "4014481606" + "0680935031"
        self.assertEqual(bol.modulo11_barras("0019" + "3737" + "0000000100" + cl), 3)

    def test_fator(self):
        self.assertEqual(bol.fator_vencimento(date(2000, 7, 3)), "1000")
        self.assertEqual(bol.fator_vencimento(date(2025, 2, 21)), "9999")
        self.assertEqual(bol.fator_vencimento(date(2025, 2, 22)), "1000")

    def test_linha_e_barras_consistentes(self):
        s = novo_servico()
        s.lancar_despesa("2026-09", "Limpeza", Decimal("1000"))
        s.gerar_cobrancas("2026-09", date(2026, 9, 10))
        b = s.montar_boletos("2026-09")[0]
        cb, ld = b.codigo_barras, "".join(ch for ch in b.linha_digitavel if ch.isdigit())
        self.assertEqual((len(cb), len(ld)), (44, 47))
        self.assertEqual(cb[5:19], ld[33:47])  # fator + valor
        self.assertEqual(cb, ld[0:4] + ld[32] + ld[33:47] + ld[4:9] + ld[10:20] + ld[21:31])
        self.assertEqual(bol.modulo11_barras(cb[:4] + cb[5:]), int(cb[4]))
        for ini, fim in ((0, 9), (10, 20), (21, 31)):
            self.assertEqual(bol.modulo10(ld[ini:fim]), int(ld[fim]))
        self.assertEqual(cb[9:19], "0000050000")  # R$ 500,00

    def test_pdf_e_remessa(self):
        s = novo_servico()
        s.lancar_despesa("2026-09", "Limpeza", Decimal("1000"))
        s.gerar_cobrancas("2026-09", date(2026, 9, 10))
        bs = s.montar_boletos("2026-09")
        d = tempfile.mkdtemp()
        boleto_pdf.gerar_boletos_pdf(os.path.join(d, "b.pdf"), bs)
        with open(os.path.join(d, "b.pdf"), "rb") as f:
            self.assertTrue(f.read(5).startswith(b"%PDF"))
        remessa.gerar_remessa(os.path.join(d, "r.rem"), bs)
        with open(os.path.join(d, "r.rem"), encoding="ascii") as f:
            linhas = f.read().splitlines()
        self.assertEqual(len(linhas), 5)
        self.assertTrue(all(len(l) == 400 for l in linhas))
        self.assertEqual((linhas[0][0], linhas[1][0], linhas[-1][0]), ("0", "1", "9"))

    def test_config_incompleta(self):
        s = CondominioService(Banco(":memory:"))
        with self.assertRaises(ValueError):
            s.montar_boletos("2026-09")


class TestServico(unittest.TestCase):
    def test_fluxo_sem_fundo(self):
        s = novo_servico("0")
        s.lancar_despesa("2026-09", "Limpeza", Decimal("1000"))
        s.gerar_cobrancas("2026-09", date(2026, 9, 10))
        cobs = s.listar_cobrancas("2026-09")
        self.assertEqual([c["valor"] for c in cobs], [Decimal("500.00"), Decimal("300.00"), Decimal("200.00")])
        with self.assertRaises(ValueError):
            s.gerar_cobrancas("2026-09", date(2026, 9, 10))
        self.assertEqual(len(s.inadimplentes(date(2026, 9, 20))), 3)
        s.registrar_pagamento(cobs[0]["id"], date(2026, 9, 10))
        self.assertEqual(len(s.inadimplentes(date(2026, 9, 20))), 2)

    def test_fundo_reserva(self):
        s = novo_servico("10")
        s.lancar_despesa("2026-09", "Limpeza", Decimal("1000"))
        s.lancar_despesa("2026-09", "Reforma portão", Decimal("20"), "Fundo de reserva")  # saída: não entra no rateio
        s.gerar_cobrancas("2026-09", date(2026, 9, 10))
        cobs = s.listar_cobrancas("2026-09")
        self.assertEqual([c["valor"] for c in cobs], [Decimal("550.00"), Decimal("330.00"), Decimal("220.00")])
        self.assertEqual([c["fundo"] for c in cobs], [Decimal("50.00"), Decimal("30.00"), Decimal("20.00")])
        self.assertEqual(s.saldo_fundo(), Decimal("-20.00"))
        s.registrar_pagamento(cobs[0]["id"], date(2026, 9, 10))
        s.registrar_pagamento(cobs[1]["id"], date(2026, 9, 10))
        self.assertEqual(s.saldo_fundo(), Decimal("60.00"))  # 50 + 30 - 20
        self.assertEqual(s.resumo_competencia("2026-09")["em_aberto"], Decimal("220.00"))

    def test_moradores(self):
        s = novo_servico()
        u = s.buscar_unidade("101", "A")
        mid = s.cadastrar_morador(u["id"], "Ana", "proprietario", "529.982.247-25", "", "ana@x.com")
        s.cadastrar_morador(u["id"], "Beto", "inquilino")
        with self.assertRaises(ValueError):
            s.cadastrar_morador(u["id"], "Z", "visitante")
        with self.assertRaises(ValueError):
            s.cadastrar_morador(u["id"], "Z", "inquilino", "123")
        self.assertEqual(len(s.listar_moradores(u["id"])), 2)
        s.alterar_situacao_morador(mid, False)
        self.assertEqual(len(s.listar_moradores(u["id"])), 1)
        self.assertEqual(len(s.listar_moradores(u["id"], somente_ativos=False)), 2)

    def test_pagador_usa_proprietario_cadastrado(self):
        s = novo_servico()
        u = s.buscar_unidade("101", "A")
        s.cadastrar_morador(u["id"], "Ana Souza", "proprietario", "529.982.247-25")
        s.lancar_despesa("2026-09", "Limpeza", Decimal("300"))
        s.gerar_cobrancas("2026-09", date(2026, 9, 10), "igual")
        b = s.montar_boletos("2026-09")
        self.assertEqual((b[0].sacado_nome, b[0].sacado_cpf), ("Ana Souza", "52998224725"))
        self.assertEqual(b[1].sacado_nome, "Dono 102")


class TestImportExport(unittest.TestCase):
    def test_csv_e_xlsx(self):
        d = tempfile.mkdtemp()
        s = CondominioService(Banco(":memory:"))
        arq = os.path.join(d, "u.csv")
        with open(arq, "w", encoding="utf-8-sig") as f:
            f.write("numero;bloco;proprietario;fracao_ideal\n101;A;Ana;0,5\n;A;Sem número;0,1\n")
        rel = importacao.importar_unidades(arq, s)
        self.assertEqual((rel.importados, len(rel.erros)), (1, 1))
        arq = os.path.join(d, "m.csv")
        with open(arq, "w", encoding="utf-8-sig") as f:
            f.write("unidade;bloco;nome;tipo;cpf;telefone;email\n101;A;Ana;proprietario;529.982.247-25;;a@b.com\n"
                    "999;A;Fulano;inquilino;;;\n101;A;Beto;inquilino;111.111.111-11;;\n")
        rel = importacao.importar_moradores(arq, s)
        self.assertEqual((rel.importados, len(rel.erros)), (1, 2))
        s.lancar_despesa("2026-09", "Limpeza", Decimal("1000"))
        s.gerar_cobrancas("2026-09", date(2026, 9, 10))
        out = os.path.join(d, "o.csv")
        exportacao.exportar_moradores(out, s)
        with open(out, encoding="utf-8-sig") as f:
            self.assertIn("529.982.247-25", f.read())
        x = os.path.join(d, "c.xlsx")
        exportacao_xlsx.exportar_xlsx(x, s, "2026-09")
        from openpyxl import load_workbook
        wb = load_workbook(x)
        self.assertEqual(wb.sheetnames, ["Resumo", "Unidades", "Moradores", "Despesas", "Cobranças", "Inadimplência"])
        self.assertEqual(wb["Cobranças"]["A2"].value, "101")
        self.assertEqual(wb["Despesas"]["C3"].value, "=SUM(C2:C2)")


if __name__ == "__main__":
    unittest.main()
