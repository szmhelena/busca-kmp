import pytest
from busca.algoritmos import naive


def test_sobrepostas():
    posicoes, _ = naive("ABABABA", "ABA")
    assert posicoes == [0, 2, 4]


def test_texto_vazio():
    assert naive("", "A")[0] == []


def test_padrao_maior_que_texto():
    assert naive("AB", "ABC")[0] == []


def test_padrao_vazio_rejeitado():
    with pytest.raises(ValueError):
        naive("ABC", "")


def test_padrao_igual_ao_texto():
    assert naive("ABC", "ABC")[0] == [0]


def test_um_caractere():
    assert naive("banana", "a")[0] == [1, 3, 5]


def test_diferenca_de_caixa():
    assert naive("Abc", "abc")[0] == []


def test_acentos_e_espacos():
    assert naive("só um café", "é")[0] == [9]


def test_contagem_de_comparacoes():
    # alinhamentos 0..4: 3 + 1 + 3 + 1 + 3 comparações
    assert naive("ABABABA", "ABA")[1] == 11
    # alinhamentos 0..2: cada um faz 1 igualdade + 1 diferença
    assert naive("AAAA", "AB")[1] == 6