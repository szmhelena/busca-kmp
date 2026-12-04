"""Algoritmos de busca de padrões: busca ingênua e KMP.

Só lógica: nada de arquivos, Git ou impressão. Cada busca devolve
(posicoes, comparacoes), com posições em base 0 (em caracteres) e o número
de comparações entre caracteres. Testes de índices não contam como comparação.
"""


def naive(texto, padrao):
    """Busca ingênua. Retorna (posicoes, comparacoes).

    posicoes: índices (base 0) onde o padrão começa, inclusive sobrepostos.
    comparacoes: número de comparações entre caracteres.
    """
    if padrao == "":
        raise ValueError("O padrão não pode ser vazio.")

    n, m = len(texto), len(padrao)
    posicoes = []
    comparacoes = 0

    for i in range(n - m + 1):      # se m > n, o range é vazio
        j = 0
        while j < m:
            comparacoes += 1
            if texto[i + j] != padrao[j]:
                break
            j += 1
        if j == m:
            posicoes.append(i)

    return posicoes, comparacoes


def construir_tabela(padrao):
    """Pré-processamento do KMP. Retorna (lps, comparacoes).

    lps[i] é o tamanho do maior prefixo de padrao[0..i] que também é sufixo
    dele (sem ser o trecho inteiro). Faz no máximo 2(m - 1) comparações.
    """
    if padrao == "":
        raise ValueError("O padrão não pode ser vazio.")

    m = len(padrao)
    lps = [0] * m
    comparacoes = 0
    k = 0   # tamanho do prefixo-sufixo atual
    i = 1

    while i < m:
        comparacoes += 1
        if padrao[i] == padrao[k]:
            k += 1
            lps[i] = k
            i += 1
        elif k > 0:
            k = lps[k - 1]      # recua sem avançar i
        else:
            lps[i] = 0
            i += 1

    return lps, comparacoes


def kmp(texto, padrao, lps):
    """Busca KMP usando a tabela já pronta. Retorna (posicoes, comparacoes).

    As comparações aqui são só as da busca; as do pré-processamento
    vêm de construir_tabela. A tabela deve ter sido construída para o mesmo
    padrão e pode ser reutilizada em quantos textos forem necessários.
    """
    if padrao == "":
        raise ValueError("O padrão não pode ser vazio.")
    if len(lps) != len(padrao):
        raise ValueError("A tabela de prefixos deve possuir o mesmo comprimento do padrão.")

    n, m = len(texto), len(padrao)
    posicoes = []
    comparacoes = 0
    i = 0   # posição no texto
    j = 0   # posição no padrão (começa em 0 a cada arquivo)

    while i < n:
        comparacoes += 1
        if texto[i] == padrao[j]:
            i += 1
            j += 1
            if j == m:
                posicoes.append(i - m)
                j = lps[j - 1]  # continua, permitindo sobreposição
        elif j > 0:
            j = lps[j - 1]      # recua no padrão, i não volta
        else:
            i += 1

    return posicoes, comparacoes
