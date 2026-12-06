"""Gráfico de exemplo: taxa de evento de cada bin ao longo das safras, para 3 métodos.

Uso: python grafico_exemplo.py [base] [variável]   (padrão: "Beijing PM2.5" vento_acumulado)
Saída: ../resultados/grafico_exemplo.png
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experimentos import SAIDA, load_beijing, load_bike, load_cenipa, methods
from metricas import count_table, crossings, iv

BASES = {"CENIPA": load_cenipa, "Beijing PM2.5": load_beijing, "Bike Sharing": load_bike}
METODOS = ["OptBinning padrão", "SBOptimalBinning gap 2pp", "Ajuste de faixas, rascunho quintis"]
CORES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]  # ordem fixa, validada
TEXTO, TEXTO2, GRADE, ALERTA = "#191919", "#666666", "#e6e6e6", "#dc3c3d"


def rotulos(cuts):
    f = lambda v: f"{v:g}"
    if len(cuts) == 0:
        return ["todos"]
    return [f"< {f(cuts[0])}"] + [f"{f(a)} a {f(b)}" for a, b in zip(cuts[:-1], cuts[1:])] + [f"≥ {f(cuts[-1])}"]


def safras_com_cruzamento(n, bad, min_n=30):
    """Por safra: houve algum par de bins vizinhos (na ordem de risco agregada) invertido?"""
    order = np.argsort(bad.sum(0) / np.maximum(n.sum(0), 1), kind="stable")
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(n >= min_n, bad / n, np.nan)[:, order]
    d = np.diff(r, axis=1)
    return np.nan_to_num(d <= 0, nan=0).any(axis=1) if d.size else np.zeros(len(n), bool)


def espalhar(ys, gap):
    """Afasta rótulos de fim de linha para não se sobreporem."""
    idx = np.argsort(ys)
    out = np.array(ys, float)
    for a, b in zip(idx[:-1], idx[1:]):
        out[b] = max(out[b], out[a] + gap)
    return out


def main(base="Beijing PM2.5", feat="vento_acumulado"):
    df, train = BASES[base]()
    d = df[[feat, "y", "safra"]].dropna()
    tr_mask = train.loc[d.index].to_numpy()
    tr = d[tr_mask]
    x, y, s = tr[feat].to_numpy(float), tr.y.to_numpy(), tr.safra.to_numpy()
    trend = "descending" if np.corrcoef(x, y)[0, 1] < 0 else "ascending"
    fns = methods(x, y, s, trend)

    safras = np.unique(d.safra)
    n_tr = len(np.unique(s))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), sharey=True)
    for ax, nome in zip(axes, METODOS):
        cuts = np.asarray(fns[nome](), float)
        _, n, bad = count_table(d[feat].to_numpy(float), d.y.to_numpy(), d.safra.to_numpy(), cuts)
        flags = np.r_[safras_com_cruzamento(n[:n_tr], bad[:n_tr]), safras_com_cruzamento(n[n_tr:], bad[n_tr:])]
        c_tr, p_tr = crossings(n[:n_tr], bad[:n_tr])
        c_oot, p_oot = crossings(n[n_tr:], bad[n_tr:])
        iv_oot = iv(n[n_tr:].sum(0), bad[n_tr:].sum(0))
        with np.errstate(divide="ignore", invalid="ignore"):
            taxa = np.where(n >= 30, bad / n, np.nan) * 100

        t = np.arange(len(safras))
        ax.axvspan(n_tr - 0.5, len(safras) - 0.5, color="#f2f2f2", zorder=0)
        ax.text((n_tr + len(safras) - 1) / 2, 0.985, "fora do\ntempo", transform=ax.get_xaxis_transform(),
                va="top", ha="center", fontsize=8.5, color=TEXTO2)
        for i in np.flatnonzero(flags):
            ax.axvline(i, color=ALERTA, alpha=0.25, lw=6, zorder=0.5)
        labs = rotulos(cuts)
        for b in range(taxa.shape[1]):
            ax.plot(t, taxa[:, b], color=CORES[b], lw=2, marker="o", ms=3.5, label=labs[b], zorder=2)
        last = taxa[-1]
        ok = ~np.isnan(last)
        for b, yy in zip(np.flatnonzero(ok), espalhar(last[ok], 4.5)):
            ax.annotate(labs[b], (t[-1], last[b]), xytext=(t[-1] + 0.6, yy), fontsize=8.5, color=TEXTO,
                        va="center", annotation_clip=False,
                        arrowprops=dict(arrowstyle="-", color=CORES[b], lw=1.2))

        vencedor = nome == METODOS[-1]
        ax.set_title(nome + ("  ← vencedor" if vencedor else ""), loc="left", fontsize=12,
                     fontweight="bold" if vencedor else "normal", color=TEXTO, pad=26)
        ax.text(0, 1.02, f"{len(cuts) + 1} bins · cruzamentos: treino {c_tr}/{p_tr}, OOT {c_oot}/{p_oot} · IV OOT {iv_oot:.2f}",
                transform=ax.transAxes, fontsize=9, color=TEXTO2)
        ax.set_xticks(t[::4])
        ax.set_xticklabels([f"{str(v)[:4]}T{str(v)[4]}" if base == "Beijing PM2.5" else str(v) for v in safras[::4]],
                           fontsize=8.5, color=TEXTO2)
        ax.set_xlim(-0.5, len(safras) + 3.2)
        ax.grid(axis="y", color=GRADE, lw=0.8)
        ax.tick_params(colors=TEXTO2, length=0)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.legend(loc="upper left", bbox_to_anchor=(0, -0.08), fontsize=8.5, frameon=False, ncol=3,
                  handlelength=1.5, columnspacing=1.2)

    axes[0].set_ylabel("taxa de evento (%)", color=TEXTO2)
    fig.suptitle(f"Taxa de evento de cada bin ao longo das safras · {feat} ({base})",
                 x=0.01, ha="left", fontsize=14, color=TEXTO, y=1.0)
    fig.text(0.01, 0.925, "Cada linha é um bin. Linhas que se cruzam = o bin trocou de ordem de risco naquela safra. "
             "Faixa vermelha = safra com cruzamento.", fontsize=10, color=TEXTO2)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    SAIDA.mkdir(exist_ok=True)
    out = SAIDA / "grafico_exemplo.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
    print("salvo em", out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
