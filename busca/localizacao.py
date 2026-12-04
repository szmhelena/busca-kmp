from bisect import bisect_right


def inicios_de_linhas(texto):
    """Posições (base 0) de início de linha; CR, LF e CRLF, sem normalizar."""
    inicios = [0]
    for i, c in enumerate(texto):
        if c == "\n" or (c == "\r" and (i + 1 == len(texto) or texto[i + 1] != "\n")):
            inicios.append(i + 1)
    return inicios


def linha_coluna(posicao, inicios):
    """Converte posição (base 0) em (linha, coluna), ambas base 1."""
    idx = bisect_right(inicios, posicao) - 1
    return idx + 1, posicao - inicios[idx] + 1


def conteudo_da_linha(texto, inicios, linha):
    """Texto da linha (base 1), sem seu terminador CR, LF ou CRLF."""
    ini = inicios[linha - 1]
    fim = inicios[linha] if linha < len(inicios) else len(texto)
    if linha < len(inicios):
        if texto[fim - 1] == "\n":
            fim -= 1
            if fim > ini and texto[fim - 1] == "\r":
                fim -= 1
        elif texto[fim - 1] == "\r":
            fim -= 1
    return texto[ini:fim]
