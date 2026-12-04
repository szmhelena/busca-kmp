"""Reconstrói o corpus dos experimentos nos commits exatos de corpus.json."""
import json
import re
import sys
from pathlib import Path

from busca.corpus import ErroCorpus, _git, _remover

CONFIG = Path("experimentos/corpus.json")
DESTINO = Path("data_exp")
_HASH = re.compile(r"^[0-9a-f]{40}$")


def _commit_atual(pasta):
    return _git("rev-parse", "HEAD", cwd=pasta).decode().strip()


def reconstruir_repo(repo, destino):
    repo_id, url, commit = repo["id"], repo["url"], repo["commit"]
    if not _HASH.match(commit):
        raise ErroCorpus(f"{repo_id}: use o hash completo (40 caracteres hexadecimais).")
    dono, nome = repo_id.split("/")
    pasta = destino / "repos" / dono / nome

    if pasta.exists():
        if _commit_atual(pasta) == commit:
            return "já existe"
        raise ErroCorpus(f"{pasta} existe em outro commit. Apague a pasta e rode de novo.")

    tmp = pasta.with_name(nome + ".tmp")
    if tmp.exists():
        _remover(tmp)
    tmp.mkdir(parents=True)
    try:
        _git("init", "-q", cwd=tmp)
        # Sem conversão de fim de linha: o corpus é idêntico em qualquer sistema.
        _git("config", "core.autocrlf", "false", cwd=tmp)
        _git("remote", "add", "origin", url, cwd=tmp)
        _git("fetch", "-q", "--depth", "1", "origin", commit, cwd=tmp)
        _git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=tmp)
        if _commit_atual(tmp) != commit:
            raise ErroCorpus(f"{repo_id}: o commit obtido não é o pedido.")
        tmp.rename(pasta)
    except (ErroCorpus, OSError):
        if tmp.exists():
            _remover(tmp)
        raise
    return "reconstruído"


def main():
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"Erro ao ler {CONFIG}: {e}", file=sys.stderr)
        return 1
    falhou = False
    for repo in config["repos"]:
        try:
            print(f"{repo['id']}: {reconstruir_repo(repo, DESTINO)}")
        except ErroCorpus as e:
            print(f"Erro em {repo['id']}: {e}", file=sys.stderr)
            falhou = True
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())