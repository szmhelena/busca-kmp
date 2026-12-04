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

def test_kmp_rejeita_tabela_de_tamanho_incorreto():
    lps, _ = construir_tabela("ABC")
    with pytest.raises(ValueError):
        kmp("ABCABC", "ABCD", lps)


def _texto_e_padrao_aleatorios(alfabeto="AB"):
    texto = "".join(random.choice(alfabeto) for _ in range(random.randint(0, 40)))
    padrao = "".join(random.choice(alfabeto) for _ in range(random.randint(1, 6)))
    return texto, padrao


def test_limites_de_comparacoes_do_kmp():
    # Pré-processamento: no máximo 2(m - 1). Busca: entre n e 2n por arquivo.
    random.seed(1)
    for _ in range(500):
        texto, padrao = _texto_e_padrao_aleatorios()
        lps, pre = construir_tabela(padrao)
        _, busca = kmp(texto, padrao, lps)
        assert pre <= 2 * (len(padrao) - 1)
        assert len(texto) <= busca <= 2 * len(texto)


def test_limites_de_comparacoes_do_ingenuo():
    # Entre n - m + 1 (melhor caso) e (n - m + 1)·m (pior caso).
    random.seed(2)
    for _ in range(500):
        texto, padrao = _texto_e_padrao_aleatorios()
        alinhamentos = max(0, len(texto) - len(padrao) + 1)
        _, comps = naive(texto, padrao)
        assert alinhamentos <= comps <= alinhamentos * len(padrao)


def test_pior_caso_do_ingenuo_e_do_kmp():
    # Texto A^n com padrão A^(m-1)B: o ingênuo faz (n - m + 1)·m; o KMP, no máximo 2n.
    n, m = 50, 5
    texto, padrao = "A" * n, "A" * (m - 1) + "B"
    assert naive(texto, padrao) == ([], (n - m + 1) * m)
    lps, _ = construir_tabela(padrao)
    posicoes, comps = kmp(texto, padrao, lps)
    assert posicoes == []
    assert n <= comps <= 2 * n


def test_tabela_confere_com_definicao_de_prefixo_e_sufixo():
    # lps[i] = maior k < i + 1 tal que o prefixo de tamanho k é sufixo de padrao[:i + 1].
    random.seed(3)
    for _ in range(200):
        _, padrao = _texto_e_padrao_aleatorios("ABC")
        lps, _ = construir_tabela(padrao)
        for i in range(len(padrao)):
            trecho = padrao[:i + 1]
            esperado = max(k for k in range(len(trecho)) if trecho[:k] == trecho[len(trecho) - k:])
            assert lps[i] == esperado


@pytest.mark.parametrize("texto,padrao,esperado", [
    ("a+b a.b a+b", "a+b", [0, 8]),
    ("a+b a.b a+b", "a.b", [4]),
    ("a+b a.b a+b", "+", [1, 9]),
    ("import os import os", "import os", [0, 10]),
    ("import os import os", " ", [6, 9, 16]),
    ("import os import os", " os", [6, 16]),
    ("café! café!", "é!", [3, 9]),
    ("é e\u0301", "é", [0]),
])
def test_padroes_literais_com_espacos_pontuacao_e_unicode(texto, padrao, esperado):
    lps, _ = construir_tabela(padrao)
    assert naive(texto, padrao)[0] == esperado
    assert kmp(texto, padrao, lps)[0] == esperado
