"""Gráficos simples desenhados em tk.Canvas (sem dependências externas)."""
COR_TEXTO, COR_GRADE = "#333333", "#dddddd"
CORES = {"Cobrado": "#4C72B0", "Recebido": "#55A868", "Em aberto": "#C44E52"}


def abreviar(v: float) -> str:
    v = float(v)
    return f"{v / 1000:.1f}k".replace(".0k", "k") if abs(v) >= 1000 else f"{v:.0f}"


def _prepara(c, titulo):
    c.delete("all")
    w, h = c.winfo_width(), c.winfo_height()
    if w < 50 or h < 50:
        return None
    c.create_text(8, 10, text=titulo, anchor="w", font=("Segoe UI", 9, "bold"), fill=COR_TEXTO)
    return w, h


def barras_agrupadas(c, titulo, rotulos, series):
    """series: [(nome, valores)] — uma barra por série em cada rótulo."""
    dim = _prepara(c, titulo)
    if not dim:
        return
    w, h = dim
    e, d, t, b = 48, 10, 40, 24
    maximo = max([float(v) for _, vs in series for v in vs] + [1]) * 1.1
    for i in range(5):
        y = h - b - (h - t - b) * i / 4
        c.create_line(e, y, w - d, y, fill=COR_GRADE)
        c.create_text(e - 4, y, text=abreviar(maximo * i / 4), anchor="e", font=("Segoe UI", 7), fill=COR_TEXTO)
    n, largura = len(rotulos), (w - e - d) / max(len(rotulos), 1)
    bw = largura * 0.8 / len(series)
    for i, rot in enumerate(rotulos):
        x0 = e + largura * i + largura * 0.1
        for j, (nome, vs) in enumerate(series):
            altura = (h - t - b) * float(vs[i]) / maximo
            c.create_rectangle(x0 + bw * j, h - b - altura, x0 + bw * (j + 1) - 1, h - b,
                               fill=CORES.get(nome, "#888"), outline="")
        c.create_text(e + largura * (i + 0.5), h - b + 10, text=f"{rot[5:]}/{rot[2:4]}",
                      font=("Segoe UI", 7), fill=COR_TEXTO)
    x = e
    for nome, _ in series:  # legenda
        c.create_rectangle(x, 22, x + 8, 30, fill=CORES.get(nome, "#888"), outline="")
        c.create_text(x + 11, 26, text=nome, anchor="w", font=("Segoe UI", 7), fill=COR_TEXTO)
        x += 75


def barras_horizontais(c, titulo, itens, cor, fmt):
    """itens: [(rotulo, valor)]"""
    dim = _prepara(c, titulo)
    if not dim:
        return
    w, h = dim
    if not itens:
        c.create_text(w / 2, h / 2, text="Sem dados", fill="#888", font=("Segoe UI", 9))
        return
    itens = itens[:6]
    rot_w, t = 110, 26
    maximo = max(float(v) for _, v in itens) or 1
    linha = (h - t - 6) / len(itens)
    for i, (rot, v) in enumerate(itens):
        y = t + linha * i
        comp = (w - rot_w - 90) * float(v) / maximo
        c.create_text(6, y + linha / 2, text=rot[:18], anchor="w", font=("Segoe UI", 8), fill=COR_TEXTO)
        c.create_rectangle(rot_w, y + 3, rot_w + max(comp, 1), y + linha - 3, fill=cor, outline="")
        c.create_text(rot_w + comp + 4, y + linha / 2, text=fmt(v), anchor="w",
                      font=("Segoe UI", 8), fill=COR_TEXTO)
