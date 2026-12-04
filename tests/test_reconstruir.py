import subprocess

import pytest

from busca.corpus import ErroCorpus
from experimentos.reconstruir_corpus import reconstruir_repo


def _versao_do_git():
    saida = subprocess.run(["git", "--version"], capture_output=True).stdout.decode()
    numeros = [int(p) for p in saida.split()[2].split(".")[:2] if p.isdigit()]
    return tuple(numeros)


# Buscar um commit pelo hash num repositório local exige o protocolo v2 (Git >= 2.26).
# No GitHub, isso funciona em qualquer versão.
sem_protocolo_v2 = _versao_do_git() < (2, 26)


def _git_local(pasta, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t.t", *args],
        cwd=pasta, check=True, capture_output=True,
    ).stdout.decode().strip()


def _repo_com_dois_commits(base):
    repo = base / "origem"
    repo.mkdir()
    _git_local(repo, "init")
    _git_local(repo, "config", "core.autocrlf", "false")
    (repo / "a.txt").write_bytes(b"v1\n")
    _git_local(repo, "add", ".")
    _git_local(repo, "commit", "-m", "um")
    primeiro = _git_local(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_bytes(b"v2\n")
    _git_local(repo, "commit", "-am", "dois")
    return repo, primeiro


def test_reconstruir_no_commit_exato(tmp_path):
    if sem_protocolo_v2:
        pytest.skip("Git anterior a 2.26")
    origem, primeiro = _repo_com_dois_commits(tmp_path)
    destino = tmp_path / "exp"
    repo = {"id": "org/proj", "url": str(origem), "commit": primeiro}

    assert reconstruir_repo(repo, destino) == "reconstruído"

    pasta = destino / "repos" / "org" / "proj"
    assert (pasta / "a.txt").read_text(encoding="utf-8") == "v1\n"   # o commit antigo, e não o mais recente
    assert _git_local(pasta, "rev-parse", "HEAD") == primeiro
    assert reconstruir_repo(repo, destino) == "já existe"


def test_reconstruir_rejeita_hash_que_nao_e_completo(tmp_path):
    with pytest.raises(ErroCorpus):
        reconstruir_repo({"id": "a/b", "url": "x", "commit": "abc123"}, tmp_path)


def test_reconstruir_commit_inexistente_nao_deixa_lixo(tmp_path):
    if sem_protocolo_v2:
        pytest.skip("Git anterior a 2.26")
    origem, _ = _repo_com_dois_commits(tmp_path)
    destino = tmp_path / "exp"

    with pytest.raises(ErroCorpus):
        reconstruir_repo({"id": "org/proj", "url": str(origem), "commit": "0" * 40}, destino)

    assert not (destino / "repos" / "org" / "proj").exists()
    assert not (destino / "repos" / "org" / "proj.tmp").exists()


@pytest.mark.parametrize("falhar", [False, True])
def test_reconstrucao_preserva_repo_com_sufixo_tmp(tmp_path, falhar):
    if sem_protocolo_v2:
        pytest.skip("Git anterior a 2.26")
    origem, primeiro = _repo_com_dois_commits(tmp_path)
    destino = tmp_path / "exp"
    antigo = {"id": "org/demo.tmp", "url": str(origem), "commit": primeiro}
    reconstruir_repo(antigo, destino)
    pasta_antiga = destino / "repos" / "org" / "demo.tmp"
    novo = {"id": "org/demo", "url": str(origem),
            "commit": "0" * 40 if falhar else primeiro}
    if falhar:
        with pytest.raises(ErroCorpus):
            reconstruir_repo(novo, destino)
        esperados = {"demo.tmp"}
    else:
        assert reconstruir_repo(novo, destino) == "reconstruído"
        esperados = {"demo.tmp", "demo"}
    assert _git_local(pasta_antiga, "rev-parse", "HEAD") == primeiro
    assert (pasta_antiga / "a.txt").read_text(encoding="utf-8") == "v1\n"
    assert {p.name for p in pasta_antiga.parent.iterdir()} == esperados


# ----- Etapa 2: falhas de E/S e configuração inválida -----

@pytest.mark.parametrize("conteudo", [b"\xff\xfe", b"[]", b"{}", b'{"repos": 1}'])
def test_main_config_invalida_sem_traceback(tmp_path, monkeypatch, capsys, conteudo):
    from experimentos import reconstruir_corpus as mod
    config = tmp_path / "corpus.json"
    config.write_bytes(conteudo)
    monkeypatch.setattr(mod, "CONFIG", config)
    assert mod.main() == 1
    assert "Erro ao ler" in capsys.readouterr().err


@pytest.mark.parametrize("repo", [None, {}, {"id": "../fora", "url": "x", "commit": "0" * 40}])
def test_reconstruir_rejeita_entrada_invalida(tmp_path, repo):
    with pytest.raises(ErroCorpus):
        reconstruir_repo(repo, tmp_path)
    assert not list(tmp_path.iterdir())


def test_main_continua_apos_entrada_invalida_e_oserror(tmp_path, monkeypatch, capsys):
    import json
    from experimentos import reconstruir_corpus as mod
    config = tmp_path / "corpus.json"
    config.write_text(json.dumps({"repos": [None, {"id": "org/a"}, {"id": "org/b"}]}), encoding="utf-8")
    monkeypatch.setattr(mod, "CONFIG", config)
    chamadas = []

    def reconstruir(repo, destino):
        if repo is None:
            raise ErroCorpus("entrada inválida")
        chamadas.append(repo["id"])
        if repo["id"] == "org/a":
            raise PermissionError("permissão negada")
        return "reconstruído"

    monkeypatch.setattr(mod, "reconstruir_repo", reconstruir)
    assert mod.main() == 1
    saida = capsys.readouterr()
    assert chamadas == ["org/a", "org/b"]
    assert "entrada inválida" in saida.err
    assert "permissão negada" in saida.err
    assert "org/b: reconstruído" in saida.out


def test_reconstruir_falha_ao_criar_pasta_vira_erro_corpus(tmp_path, monkeypatch):
    from experimentos import reconstruir_corpus as mod
    from pathlib import Path
    original = Path.mkdir

    def mkdir(pasta, *args, **kwargs):
        if pasta.name == "org":
            raise PermissionError("criação negada")
        return original(pasta, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", mkdir)
    with pytest.raises(ErroCorpus, match="criação negada"):
        mod.reconstruir_repo({"id": "org/proj", "url": "x", "commit": "0" * 40}, tmp_path)


def test_falha_limpeza_apos_reconstrucao_desfaz_publicacao(tmp_path, monkeypatch):
    if sem_protocolo_v2:
        pytest.skip("Git anterior a 2.26")
    from busca import corpus
    origem, primeiro = _repo_com_dois_commits(tmp_path)
    destino = tmp_path / "exp"
    reconstruir_repo({"id": "org/antigo", "url": str(origem), "commit": primeiro}, destino)
    remover_original = corpus._remover

    def remover(pasta):
        if pasta.name.startswith(".reconstrucao-"):
            raise PermissionError("limpeza bloqueada")
        remover_original(pasta)

    monkeypatch.setattr(corpus, "_remover", remover)
    with pytest.raises(ErroCorpus, match="limpeza bloqueada"):
        reconstruir_repo({"id": "org/novo", "url": str(origem), "commit": primeiro}, destino)
    assert not (destino / "repos/org/novo").exists()
    assert (destino / "repos/org/antigo/a.txt").read_text(encoding="utf-8") == "v1\n"


@pytest.mark.parametrize("alteracao", ["edicao", "staged", "remocao", "flag", "crlf"])
def test_checkout_modificado_rejeitado_pelos_dois_scripts(tmp_path, alteracao):
    from experimentos.rodar import carregar_corpus
    if sem_protocolo_v2:
        pytest.skip("Git anterior a 2.26")
    origem, primeiro = _repo_com_dois_commits(tmp_path)
    destino = tmp_path / "exp"
    repo = {"id": "org/proj", "url": str(origem), "commit": primeiro}
    reconstruir_repo(repo, destino)
    pasta = destino / "repos/org/proj"
    assert carregar_corpus({"repos": [repo]}, destino)[0] == [("org/proj", "a.txt", "v1\n")]
    if alteracao == "remocao":
        (pasta / "a.txt").unlink()
    elif alteracao == "flag":
        _git_local(pasta, "update-index", "--assume-unchanged", "a.txt")
        (pasta / "a.txt").write_bytes(b"mudou")
    elif alteracao == "crlf":
        _git_local(pasta, "config", "core.autocrlf", "true")
        (pasta / "a.txt").write_bytes(b"v1\r\n")
    else:
        (pasta / "a.txt").write_bytes(b"mudou")
        if alteracao == "staged":
            _git_local(pasta, "add", "a.txt")
    assert _git_local(pasta, "rev-parse", "HEAD") == primeiro
    with pytest.raises(ErroCorpus):
        reconstruir_repo(repo, destino)
    with pytest.raises(ErroCorpus):
        carregar_corpus({"repos": [repo]}, destino)
    assert pasta.is_dir()  # nunca apaga as alterações do usuário


def test_pasta_que_usa_git_ancestral_e_rejeitada(tmp_path):
    from busca.corpus import iterar_arquivos
    from experimentos.rodar import carregar_corpus
    pasta = tmp_path / "repos/org/proj"
    pasta.mkdir(parents=True)
    (pasta / "a.txt").write_bytes(b"A")
    _git_local(tmp_path, "init")
    _git_local(tmp_path, "add", ".")
    _git_local(tmp_path, "commit", "-m", "inicial")
    commit = _git_local(tmp_path, "rev-parse", "HEAD")
    repo = {"id": "org/proj", "url": "x", "commit": commit}
    with pytest.raises(ErroCorpus, match="não é a raiz"):
        list(iterar_arquivos(pasta, {}))
    with pytest.raises(ErroCorpus, match="não é a raiz"):
        reconstruir_repo(repo, tmp_path)
    with pytest.raises(ErroCorpus, match="não é a raiz"):
        carregar_corpus({"repos": [repo]}, tmp_path)
