"""Exportação para CSV (; e UTF-8 com BOM, abre direto no Excel em português)."""
import csv

from . import calculos as calc


def gravar_csv(caminho, cabecalho, linhas):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cabecalho)
        w.writerows(linhas)


def _num(v):
    return f"{calc.q(v):.2f}".replace(".", ",")


def exportar_unidades(caminho, servico):
    gravar_csv(caminho, ["numero", "bloco", "proprietario", "fracao_ideal"],
               [(u["numero"], u["bloco"], u["proprietario"], str(u["fracao_ideal"]).replace(".", ","))
                for u in servico.listar_unidades()])


def exportar_cobrancas(caminho, servico, competencia):
    gravar_csv(caminho, ["unidade", "bloco", "proprietario", "competencia", "valor", "vencimento", "situacao", "valor_pago"],
               [(c["numero"], c["bloco"], c["proprietario"], c["competencia"], _num(c["valor"]),
                 c["vencimento"].strftime("%d/%m/%Y"), "Paga" if c["pago_em"] else "Em aberto",
                 _num(c["valor_pago"]) if c["valor_pago"] is not None else "")
                for c in servico.listar_cobrancas(competencia)])


def exportar_inadimplentes(caminho, servico):
    gravar_csv(caminho, ["unidade", "bloco", "proprietario", "competencia", "vencimento",
                         "dias_atraso", "valor", "multa", "juros", "total"],
               [(c["numero"], c["bloco"], c["proprietario"], c["competencia"],
                 c["vencimento"].strftime("%d/%m/%Y"), c["encargos"].dias_atraso, _num(c["valor"]),
                 _num(c["encargos"].multa), _num(c["encargos"].juros), _num(c["encargos"].total))
                for c in servico.inadimplentes()])


def exportar_moradores(caminho, servico):
    from .validacao import formatar_cpf
    gravar_csv(caminho, ["unidade", "bloco", "nome", "tipo", "cpf", "telefone", "email", "ativo"],
               [(m["numero"], m["bloco"], m["nome"], m["tipo"], formatar_cpf(m["cpf"]), m["telefone"],
                 m["email"], "sim" if m["ativo"] else "não")
                for m in servico.listar_moradores(somente_ativos=False)])
