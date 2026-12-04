from bisect import bisect_right


def inicios_de_linhas(texto):
    """Posições (base 0) onde cada linha começa. Sempre tem ao menos [0]."""
    inicios = [0]
    for i, c in enumerate(texto):
        if c == "\n":
            inicios.append(i + 1)
    return inicios


def linha_coluna(posicao, inicios):
    """Converte posição (base 0) em (linha, coluna), ambas base 1."""
    idx = bisect_right(inicios, posicao) - 1
    return idx + 1, posicao - inicios[idx] + 1


def conteudo_da_linha(texto, inicios, linha):
    """Texto da linha (base 1), sem o \\n nem um \\r final."""
    ini = inicios[linha - 1]
    fim = inicios[linha] - 1 if linha < len(inicios) else len(texto)
    return texto[ini:fim].rstrip("\r")