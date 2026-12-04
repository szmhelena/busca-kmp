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


# ----- Regressões: segurança e integridade do corpus -----

@pytest.mark.parametrize("falhar", [False, True])
def test_clone_preserva_repo_com_sufixo_tmp(tmp_path, monkeypatch, falhar):
    origem = _criar_repo(tmp_path, {"a.txt": b"original"})
    _clone_a_partir_de(origem, monkeypatch)
    dados = tmp_path / "dados"
    adicionar_repositorio("https://github.com/org/demo.tmp", dados)
    anterior = carregar_cadastro(dados)
    antigo = dados / "repos" / "org" / "demo.tmp"

    if falhar:
        def clone_que_falha(*args, **kwargs):
            Path(args[-1]).mkdir()
            raise ErroCorpus("falha simulada")
        monkeypatch.setattr(corpus, "_git", clone_que_falha)
        with pytest.raises(ErroCorpus):
            adicionar_repositorio("https://github.com/org/demo", dados)
        assert carregar_cadastro(dados) == anterior
        esperados = {"demo.tmp"}
    else:
        adicionar_repositorio("https://github.com/org/demo", dados)
        assert carregar_cadastro(dados)["org/demo.tmp"] == anterior["org/demo.tmp"]
        assert "org/demo" in carregar_cadastro(dados)
        esperados = {"demo.tmp", "demo"}

    assert (antigo / "a.txt").read_bytes() == b"original"
    assert {p.name for p in antigo.parent.iterdir()} == esperados


