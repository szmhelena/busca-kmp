import json
import subprocess

import pytest

from busca.algoritmos import construir_tabela, kmp
from busca.cli import main
from busca.consulta import executar_busca


def _git_local(pasta, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t.t", *args],
        cwd=pasta, check=True, capture_output=True,
    )


def _montar(base, repos, ausentes=()):
    """Cria dados/ com clones locais e cadastro.json. repos: {'dono/nome': {arquivo: bytes}}."""
    cadastro = {}
    for repo_id, arquivos in repos.items():
        dono, nome = repo_id.split("/")
        raiz = base / "repos" / dono / nome
        raiz.mkdir(parents=True)
        _git_local(raiz, "init")
        for rel, conteudo in arquivos.items():
            caminho = raiz / rel
            caminho.parent.mkdir(parents=True, exist_ok=True)
            caminho.write_bytes(conteudo)
        _git_local(raiz, "add", ".")
        _git_local(raiz, "commit", "-m", "inicial")
        cadastro[repo_id] = {
            "url": f"https://github.com/{repo_id}",
            "commit": "abc1234567",
            "caminho": f"repos/{dono}/{nome}",
        }
    for repo_id in ausentes:
        dono, nome = repo_id.split("/")
        cadastro[repo_id] = {
            "url": f"https://github.com/{repo_id}",
            "commit": "0000000000",
            "caminho": f"repos/{dono}/{nome}",
        }
    (base / "cadastro.json").write_text(json.dumps(cadastro), encoding="utf-8")
    return base


REPOS = {
    "org/a": {
        "x.txt": b"ABABABA\nAAB\n",
        "y/z.txt": "só ABA café ABA\n".encode("utf-8"),
    },
    "org/b": {"w.txt": b"nada aqui\n", "v.txt": b"ABA"},
    "org/c": {"vazio.txt": b""},
}


def _chaves(res):
    return [(o.repo, o.caminho, o.posicao, o.linha, o.coluna, o.conteudo) for o in res.ocorrencias]


# ----- núcleo da consulta -----

def test_exemplo_do_enunciado(tmp_path):
    dados = _montar(tmp_path, {"org/demo": {"exemplo.txt": b"ABABABA\n"}})
    res = executar_busca("ABA", "kmp", dados)
    assert [(o.linha, o.coluna, o.conteudo) for o in res.ocorrencias] == [
        (1, 1, "ABABABA"), (1, 3, "ABABABA"), (1, 5, "ABABABA"),
    ]
    assert res.por_arquivo == {("org/demo", "exemplo.txt"): 3}
    assert res.por_repo == {"org/demo": 3}
    assert res.total == 3
    assert res.arquivos_pesquisados == 1


@pytest.mark.parametrize("padrao", ["ABA", "A", "AB", "ZZZ", "café"])
def test_naive_e_kmp_produzem_o_mesmo_conjunto(tmp_path, padrao):
    dados = _montar(tmp_path, REPOS)
    r_naive = executar_busca(padrao, "naive", dados)
    r_kmp = executar_busca(padrao, "kmp", dados)
    assert _chaves(r_naive) == _chaves(r_kmp)
    assert r_naive.por_repo == r_kmp.por_repo
    assert r_naive.por_arquivo == r_kmp.por_arquivo


def test_repositorio_sem_ocorrencias_aparece_com_zero(tmp_path):
    dados = _montar(tmp_path, REPOS)
    res = executar_busca("ZZZ", "kmp", dados)
    assert res.por_repo == {"org/a": 0, "org/b": 0, "org/c": 0}
    assert res.por_arquivo == {}
    assert res.total == 0


def test_ocorrencia_nao_atravessa_fronteira_de_arquivos(tmp_path):
    dados = _montar(tmp_path, {"org/a": {"a.txt": b"AB", "b.txt": b"A"}})
    assert executar_busca("ABA", "kmp", dados).total == 0
    assert executar_busca("ABA", "naive", dados).total == 0


