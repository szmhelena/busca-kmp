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