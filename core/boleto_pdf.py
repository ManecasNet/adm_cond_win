"""Gera PDF dos boletos (1 por página: recibo do pagador + ficha de compensação). Requer reportlab."""
from . import calculos as calc
from .validacao import formatar_cpf

_ITF = {"0": "nnwwn", "1": "wnnnw", "2": "nwnnw", "3": "wwnnn", "4": "nnwnw",
        "5": "wnwnn", "6": "nwwnn", "7": "nnnww", "8": "wnnwn", "9": "nwnwn"}


def _cnpj(d):
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else d


def _importar():
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas
        return A4, mm, canvas
    except ImportError:
        raise ValueError("A biblioteca 'reportlab' não está instalada. Execute: pip install reportlab")


def _itf25(c, mm, x, y, altura, digitos):
    """Código de barras Interleaved 2 of 5 (largura total ≈ 103 mm para 44 dígitos)."""
    n, l = 0.254 * mm, 3 * 0.254 * mm
    pos = x

    def barra(px, w):
        c.rect(px, y, w, altura, stroke=0, fill=1)

    c.setFillColorRGB(0, 0, 0)
    for i in range(4):  # início: barra, espaço, barra, espaço (estreitos)
        if i % 2 == 0:
            barra(pos, n)
        pos += n
    for a, b in zip(digitos[0::2], digitos[1::2]):
        for k in range(5):
            w = l if _ITF[a][k] == "w" else n
            barra(pos, w)
            pos += w + (l if _ITF[b][k] == "w" else n)
    barra(pos, l)  # fim: barra larga, espaço estreito, barra estreita
    pos += l + n
    barra(pos, n)


def gerar_boletos_pdf(caminho, boletos):
    A4, mm, canvas = _importar()
    c = canvas.Canvas(caminho, pagesize=A4)

    def campo(x, y, w, h, rotulo, valor="", negrito=False, dir_=False):
        c.rect(x * mm, y * mm, w * mm, h * mm)
        c.setFont("Helvetica", 6)
        c.drawString((x + 1.2) * mm, (y + h - 2.8) * mm, rotulo)
        c.setFont("Helvetica-Bold" if negrito else "Helvetica", 9)
        if dir_:
            c.drawRightString((x + w - 1.2) * mm, (y + 1.8) * mm, valor)
        else:
            c.drawString((x + 1.2) * mm, (y + 1.8) * mm, valor)

    for b in boletos:
        ced, valor = b.cedente, calc.formatar_brl(b.valor)
        venc, comp = b.vencimento.strftime("%d/%m/%Y"), f"{b.competencia[5:]}/{b.competencia[:4]}"
        sacado = b.sacado_nome + (f" - CPF {formatar_cpf(b.sacado_cpf)}" if b.sacado_cpf else "")
        ag_cod = f"{ced.agencia} / {ced.conta}"
        # --- recibo do pagador
        c.setFont("Helvetica-Bold", 11)
        c.drawString(15 * mm, 281 * mm, "RECIBO DO PAGADOR")
        campo(15, 266, 140, 11, "Beneficiário", f"{ced.nome}  CNPJ {_cnpj(ced.cnpj)}")
        campo(155, 266, 40, 11, "Vencimento", venc, True, True)
        campo(15, 255, 140, 11, "Pagador", sacado)
        campo(155, 255, 40, 11, "Valor do documento", valor, True, True)
        campo(15, 244, 140, 11, "Referência", f"Unidade {b.unidade} - Condomínio {comp}")
        campo(155, 244, 40, 11, "Nosso número", b.nosso_numero, False, True)
        c.setDash(2, 2)
        c.line(15 * mm, 238 * mm, 195 * mm, 238 * mm)
        c.setDash()
        c.setFont("Helvetica", 6)
        c.drawRightString(195 * mm, 239.2 * mm, "Corte na linha pontilhada")
        # --- ficha de compensação
        c.rect(15 * mm, 226 * mm, 25 * mm, 10 * mm)
        c.setFont("Helvetica-Bold", 13)
        c.drawCentredString(27.5 * mm, 229 * mm, f"{ced.banco}")
        c.rect(40 * mm, 226 * mm, 155 * mm, 10 * mm)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(42 * mm, 229 * mm, b.linha_digitavel)
        campo(15, 216, 140, 10, "Local de pagamento", "Pagável em qualquer banco até o vencimento")
        campo(155, 216, 40, 10, "Vencimento", venc, True, True)
        campo(15, 206, 140, 10, "Beneficiário", ced.nome)
        campo(155, 206, 40, 10, "Agência / Conta", ag_cod, False, True)
        for i, (r, v) in enumerate([("Data do documento", ""), ("Nº do documento", str(b.cobranca_id)),
                                    ("Espécie", "DM"), ("Carteira", ced.carteira), ("Aceite", "N")]):
            campo(15 + 28 * i, 196, 28, 10, r, v)
        campo(155, 196, 40, 10, "Nosso número", b.nosso_numero, False, True)
        campo(15, 156, 140, 40, "Instruções (texto de responsabilidade do beneficiário)")
        c.setFont("Helvetica", 8)
        for i, t in enumerate(b.instrucoes[:7]):
            c.drawString(17 * mm, (188 - 4.5 * i) * mm, t)
        campo(155, 186, 40, 10, "(=) Valor do documento", valor, True, True)
        campo(155, 176, 40, 10, "(-) Desconto")
        campo(155, 166, 40, 10, "(+) Mora / Multa")
        campo(155, 156, 40, 10, "(=) Valor cobrado")
        campo(15, 136, 180, 20, "Pagador", sacado)
        c.setFont("Helvetica", 8)
        c.drawString(16 * mm, 146 * mm, f"Unidade {b.unidade}")
        _itf25(c, mm, 15 * mm, 118 * mm, 13 * mm, b.codigo_barras)
        c.setFont("Helvetica", 6)
        c.drawRightString(195 * mm, 113 * mm, "Autenticação mecânica - Ficha de compensação")
        c.showPage()
    c.save()
