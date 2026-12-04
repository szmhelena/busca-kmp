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
    (repo / "a.txt").write_text("v1\n", encoding="utf-8")
    _git_local(repo, "add", ".")
    _git_local(repo, "commit", "-m", "um")
    primeiro = _git_local(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("v2\n", encoding="utf-8")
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
