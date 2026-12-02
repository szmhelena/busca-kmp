import json
import os
import subprocess
from pathlib import Path

import pytest

from busca import corpus
from busca.corpus import (
    ErroCorpus,
    adicionar_repositorio,
    carregar_cadastro,
    interpretar_url,
    iterar_arquivos,
    ler_texto,
    listar_versionados,
)


def _git_local(pasta, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t.t", *args],
        cwd=pasta, check=True, capture_output=True,
    )


def _criar_repo(base, arquivos):
    repo = base / "repo"
    repo.mkdir()
    _git_local(repo, "init")
    for nome, conteudo in arquivos.items():
        caminho = repo / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(conteudo)
    _git_local(repo, "add", ".")
    _git_local(repo, "commit", "-m", "inicial")
    return repo


# ----- URL -----

def test_interpretar_url_valida():
    esperado = ("pallets/flask", "https://github.com/pallets/flask")
    assert interpretar_url("https://github.com/pallets/flask") == esperado
    assert interpretar_url("https://github.com/pallets/flask/") == esperado
    assert interpretar_url("https://github.com/psf/requests.git")[0] == "psf/requests"


@pytest.mark.parametrize("url", [
    "https://gitlab.com/a/b",
    "https://github.com/a",
    "http://github.com/a/b",
    "https://github.com/../x",
    "--upload-pack=x",
    "",
])
def test_interpretar_url_invalida(url):
    with pytest.raises(ErroCorpus):
        interpretar_url(url)


# ----- Cadastro -----

def test_repositorio_duplicado_nao_altera_cadastro(tmp_path, monkeypatch):
    original = {"pallets/flask": {"url": "u", "commit": "abc", "caminho": "repos/pallets/flask"}}
    (tmp_path / "cadastro.json").write_text(json.dumps(original), encoding="utf-8")
    chamadas = []
    monkeypatch.setattr(corpus, "_git", lambda *a, **k: chamadas.append(a))

    with pytest.raises(ErroCorpus):
        adicionar_repositorio("https://github.com/Pallets/Flask", tmp_path)

    assert chamadas == []                      # nem tentou clonar
    assert carregar_cadastro(tmp_path) == original


def test_falha_de_clone_preserva_cadastro(tmp_path, monkeypatch):
    original = {"a/b": {"url": "u", "commit": "123", "caminho": "repos/a/b"}}
    (tmp_path / "cadastro.json").write_text(json.dumps(original), encoding="utf-8")

    def clone_que_falha(*args, **kwargs):
        Path(args[-1]).mkdir(parents=True)     # simula pasta parcial deixada pelo clone
        raise ErroCorpus("falhou")

    monkeypatch.setattr(corpus, "_git", clone_que_falha)

    with pytest.raises(ErroCorpus):
        adicionar_repositorio("https://github.com/x/y", tmp_path)

    assert carregar_cadastro(tmp_path) == original
    assert not (tmp_path / "repos" / "x" / "y.tmp").exists()


def test_cadastro_inexistente_e_vazio(tmp_path):
    assert carregar_cadastro(tmp_path) == {}


# ----- Arquivos -----

def test_listar_versionados_ignora_nao_versionados(tmp_path):
    repo = _criar_repo(tmp_path, {"a.txt": b"oi", "pasta/b.py": b"x"})
    (repo / "solto.txt").write_text("nao versionado")
    assert sorted(listar_versionados(repo)) == ["a.txt", "pasta/b.py"]


def test_iterar_arquivos_e_contagem_de_ignorados(tmp_path):
    repo = _criar_repo(tmp_path, {
        "ação.txt": "olá, café\n".encode("utf-8"),
        "pasta/b.py": b"import os\n",
        "bin.dat": b"\x00\x01\x02",
        "latin.txt": "café".encode("latin-1"),
        "vazio.txt": b"",
    })
    ignorados = {}
    lidos = {rel: texto for rel, texto in iterar_arquivos(repo, ignorados)}

    assert sorted(lidos) == ["ação.txt", "pasta/b.py", "vazio.txt"]
    assert lidos["ação.txt"] == "olá, café\n"
    assert lidos["vazio.txt"] == ""
    assert ignorados == {"binário": 1, "não UTF-8": 1}


def test_ler_texto_link_simbolico(tmp_path):
    alvo = tmp_path / "a.txt"
    alvo.write_text("oi", encoding="utf-8")
    link = tmp_path / "link.txt"
    try:
        os.symlink(alvo, link)
    except (OSError, NotImplementedError):
        pytest.skip("sem permissão para criar links simbólicos neste sistema")
    assert ler_texto(link) == (None, "link simbólico")


def test_ler_texto_arquivo_inexistente(tmp_path):
    assert ler_texto(tmp_path / "nao_existe.txt")[0] is None