def test_link_em_diretorio_intermediario(tmp_path):
    repo = _criar_repo(tmp_path, {"pasta/a.txt": b"interno"})
    externo = tmp_path / "externo"
    externo.mkdir()
    (externo / "a.txt").write_bytes(b"externo")
    (repo / "pasta/a.txt").unlink()
    (repo / "pasta").rmdir()
    try:
        (repo / "pasta").symlink_to(externo, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("sem permissão para criar links simbólicos")

    ignorados = {}
    assert list(iterar_arquivos(repo, ignorados)) == []
    assert ignorados == {"link simbólico": 1}


def test_raiz_por_link_simbolico_rejeitada(tmp_path):
    repo = _criar_repo(tmp_path, {"a.txt": b"interno"})
    link = tmp_path / "atalho"
    try:
        link.symlink_to(repo, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("sem permissão para criar links simbólicos")
    with pytest.raises(ErroCorpus, match="Raiz do repositório inválida"):
        list(iterar_arquivos(link, {}))


def test_binario_declarado_sem_byte_nulo(tmp_path):
    repo = _criar_repo(tmp_path, {
        ".gitattributes": b"*.dat binary\n",
        "a.dat": b"ABC",
        "a.txt": b"ABC",
    })
    ignorados = {}
    assert dict(iterar_arquivos(repo, ignorados)) == {
        ".gitattributes": "*.dat binary\n", "a.txt": "ABC",
    }
    assert ignorados == {"binário": 1}


def test_clone_rejeita_pasta_pai_simbolica(tmp_path, monkeypatch):
    dados = tmp_path / "dados"
    repos = dados / "repos"
    repos.mkdir(parents=True)
    externo = tmp_path / "externo"
    externo.mkdir()
    try:
        (repos / "org").symlink_to(externo, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("sem permissão para criar links simbólicos")
    chamadas = []
    monkeypatch.setattr(corpus, "_git", lambda *a, **k: chamadas.append(a))
    with pytest.raises(ErroCorpus, match="Raiz do repositório inválida"):
        adicionar_repositorio("https://github.com/org/demo", dados)
    assert chamadas == []
    assert list(externo.iterdir()) == []


# ----- Etapa 2: integridade do cadastro e falhas de E/S -----

@pytest.mark.parametrize("conteudo", [
    b'{"a/b":{"url":"u","commit":"c","caminho":"C:fora"}}',
    b'{"a/b":{"url":"u","commit":"c","caminho":"repos/a/outro"}}',
    b'{"../b":{"url":"u","commit":"c","caminho":"repos/../b"}}',
    b'{"a/b":{"url":"","commit":"c","caminho":"repos/a/b"}}',
    b'{"a/b":{"url":"u","commit":" ","caminho":"repos/a/b"}}',
    b'{"a/b":{"url":"u","commit":"c","caminho":"repos/a/b"},'
    b'"A/B":{"url":"u","commit":"c","caminho":"repos/A/B"}}',
    b'{"a/b":{},"a/b":{"url":"u","commit":"c","caminho":"repos/a/b"}}',
])
def test_cadastro_rejeita_entradas_inseguras_sem_sobrescrever(tmp_path, conteudo):
    arq = tmp_path / "cadastro.json"
    arq.write_bytes(conteudo)
    with pytest.raises(ErroCorpus):
        carregar_cadastro(tmp_path)
    assert arq.read_bytes() == conteudo


@pytest.mark.parametrize("alvo_existe", [True, False])
def test_cadastro_nao_segue_link_simbolico(tmp_path, alvo_existe):
    alvo = tmp_path / "externo.json"
    if alvo_existe:
        alvo.write_text("{}", encoding="utf-8")
    arq = tmp_path / "cadastro.json"
    try:
        arq.symlink_to(alvo)
    except (OSError, NotImplementedError):
        pytest.skip("sem permissão para criar links simbólicos")
    with pytest.raises(ErroCorpus, match="arquivo regular sem links"):
        carregar_cadastro(tmp_path)
    assert arq.is_symlink()
    assert alvo.exists() == alvo_existe


def test_cadastro_diretorio_nao_e_interpretado_como_vazio(tmp_path):
    (tmp_path / "cadastro.json").mkdir()
    with pytest.raises(ErroCorpus):
        carregar_cadastro(tmp_path)


@pytest.mark.parametrize("operacao", ["fsync", "replace"])
def test_falha_real_na_gravacao_preserva_cadastro_e_permite_retry(tmp_path, monkeypatch, operacao):
    origem = _criar_repo(tmp_path, {"a.txt": b"original"})
    _clone_a_partir_de(origem, monkeypatch)
    dados = tmp_path / "dados"
    adicionar_repositorio("https://github.com/org/antigo", dados)
    arq = dados / "cadastro.json"
    anterior = arq.read_bytes()
    legado = dados / "cadastro.json.tmp"
    legado.write_bytes(b"arquivo alheio")

    def falhar(*args, **kwargs):
        raise OSError("disco cheio simulado")

    with monkeypatch.context() as m:
        m.setattr(corpus.os, operacao, falhar)
        with pytest.raises(ErroCorpus, match="disco cheio simulado"):
            adicionar_repositorio("https://github.com/org/novo", dados)
    assert arq.read_bytes() == anterior
    assert legado.read_bytes() == b"arquivo alheio"
    assert not list(dados.glob(".cadastro-*.tmp"))
    assert not (dados / "repos/org/novo").exists()
    assert (dados / "repos/org/antigo/a.txt").read_bytes() == b"original"
    adicionar_repositorio("https://github.com/org/novo", dados)
    assert set(carregar_cadastro(dados)) == {"org/antigo", "org/novo"}


def test_gravacao_sucesso_nao_toca_temporario_legado(tmp_path):
    legado = tmp_path / "cadastro.json.tmp"
    legado.write_bytes(b"preservar")
    corpus._salvar_cadastro({}, tmp_path)
    assert carregar_cadastro(tmp_path) == {}
    assert legado.read_bytes() == b"preservar"
    assert not list(tmp_path.glob(".cadastro-*.tmp"))


def test_falha_na_limpeza_da_area_apos_clone_desfaz_publicacao(tmp_path, monkeypatch):
    origem = _criar_repo(tmp_path, {"a.txt": b"x"})
    _clone_a_partir_de(origem, monkeypatch)
    dados = tmp_path / "dados"
    adicionar_repositorio("https://github.com/org/antigo", dados)
    anterior = (dados / "cadastro.json").read_bytes()
    remover_original = corpus._remover

    def remover(pasta):
        if pasta.name.startswith(".clone-"):
            raise PermissionError("limpeza bloqueada")
        remover_original(pasta)

    monkeypatch.setattr(corpus, "_remover", remover)
    with pytest.raises(ErroCorpus, match="limpeza bloqueada"):
        adicionar_repositorio("https://github.com/org/novo", dados)
    assert (dados / "cadastro.json").read_bytes() == anterior
    assert not (dados / "repos/org/novo").exists()
    assert (dados / "repos/org/antigo/a.txt").read_bytes() == b"x"


def test_falha_dupla_informa_erro_original_e_falha_de_limpeza(tmp_path, monkeypatch):
    def clone_falha(*args, **kwargs):
        raise ErroCorpus("clone falhou")

    def remover_falha(pasta):
        raise PermissionError("limpeza bloqueada")

    monkeypatch.setattr(corpus, "_git", clone_falha)
    monkeypatch.setattr(corpus, "_remover", remover_falha)
    with pytest.raises(ErroCorpus, match="clone falhou.*limpeza bloqueada"):
        adicionar_repositorio("https://github.com/org/novo", tmp_path)
    assert not (tmp_path / "cadastro.json").exists()


def test_rollback_bloqueado_informa_ambos_os_erros(tmp_path, monkeypatch):
    origem = _criar_repo(tmp_path, {"a.txt": b"x"})
    _clone_a_partir_de(origem, monkeypatch)
    dados = tmp_path / "dados"
    adicionar_repositorio("https://github.com/org/antigo", dados)
    anterior = (dados / "cadastro.json").read_bytes()
    remover_original = corpus._remover

    def salvar_falha(*args):
        raise OSError("disco cheio")

    def remover(pasta):
        if pasta.name == "novo":
            raise PermissionError("remoção bloqueada")
        remover_original(pasta)

    monkeypatch.setattr(corpus, "_salvar_cadastro", salvar_falha)
    monkeypatch.setattr(corpus, "_remover", remover)
    with pytest.raises(ErroCorpus, match="disco cheio.*remoção bloqueada"):
        adicionar_repositorio("https://github.com/org/novo", dados)
    assert (dados / "cadastro.json").read_bytes() == anterior
    assert (dados / "repos/org/antigo/a.txt").read_bytes() == b"x"
    # O sistema impediu a remoção: a mensagem deve avisar sobre a pasta residual.
    assert (dados / "repos/org/novo").exists()


def test_git_oserror_vira_erro_corpus(monkeypatch):
    def falhar(*args, **kwargs):
        raise PermissionError("execução negada")
    monkeypatch.setattr(corpus.subprocess, "run", falhar)
    with pytest.raises(ErroCorpus, match="execução negada"):
        corpus._git("status")


def test_falha_leitura_arquivo_e_contabilizada(tmp_path, monkeypatch):
    repo = _criar_repo(tmp_path, {"a.txt": b"x", "b.txt": b"y"})
    abrir_original = open

    def abrir(caminho, *args, **kwargs):
        if Path(caminho).name == "a.txt":
            raise PermissionError("leitura negada")
        return abrir_original(caminho, *args, **kwargs)

    monkeypatch.setattr(corpus, "open", abrir, raising=False)
    ignorados = {}
    assert dict(iterar_arquivos(repo, ignorados)) == {"b.txt": "y"}
    assert ignorados == {"falha de leitura": 1}
