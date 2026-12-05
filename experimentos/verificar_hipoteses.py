# Contagens auxiliares usadas na discussão do relatório (não fazem parte da busca).

# Uso (na raiz do projeto, depois de reconstruir o corpus):
#     python -m experimentos.verificar_hipoteses

import sys

from busca.corpus import ErroCorpus
from experimentos.reconstruir_corpus import carregar_config

from experimentos.rodar import CONFIG, DADOS, MARCADOR, carregar_corpus, medir


def main():
    try:
        config = carregar_config(CONFIG)
        arquivos, _ = carregar_corpus(config, DADOS)
    except (ErroCorpus, OSError, ValueError, RecursionError) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    textos = [a[2] for a in arquivos]
    N = sum(len(t) for t in textos)

    # Diagnóstico: conta caractere a caractere, sem usar funções de busca de texto.
    espacos = sum(1 for t in textos for c in t if c == " ")
    retornos = sum(1 for t in textos for c in t if c == "\r")

    padrao = " " * 8 + MARCADOR
    _, _, busca_kmp = medir(textos, padrao, "kmp")

    print(f"N = {N}")
    print(f"espaços no corpus = {espacos}   "
          f"(busca do KMP com '8 espaços + {MARCADOR}' menos N = {busca_kmp - N})")
    print(f"caracteres \\r no corpus = {retornos}   "
          "(0: o corpus não tem fim de linha CRLF)")

    print("m, piso do ingênuo = soma de max(0, n_i - m + 1)")
    for m in (4, 7, 9, 10, 34):
        print(m, sum(max(0, len(t) - m + 1) for t in textos))


if __name__ == "__main__":
    raise SystemExit(main())
