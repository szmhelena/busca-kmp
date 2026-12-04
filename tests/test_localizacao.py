from busca.algoritmos import construir_tabela, kmp
from busca.localizacao import inicios_de_linhas, linha_coluna, conteudo_da_linha


def test_inicios_de_linhas():
    assert inicios_de_linhas("ab\ncd\nef") == [0, 3, 6]
    assert inicios_de_linhas("") == [0]
    assert inicios_de_linhas("ab\n") == [0, 3]


def test_linha_coluna_primeira_linha():
    inicios = inicios_de_linhas("ABABABA")
    assert linha_coluna(2, inicios) == (1, 3)


def test_linha_coluna_varias_linhas():
    inicios = inicios_de_linhas("ab\ncd\nef")
    assert linha_coluna(2, inicios) == (1, 3)   # o próprio \n
    assert linha_coluna(3, inicios) == (2, 1)   # primeiro char da linha 2
    assert linha_coluna(4, inicios) == (2, 2)
    assert linha_coluna(6, inicios) == (3, 1)


def test_colunas_em_caracteres_unicode():
    texto = "só um café\nção"
    inicios = inicios_de_linhas(texto)
    assert linha_coluna(9, inicios) == (1, 10)  # o 'é'
    assert linha_coluna(11, inicios) == (2, 1)  # o 'ç'
    assert linha_coluna(12, inicios) == (2, 2)  # o 'ã'


def test_conteudo_da_linha():
    texto = "ab\ncd\nef"
    inicios = inicios_de_linhas(texto)
    assert conteudo_da_linha(texto, inicios, 1) == "ab"
    assert conteudo_da_linha(texto, inicios, 2) == "cd"
    assert conteudo_da_linha(texto, inicios, 3) == "ef"


def test_conteudo_com_crlf_e_linha_final_vazia():
    assert conteudo_da_linha("ab\r\ncd", inicios_de_linhas("ab\r\ncd"), 1) == "ab"
    assert conteudo_da_linha("ab\n", inicios_de_linhas("ab\n"), 2) == ""
    assert conteudo_da_linha("", inicios_de_linhas(""), 1) == ""


def test_kmp_mais_localizacao_nao_cruza_linhas():
    texto = "ABABA\nABA"
    lps, _ = construir_tabela("ABA")
    posicoes, _ = kmp(texto, "ABA", lps)
    inicios = inicios_de_linhas(texto)
    assert [linha_coluna(p, inicios) for p in posicoes] == [(1, 1), (1, 3), (2, 1)]
    assert conteudo_da_linha(texto, inicios, 2) == "ABA"

def test_localizacao_com_terminadores_mistos():
    texto = "á\rb\r\n\nç\r\r"
    inicios = inicios_de_linhas(texto)
    assert inicios == [0, 2, 5, 6, 8, 9]
    assert linha_coluna(0, inicios) == (1, 1)
    assert linha_coluna(2, inicios) == (2, 1)
    assert linha_coluna(6, inicios) == (4, 1)
    assert [conteudo_da_linha(texto, inicios, l) for l in range(1, 7)] == ["á", "b", "", "ç", "", ""]
