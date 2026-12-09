"""Exportação para Excel (.xlsx) com várias abas e formatação. Requer openpyxl."""
from datetime import date

from .validacao import formatar_cpf

_MOEDA = '"R$" #,##0.00'


def _aba(wb, titulo, cab, linhas, moeda=(), datas=(), total_em=None):
    from openpyxl.styles import Alignment, Font, PatternFill
    ws = wb.create_sheet(titulo)
    ws.append(cab)
    for cel in ws[1]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="1F4E78")
        cel.alignment = Alignment(horizontal="center")
    for l in linhas:
        ws.append([float(v) if hasattr(v, "quantize") else v for v in l])
    n = ws.max_row
    if total_em and n > 1:
        letra = chr(ord("A") + total_em)
        ws.append([""] * total_em + [f"=SUM({letra}2:{letra}{n})"])
        ws.cell(n + 1, total_em).value = "Total"
        ws.cell(n + 1, total_em).font = Font(bold=True)
        ws.cell(n + 1, total_em + 1).font = Font(bold=True)
    for r in ws.iter_rows(min_row=2):
        for i in moeda:
            r[i].number_format = _MOEDA
        for i in datas:
            r[i].number_format = "DD/MM/YYYY"
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(
            45, max(10, max(len(str(c.value)) if c.value is not None else 0 for c in col) + 2))
    ws.freeze_panes = "A2"
    if n > 1:
        ws.auto_filter.ref = f"A1:{ws.cell(1, len(cab)).column_letter}{n}"
    return ws


def exportar_xlsx(caminho, servico, competencia):
    try:
        from openpyxl import Workbook
    except ImportError:
        raise ValueError("A biblioteca 'openpyxl' não está instalada. Execute: pip install openpyxl")
    r = servico.resumo_competencia(competencia)
    wb = Workbook()
    wb.remove(wb.active)
    _aba(wb, "Resumo", ["Indicador", "Valor"], [
        ("Competência", competencia), ("Despesas ordinárias", r["ordinarias"]),
        (f"Fundo de reserva previsto ({r['fundo_pct']}%)", r["fundo_previsto"]),
        ("Total a ratear", r["a_ratear"]), ("Total cobrado", r["cobrado"]),
        ("Recebido (com encargos)", r["recebido"]), ("Em aberto", r["em_aberto"]),
        ("Saídas do fundo na competência", r["saidas_fundo"]),
        ("Saldo atual do fundo de reserva", r["saldo_fundo"])], moeda=())
    ws = wb["Resumo"]
    for row in ws.iter_rows(min_row=3):
        row[1].number_format = _MOEDA
    _aba(wb, "Unidades", ["Unidade", "Bloco", "Proprietário", "Fração ideal"],
         [(u["numero"], u["bloco"], u["proprietario"], u["fracao_ideal"]) for u in servico.listar_unidades()])
    _aba(wb, "Moradores", ["Unidade", "Bloco", "Nome", "Tipo", "CPF", "Telefone", "E-mail", "Ativo"],
         [(m["numero"], m["bloco"], m["nome"], m["tipo"], formatar_cpf(m["cpf"]), m["telefone"], m["email"],
           "Sim" if m["ativo"] else "Não") for m in servico.listar_moradores(somente_ativos=False)])
    _aba(wb, "Despesas", ["Descrição", "Categoria", "Valor"],
         [(d["descricao"], d["categoria"], d["valor"]) for d in servico.listar_despesas(competencia)],
         moeda=(2,), total_em=2)
    _aba(wb, "Cobranças", ["Unidade", "Bloco", "Proprietário", "Vencimento", "Valor", "Fundo de reserva",
                           "Situação", "Pago em", "Valor pago"],
         [(c["numero"], c["bloco"], c["proprietario"], c["vencimento"], c["valor"], c["fundo"],
           "Paga" if c["pago_em"] else "Em aberto", c["pago_em"] or "", c["valor_pago"] or "")
          for c in servico.listar_cobrancas(competencia)], moeda=(4, 5, 8), datas=(3, 7), total_em=4)
    _aba(wb, "Inadimplência", ["Unidade", "Bloco", "Competência", "Vencimento", "Dias de atraso",
                               "Valor", "Multa", "Juros", "Total"],
         [(c["numero"], c["bloco"], c["competencia"], c["vencimento"], c["encargos"].dias_atraso, c["valor"],
           c["encargos"].multa, c["encargos"].juros, c["encargos"].total) for c in servico.inadimplentes()],
         moeda=(5, 6, 7, 8), datas=(3,))
    wb.save(caminho)
