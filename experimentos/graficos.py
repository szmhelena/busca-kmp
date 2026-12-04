"""Gera os gráficos a partir de experimentos/resultados/resultados.csv."""
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # só grava arquivos, sem abrir janela
import matplotlib.pyplot as plt

RES = Path("experimentos/resultados")
NOMES_FAMILIAS = {"indentacao": "indentação", "prefixo": "prefixo"}


def ler():
    with open(RES / "resultados.csv", encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    for l in linhas:
        for c in ("m", "arquivos", "N", "ocorrencias",
                  "naive_pre", "naive_busca", "kmp_pre", "kmp_busca"):
            l[c] = int(l[c])
        l["fracao"] = float(l["fracao"])
        l["padrao"] = json.loads(l["padrao"])
        l["naive_total"] = l["naive_pre"] + l["naive_busca"]
        l["kmp_total"] = l["kmp_pre"] + l["kmp_busca"]
    return linhas


def rotulo(padrao):
    resto = padrao.lstrip(" ")
    espacos = len(padrao) - len(resto)
    if espacos >= 2:
        return f"{espacos} espaços + {resto!r}"
    r = repr(padrao)
    return r if len(r) <= 24 else r[:21] + "…'"


def grafico_n(linhas):
    grupos = defaultdict(list)
    for l in linhas:
        if l["serie"] == "N":
            grupos[l["padrao"]].append(l)
    colunas = 4
    n_lin = (len(grupos) + colunas - 1) // colunas
    fig, eixos = plt.subplots(n_lin, colunas, figsize=(4.4 * colunas, 3.5 * n_lin), squeeze=False)
    for ax, (padrao, rows) in zip(eixos.flat, grupos.items()):
        rows.sort(key=lambda r: r["N"])
        xs = [r["N"] for r in rows]
        ax.plot(xs, [r["naive_total"] for r in rows], "o-", label="Ingênuo")
        ax.plot(xs, [r["kmp_total"] for r in rows], "s--", label="KMP (pré + busca)")
        ax.set_title(f"{rotulo(padrao)}  m={len(padrao)}  ({rows[0]['categoria']})", fontsize=9)
        ax.set_xlabel("N (caracteres do corpus)")
        ax.set_ylabel("comparações")
        ax.grid(alpha=0.3)
    for ax in list(eixos.flat)[len(grupos):]:
        ax.axis("off")
    eixos.flat[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(RES / "comparacoes_vs_N.png", dpi=150)
    plt.close(fig)


def grafico_m(linhas):
    familias = defaultdict(list)
    for l in linhas:
        if l["serie"] == "m":
            familias[l["familia"]].append(l)
    fig, eixos = plt.subplots(1, len(familias), figsize=(5.8 * len(familias), 4.2), squeeze=False)
    for ax, (fam, rows) in zip(eixos.flat, familias.items()):
        rows.sort(key=lambda r: r["m"])
        xs = [r["m"] for r in rows]
        ax.plot(xs, [r["naive_total"] for r in rows], "o-", label="Ingênuo")
        ax.plot(xs, [r["kmp_total"] for r in rows], "s--", label="KMP (pré + busca)")
        ax.set_title(f"Família: {NOMES_FAMILIAS.get(fam, fam)} (corpus completo)")
        ax.set_xlabel("m (comprimento do padrão)")
        ax.set_ylabel("comparações")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(RES / "comparacoes_vs_m.png", dpi=150)
    plt.close(fig)


def grafico_razao(linhas):
    vistos, itens = set(), []
    for l in linhas:
        if l["fracao"] == 1.0 and l["padrao"] not in vistos:
            vistos.add(l["padrao"])
            itens.append((l["naive_total"] / max(1, l["kmp_total"]), l))
    itens.sort(key=lambda t: t[0])
    fig, ax = plt.subplots(figsize=(8, 0.35 * len(itens) + 1.5))
    ax.barh([f"{rotulo(l['padrao'])} (m={l['m']})" for _, l in itens], [r for r, _ in itens])
    ax.axvline(1, color="black", linewidth=1)
    ax.set_xlabel("comparações do ingênuo ÷ comparações do KMP  (> 1: KMP faz menos)")
    fig.tight_layout()
    fig.savefig(RES / "razao_naive_kmp.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    dados = ler()
    grafico_n(dados)
    grafico_m(dados)
    grafico_razao(dados)
    print(f"Gráficos gravados em {RES}/")