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

# ----- Links simbólicos e submódulos (reconhecidos pelo modo do Git) -----

def _saida_git(pasta, *args):
    return subprocess.run(
        ["git", *args], cwd=pasta, check=True, capture_output=True
    ).stdout.decode().strip()


def test_link_simbolico_e_reconhecido_pelo_modo_do_git(tmp_path):
    repo = _criar_repo(tmp_path, {"real.txt": b"ABA\n"})
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"], cwd=repo, input=b"real.txt",
        check=True, capture_output=True,
    ).stdout.decode().strip()
    # Entrada de link simbólico no índice, mas com um arquivo de texto comum no disco:
    # é o que o Git faz no Windows quando não pode criar links simbólicos.
    _git_local(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},atalho.txt")
    (repo / "atalho.txt").write_text("real.txt", encoding="utf-8")

    ignorados = {}
    lidos = dict(iterar_arquivos(repo, ignorados))
    assert sorted(lidos) == ["real.txt"]
    assert ignorados == {"link simbólico": 1}


def test_submodulo_e_ignorado(tmp_path):
    repo = _criar_repo(tmp_path, {"a.txt": b"x"})
    commit = _saida_git(repo, "rev-parse", "HEAD")
    _git_local(repo, "update-index", "--add", "--cacheinfo", f"160000,{commit},sub")

    ignorados = {}
    assert [rel for rel, _ in iterar_arquivos(repo, ignorados)] == ["a.txt"]
    assert ignorados == {"não é arquivo regular": 1}


# ----- Cadastro malformado -----

@pytest.mark.parametrize("conteudo", [
    b"[1, 2]",
    b'{"a": 1}',
    b'{"a/b": {"url": "u", "commit": "c"}}',
    b'{"a/b": {"url": "u", "commit": "c", "caminho": "../fora"}}',
    b'{"a/b": {"url": "u", "commit": "c", "caminho": "/absoluto"}}',
    b"{ isto nao e json",
    b"\xff\xfe\x00",
])
def test_cadastro_malformado_vira_erro_explicito(tmp_path, conteudo):
    (tmp_path / "cadastro.json").write_bytes(conteudo)
    with pytest.raises(ErroCorpus):
        carregar_cadastro(tmp_path)


# ----- add: fluxo completo, sem Internet (o clone é redirecionado a um repositório local) -----

def _clone_a_partir_de(origem, monkeypatch):
    original = corpus._git

    def com_clone_local(*args, **kwargs):
        if args and args[0] == "clone":
            args = (*args[:-2], str(origem), args[-1])  # troca só a URL do clone
        return original(*args, **kwargs)

    monkeypatch.setattr(corpus, "_git", com_clone_local)


def test_adicionar_repositorio_fluxo_completo(tmp_path, monkeypatch):
    origem = _criar_repo(tmp_path, {"a.py": b"import os\n"})
    commit = _saida_git(origem, "rev-parse", "HEAD")
    _clone_a_partir_de(origem, monkeypatch)
    dados = tmp_path / "dados"

    assert adicionar_repositorio("https://github.com/org/proj", dados) == ("org/proj", commit)

    assert carregar_cadastro(dados) == {
        "org/proj": {
            "url": "https://github.com/org/proj",
            "commit": commit,
            "caminho": "repos/org/proj",
        }
    }
    copia = dados / "repos" / "org" / "proj"
    assert (copia / "a.py").read_text(encoding="utf-8") == "import os\n"
    assert not (dados / "repos" / "org" / "proj.tmp").exists()
    # a cópia local não converte fins de linha, em qualquer sistema
    assert _saida_git(copia, "config", "core.autocrlf") == "false"

    with pytest.raises(ErroCorpus):  # segundo add do mesmo repositório
        adicionar_repositorio("https://github.com/org/proj", dados)


def test_falha_ao_gravar_cadastro_nao_deixa_copia_orfa(tmp_path, monkeypatch):
    origem = _criar_repo(tmp_path, {"a.py": b"x"})
    _clone_a_partir_de(origem, monkeypatch)

    def sem_espaco(*args, **kwargs):
        raise OSError("disco cheio")

    monkeypatch.setattr(corpus, "_salvar_cadastro", sem_espaco)
    dados = tmp_path / "dados"

    with pytest.raises(ErroCorpus):
        adicionar_repositorio("https://github.com/org/proj", dados)

    assert not (dados / "repos" / "org" / "proj").exists()
