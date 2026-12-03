from experimentos.rodar import configuracao, subconjuntos


def _arquivos(tamanhos):
    return [("r", f"f{i}", "x" * t) for i, t in enumerate(tamanhos)]


def test_subconjuntos_aninhados_e_o_ultimo_e_completo():
    sub = subconjuntos(_arquivos([10, 0, 30, 5, 0, 55]), (0.25, 0.5, 1.0))
    assert len(sub[1.0]) == 6
    assert sub[0.25] == sub[0.5][:len(sub[0.25])]
    assert sub[0.5] == sub[1.0][:len(sub[0.5])]


def test_subconjunto_minimo_tem_um_arquivo():
    assert len(subconjuntos(_arquivos([100]), (0.1,))[0.1]) == 1


def test_configuracao_confere_os_dois_algoritmos():
    linha = configuracao("N", "-", "frequente", "ABA", 1.0, ["ABABABA", "", "AAB"])
    assert linha["ocorrencias"] == 3
    assert (linha["arquivos"], linha["N"], linha["m"]) == (3, 10, 3)
    assert (linha["naive_pre"], linha["kmp_pre"]) == (0, 2)
    assert linha["naive_busca"] == 13   # 11 + 0 + 2
    assert linha["kmp_busca"] == 11     # 7 + 0 + 4