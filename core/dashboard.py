"""Indicadores do painel. Só lê dados via CondominioService."""
from datetime import date
from decimal import Decimal

ZERO = Decimal("0.00")


def competencias_anteriores(comp: str, n: int = 6):
    a, m = int(comp[:4]), int(comp[5:])
    saida = []
    for i in range(n - 1, -1, -1):
        mm, aa = m - i, a
        while mm <= 0:
            mm, aa = mm + 12, aa - 1
        saida.append(f"{aa:04d}-{mm:02d}")
    return saida


def _faixa(dias):
    return "1-30 dias" if dias <= 30 else "31-60 dias" if dias <= 60 else "61-90 dias" if dias <= 90 else "90+ dias"


def montar_dashboard(servico, competencia: str, hoje: date | None = None, meses: int = 6) -> dict:
    hoje = hoje or date.today()
    r = servico.resumo_competencia(competencia)
    cobs = servico.listar_cobrancas(competencia)
    inad = servico.inadimplentes(hoje)

    serie = []
    for c in competencias_anteriores(competencia, meses):
        x = servico.resumo_competencia(c)
        serie.append({"competencia": c, "cobrado": x["cobrado"], "recebido": x["recebido"],
                      "em_aberto": x["em_aberto"]})

    por_cat = {}
    for d in servico.listar_despesas(competencia):
        k = d["categoria"].strip() or "Sem categoria"
        por_cat[k] = por_cat.get(k, ZERO) + d["valor"]

    ordem = ["1-30 dias", "31-60 dias", "61-90 dias", "90+ dias"]
    aging = {f: [0, ZERO] for f in ordem}
    por_unid = {}
    for c in inad:
        f = aging[_faixa(c["encargos"].dias_atraso)]
        f[0] += 1
        f[1] += c["encargos"].total
        u = por_unid.setdefault(c["unidade_id"], {"unidade": f'{c["numero"]} {c["bloco"]}'.strip(),
                                                  "nome": c["proprietario"], "total": ZERO, "dias": 0})
        u["total"] += c["encargos"].total
        u["dias"] = max(u["dias"], c["encargos"].dias_atraso)

    n, pagas = len(cobs), sum(1 for c in cobs if c["pago_em"])
    return {
        "competencia": competencia, "n_unidades": len(servico.listar_unidades()),
        "kpis": {"cobrado": r["cobrado"], "recebido": r["recebido"], "em_aberto": r["em_aberto"],
                 "despesas": r["ordinarias"], "fundo_saldo": r["saldo_fundo"],
                 "inad_total": sum((c["encargos"].total for c in inad), ZERO),
                 "inad_unidades": len(por_unid), "n_cobrancas": n, "n_pagas": pagas,
                 "adimplencia_pct": (pagas * 100 / n) if n else None},
        "serie": serie,
        "despesas_categoria": sorted(por_cat.items(), key=lambda kv: kv[1], reverse=True),
        "aging": [(f, aging[f][0], aging[f][1]) for f in ordem],
        "top_inadimplentes": sorted(por_unid.values(), key=lambda u: u["total"], reverse=True)[:5],
    }
