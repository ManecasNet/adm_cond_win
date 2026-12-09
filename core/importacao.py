"""Importação de CSV (separador ; ou , detectado automaticamente)."""
import csv
from dataclasses import dataclass, field

from . import calculos as calc


@dataclass
class RelatorioImportacao:
    importados: int = 0
    erros: list = field(default_factory=list)  # [(linha, mensagem)]


def _ler_csv(caminho):
    with open(caminho, newline="", encoding="utf-8-sig") as f:
        amostra = f.read(2048)
        f.seek(0)
        delim = ";" if amostra.count(";") >= amostra.count(",") else ","
        leitor = csv.DictReader(f, delimiter=delim)
        leitor.fieldnames = [(n or "").strip().lower() for n in (leitor.fieldnames or [])]
        yield from enumerate(leitor, start=2)


def importar_unidades(caminho, servico) -> RelatorioImportacao:
    """Colunas: numero;bloco;proprietario;fracao_ideal"""
    rel = RelatorioImportacao()
    for n, l in _ler_csv(caminho):
        try:
            fracao = calc.parse_decimal(l.get("fracao_ideal") or "0")
            servico.cadastrar_unidade(l.get("numero", ""), l.get("bloco", ""),
                                      l.get("proprietario", ""), fracao)
            rel.importados += 1
        except ValueError as e:
            rel.erros.append((n, str(e)))
    return rel


def importar_despesas(caminho, servico) -> RelatorioImportacao:
    """Colunas: competencia;descricao;categoria;valor"""
    rel = RelatorioImportacao()
    for n, l in _ler_csv(caminho):
        try:
            servico.lancar_despesa(l.get("competencia", ""), l.get("descricao", ""),
                                   calc.parse_decimal(l.get("valor", "")), l.get("categoria", ""))
            rel.importados += 1
        except ValueError as e:
            rel.erros.append((n, str(e)))
    return rel


def importar_moradores(caminho, servico) -> RelatorioImportacao:
    """Colunas: unidade;bloco;nome;tipo;cpf;telefone;email   (tipo: proprietario | inquilino)"""
    rel = RelatorioImportacao()
    for n, l in _ler_csv(caminho):
        try:
            u = servico.buscar_unidade(l.get("unidade", ""), l.get("bloco", ""))
            if not u:
                raise ValueError(f"Unidade {l.get('unidade', '')} {l.get('bloco', '')} não encontrada.")
            servico.cadastrar_morador(u["id"], l.get("nome", ""), (l.get("tipo") or "proprietario"),
                                      l.get("cpf", ""), l.get("telefone", ""), l.get("email", ""))
            rel.importados += 1
        except ValueError as e:
            rel.erros.append((n, str(e)))
    return rel
