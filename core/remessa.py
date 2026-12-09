"""Arquivo de remessa CNAB 400 (modelo básico).
ATENÇÃO: cada banco tem seu próprio manual de layout. Este módulo gera a estrutura geral
(header, detalhes, trailer; 400 colunas) com campos essenciais. Antes de enviar ao banco,
confira as posições com o manual do seu banco e ajuste a tabela de campos em _detalhe()."""
import re
import unicodedata
from datetime import date


def _txt(s):
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()


def _set(linha, inicio, tam, valor, numerico=False):
    if numerico:
        s = re.sub(r"\D", "", str(valor)).zfill(tam)[-tam:]
    else:
        s = _txt(valor)[:tam].ljust(tam)
    linha[inicio - 1:inicio - 1 + tam] = list(s)


def _nova():
    return [" "] * 400


def gerar_remessa(caminho, boletos, sequencial=1, hoje: date | None = None):
    if not boletos:
        raise ValueError("Não há boletos para a remessa.")
    ced = boletos[0].cedente
    if len(re.sub(r"\D", "", ced.cnpj)) != 14:
        raise ValueError("Informe o CNPJ do beneficiário (14 dígitos) em Configurações.")
    hoje = hoje or date.today()
    ddmmaa = hoje.strftime("%d%m%y")
    linhas = []

    h = _nova()
    for ini, tam, val, num in [(1, 1, "0", 0), (2, 1, "1", 0), (3, 7, "REMESSA", 0), (10, 2, "01", 1),
                               (12, 15, "COBRANCA", 0), (27, 20, ced.agencia + ced.conta, 1),
                               (47, 30, ced.nome, 0), (77, 3, ced.banco, 1), (95, 6, ddmmaa, 1),
                               (111, 7, sequencial, 1), (395, 6, 1, 1)]:
        _set(h, ini, tam, val, bool(num))
    linhas.append("".join(h))

    for n, b in enumerate(boletos, start=2):
        d = _nova()
        for ini, tam, val, num in [
            (1, 1, "1", 0), (2, 2, "02", 1), (4, 14, ced.cnpj, 1), (18, 4, ced.agencia, 1),
            (22, 8, ced.conta, 1), (30, 2, ced.carteira, 1), (32, 11, b.nosso_numero, 1),
            (43, 10, b.cobranca_id, 1), (53, 6, b.vencimento.strftime("%d%m%y"), 1),
            (59, 13, int(b.valor * 100), 1), (72, 2, "01", 1), (74, 2, "01", 1), (76, 6, ddmmaa, 1),
            (89, 2, "01" if b.sacado_cpf else "00", 1), (91, 14, b.sacado_cpf, 1),
            (105, 40, f"{b.sacado_nome} - {b.unidade}", 0), (395, 6, n, 1)]:
            _set(d, ini, tam, val, bool(num))
        linhas.append("".join(d))

    t = _nova()
    _set(t, 1, 1, "9")
    _set(t, 395, 6, len(linhas) + 1, True)
    linhas.append("".join(t))
    with open(caminho, "w", encoding="ascii", newline="") as f:
        f.write("\r\n".join(linhas) + "\r\n")
    return len(boletos)
