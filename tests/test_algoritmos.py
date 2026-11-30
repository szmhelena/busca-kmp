import random
import pytest
from busca.algoritmos import naive, construir_tabela, kmp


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

def test_tabela_abab_c():
    lps, comps = construir_tabela("ABABC")
    assert lps == [0, 0, 1, 2, 0]
    assert comps == 5


def test_tabela_prefixos_repetidos():
    assert construir_tabela("AABAAB")[0] == [0, 1, 0, 1, 2, 3]


def test_kmp_sobrepostas_e_contagem():
    lps, pre = construir_tabela("ABA")
    posicoes, busca = kmp("ABABABA", "ABA", lps)
    assert posicoes == [0, 2, 4]
    assert pre == 2
    assert busca == 7


def test_kmp_padrao_vazio_rejeitado():
    with pytest.raises(ValueError):
        construir_tabela("")


def test_kmp_prefixos_e_sufixos_repetidos():
    lps, _ = construir_tabela("AABAAB")
    assert kmp("AAABAABAAB", "AABAAB", lps)[0] == [1, 4]


def test_kmp_texto_vazio_e_padrao_maior():
    lps, _ = construir_tabela("ABC")
    assert kmp("", "ABC", lps)[0] == []
    assert kmp("AB", "ABC", lps)[0] == []


def test_kmp_reaproveita_tabela_entre_arquivos():
    lps, _ = construir_tabela("AB")
    assert kmp("AAB", "AB", lps)[0] == [1]
    assert kmp("ABAB", "AB", lps)[0] == [0, 2]   # estado reiniciado


def test_kmp_igual_ao_naive_em_textos_aleatorios():
    random.seed(42)
    for _ in range(500):
        texto = "".join(random.choice("AB") for _ in range(random.randint(0, 30)))
        padrao = "".join(random.choice("AB") for _ in range(random.randint(1, 5)))
        lps, _ = construir_tabela(padrao)
        assert kmp(texto, padrao, lps)[0] == naive(texto, padrao)[0]