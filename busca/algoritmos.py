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
    """Pré-processamento do KMP. Retorna (lps, comparacoes)."""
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
    vêm de construir_tabela.
    """
    if padrao == "":
        raise ValueError("O padrão não pode ser vazio.")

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