def test_ignorados_sao_contabilizados(tmp_path):
    dados = _montar(tmp_path, {"org/a": {
        "t.txt": b"ABA\n",
        "bin.dat": b"AB\x00A",
        "latin.txt": "ABA café".encode("latin-1"),
    }})
    res = executar_busca("ABA", "kmp", dados)
    assert res.arquivos_pesquisados == 1
    assert res.ignorados == {"binário": 1, "não UTF-8": 1}
    assert res.total == 1


def test_tabela_do_kmp_e_construida_uma_unica_vez(tmp_path):
    textos = {"org/a": {"1.txt": b"ABABA", "2.txt": b"ABA ABA"}, "org/b": {"3.txt": b"XABAX"}}
    dados = _montar(tmp_path, textos)
    lps, pre = construir_tabela("ABA")

    res = executar_busca("ABA", "kmp", dados)
    assert res.comparacoes_pre == pre
    esperado = sum(kmp(t, "ABA", lps)[1] for t in ("ABABA", "ABA ABA", "XABAX"))
    assert res.comparacoes_busca == esperado

    assert executar_busca("ABA", "naive", dados).comparacoes_pre == 0


@pytest.mark.parametrize("padrao", ["", "A\nB", "A\rB"])
def test_padrao_invalido_e_rejeitado(tmp_path, padrao):
    dados = _montar(tmp_path, {"org/a": {"x.txt": b"A"}})
    with pytest.raises(ValueError):
        executar_busca(padrao, "kmp", dados)


def test_algoritmo_desconhecido(tmp_path):
    dados = _montar(tmp_path, {"org/a": {"x.txt": b"A"}})
    with pytest.raises(ValueError):
        executar_busca("A", "boyer-moore", dados)


def test_pasta_ausente_vira_falha_sem_derrubar_a_busca(tmp_path):
    dados = _montar(tmp_path, {"org/a": {"x.txt": b"ABA"}}, ausentes=("org/sumiu",))
    res = executar_busca("ABA", "kmp", dados)
    assert "org/sumiu" in res.falhas
    assert res.por_repo == {"org/a": 1, "org/sumiu": 0}


# ----- CLI -----

def test_cli_search_imprime_ocorrencias_e_totais(tmp_path, capsys):
    dados = _montar(tmp_path, {"org/demo": {"exemplo.txt": b"ABABABA\n"}})
    codigo = main(["search", "ABA", "--algorithm", "kmp", "--dados", str(dados)])
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "org/demo:exemplo.txt:1:1: ABABABA" in saida
    assert "org/demo:exemplo.txt:1:3: ABABABA" in saida
    assert "org/demo:exemplo.txt:1:5: ABABABA" in saida
    assert "Total org/demo:exemplo.txt: 3" in saida
    assert "Total org/demo: 3" in saida
    assert "Total geral: 3" in saida
    assert "Arquivos pesquisados: 1" in saida


def test_cli_resumo_nao_lista_ocorrencias(tmp_path, capsys):
    dados = _montar(tmp_path, {"org/demo": {"exemplo.txt": b"ABABABA\n"}})
    main(["search", "ABA", "--resumo", "--dados", str(dados)])
    saida = capsys.readouterr().out
    assert "1:1: ABABABA" not in saida
    assert "Total geral: 3" in saida


def test_cli_padrao_vazio(tmp_path, capsys):
    assert main(["search", "", "--dados", str(tmp_path)]) == 1
    assert "vazio" in capsys.readouterr().err


def test_cli_add_url_invalida(tmp_path, capsys):
    assert main(["add", "https://exemplo.com/x", "--dados", str(tmp_path)]) == 1
    assert "URL inválida" in capsys.readouterr().err


def test_cli_list_vazio(tmp_path, capsys):
    assert main(["list", "--dados", str(tmp_path)]) == 0
    assert "Nenhum repositório cadastrado" in capsys.readouterr().out


def test_cli_search_sem_repositorios(tmp_path, capsys):
    assert main(["search", "A", "--dados", str(tmp_path)]) == 1