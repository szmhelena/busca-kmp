"""Experimentos: ingênuo x KMP, comparados só por contagem de comparações.

Uso (na raiz do projeto, com o venv ativo):
    python -m experimentos.reconstruir_corpus
    python -m experimentos.rodar
    python -m experimentos.graficos
"""
import csv
import hashlib
import json
import platform
import random
import sys
from bisect import bisect_left
from itertools import accumulate
from pathlib import Path

from busca.consulta import _preparar
from busca.corpus import ErroCorpus, iterar_arquivos
from experimentos.reconstruir_corpus import (
    carregar_config, validar_config, validar_entrada, verificar_checkout,
)

CONFIG = Path("experimentos/corpus.json")
DADOS = Path("data_exp")
SAIDA = Path("experimentos/resultados")

SEMENTE = 42
FRACOES = (0.10, 0.25, 0.50, 0.75, 1.00)

MARCADOR = "QZXJ"  # sequência que não deve existir em nenhum arquivo do corpus
BASE_PREFIXO = "from __future__ import annotations"

# (categoria, padrão). As categorias são hipóteses: confira as contagens no CSV.
PADROES_N = [
    ("frequente", "e"),
    ("frequente", "import "),
    ("raro", BASE_PREFIXO),
    ("raro", "import os"),
    ("raro", "ProxyError"),
    ("ausente", MARCADOR),
    ("ausente", " " * 8 + MARCADOR),
    ("ausente", " " * 32 + MARCADOR),
]

FAMILIAS_M = {
    "prefixo": [("frequente" if n <= 4 else "raro", BASE_PREFIXO[:n]) for n in (1, 2, 4, 8, 16, 34)],
    "indentacao": [("ausente", " " * k + MARCADOR) for k in (0, 1, 2, 4, 8, 16, 32)],
}

COLUNAS = [
    "serie", "familia", "categoria", "padrao", "m", "fracao", "arquivos", "N",
    "ocorrencias", "naive_pre", "naive_busca", "kmp_pre", "kmp_busca",
]


def carregar_corpus(config, dados):
    """Lê as cópias locais após verificar a integridade do checkout."""
    validar_config(config)
    entradas = [(r, validar_entrada(r)) for r in config["repos"]]
    arquivos, repos = [], []
    for r, (dono, nome) in entradas:
        raiz = Path(dados) / "repos" / dono / nome
        if not raiz.is_dir():
            raise ErroCorpus(f"{raiz} não existe. Rode: python -m experimentos.reconstruir_corpus")
        verificar_checkout(raiz, r["commit"])
        ignorados = {}
        pesquisados = caracteres = 0
        for caminho, texto in iterar_arquivos(raiz, ignorados):
            arquivos.append((r["id"], caminho, texto))
            pesquisados += 1
            caracteres += len(texto)
        if ignorados.get("falha de leitura") or ignorados.get("caminho inválido ou reservado"):
            raise ErroCorpus(f"{r['id']}: corpus incompleto por falha de leitura ou caminho inválido.")
        repos.append({
            "id": r["id"], "url": r["url"], "commit": r["commit"],
            "arquivos_pesquisados": pesquisados,
            "arquivos_ignorados": sum(ignorados.values()),
            "caracteres": caracteres,
        })
    if not arquivos:
        raise ErroCorpus("Corpus vazio.")
    arquivos.sort(key=lambda a: (a[0], a[1]))  # ordem determinística
    return arquivos, repos


def assinatura_corpus(arquivos):
    """SHA-256 da lista ordenada de caminhos e textos efetivamente pesquisados."""
    h = hashlib.sha256()
    for repo, caminho, texto in sorted(arquivos, key=lambda a: (a[0], a[1])):
        for campo in (repo, caminho, texto):
            dados = campo.encode("utf-8", errors="surrogatepass")
            h.update(len(dados).to_bytes(8, "big"))
            h.update(dados)
    return h.hexdigest()


def subconjuntos(arquivos, fracoes, semente=SEMENTE):
    """Subconjuntos aninhados (cada um contém o anterior), por fração dos caracteres.

    Retorna {fracao: [textos]}. A fração 1.0 contém todos os arquivos.
    """
    ordem = list(range(len(arquivos)))
    random.Random(semente).shuffle(ordem)
    acumulado = list(accumulate(len(arquivos[i][2]) for i in ordem))
    total = acumulado[-1]
    resultado = {}
    for f in fracoes:
        if f >= 1.0:
            corte = len(ordem)
        else:
            corte = min(bisect_left(acumulado, f * total) + 1, len(ordem))
        resultado[f] = [arquivos[i][2] for i in ordem[:corte]]
    return resultado


def medir(textos, padrao, algoritmo):
    """Roda um algoritmo sobre todos os textos. Retorna (ocorrencias, pre, busca).

    ocorrencias é a lista de (índice do arquivo, posição): permite comparar
    os conjuntos exatos de ocorrências, e não só as contagens.
    """
    buscar, pre = _preparar(algoritmo, padrao)  # tabela do KMP: uma vez por consulta
    ocorrencias, busca = [], 0
    for i, texto in enumerate(textos):
        posicoes, comparacoes = buscar(texto)
        busca += comparacoes
        ocorrencias.extend((i, p) for p in posicoes)
    return ocorrencias, pre, busca


def configuracao(serie, familia, categoria, padrao, fracao, textos):
    oc_naive, pre_naive, busca_naive = medir(textos, padrao, "naive")
    oc_kmp, pre_kmp, busca_kmp = medir(textos, padrao, "kmp")
    if oc_naive != oc_kmp:
        raise AssertionError(
            f"Os algoritmos divergem (série {serie}, padrão {padrao!r}, fração {fracao}): "
            f"naive={len(oc_naive)} ocorrências, kmp={len(oc_kmp)}."
        )
    return {
        "serie": serie, "familia": familia, "categoria": categoria, "padrao": padrao,
        "m": len(padrao), "fracao": fracao, "arquivos": len(textos),
        "N": sum(len(t) for t in textos), "ocorrencias": len(oc_kmp),
        "naive_pre": pre_naive, "naive_busca": busca_naive,
        "kmp_pre": pre_kmp, "kmp_busca": busca_kmp,
    }


def main():
    try:
        config = carregar_config(CONFIG)
        arquivos, repos = carregar_corpus(config, DADOS)
    except (OSError, ErroCorpus, ValueError, RecursionError) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1

    completo = [a[2] for a in arquivos]
    sub = subconjuntos(arquivos, FRACOES)
    print(f"Corpus: {len(arquivos)} arquivos, {sum(len(t) for t in completo)} caracteres.")

    cache, linhas = {}, []

    def rodar(serie, familia, categoria, padrao, fracao, textos):
        chave = (padrao, fracao)
        if chave not in cache:  # evita repetir uma medição idêntica
            cache[chave] = configuracao(serie, familia, categoria, padrao, fracao, textos)
        linha = dict(cache[chave], serie=serie, familia=familia, categoria=categoria)
        linhas.append(linha)
        print(f"[{serie} {fracao:>4.0%}] {padrao!r:.40} m={linha['m']} z={linha['ocorrencias']} "
              f"naive={linha['naive_busca']} kmp={linha['kmp_pre']}+{linha['kmp_busca']}")

    for fracao in FRACOES:
        for categoria, padrao in PADROES_N:
            rodar("N", "-", categoria, padrao, fracao, sub[fracao])
    for familia, padroes in FAMILIAS_M.items():
        for categoria, padrao in padroes:
            rodar("m", familia, categoria, padrao, 1.0, completo)

    SAIDA.mkdir(parents=True, exist_ok=True)
    with open(SAIDA / "resultados.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        for l in linhas:
            w.writerow({**l, "padrao": json.dumps(l["padrao"], ensure_ascii=False)})
    with open(SAIDA / "corpus.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(repos[0]))
        w.writeheader()
        w.writerows(repos)
    (SAIDA / "meta.json").write_text(json.dumps({
        "semente": SEMENTE, "fracoes": FRACOES, "python": platform.python_version(),
        "corpus_sha256": assinatura_corpus(arquivos),
    }, indent=2), encoding="utf-8")

    for l in linhas:
        if l["categoria"] == "ausente" and l["ocorrencias"] > 0 and l["fracao"] == 1.0:
            print(f"AVISO: o padrão 'ausente' {l['padrao']!r} tem {l['ocorrencias']} ocorrências. "
                  "Troque o MARCADOR.")
    print(f"Resultados em {SAIDA}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())