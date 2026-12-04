"""Reconstrói o corpus dos experimentos nos commits exatos de corpus.json."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from busca.corpus import (
    ErroCorpus, _git, _verificar_raiz, _partes_repo_id,
    _verificar_repositorio, _verificar_caminho,
    _area_temporaria, _desfazer_publicacao, _objeto_sem_duplicatas,
)

CONFIG = Path("experimentos/corpus.json")
DESTINO = Path("data_exp")
_HASH = re.compile(r"^[0-9a-f]{40}$")


def _commit_atual(pasta):
    return _git("rev-parse", "HEAD", cwd=pasta).decode().strip()


def validar_entrada(repo):
    """Validação comum à reconstrução e à execução experimental."""
    if not isinstance(repo, dict) or not all(
        isinstance(repo.get(c), str) and repo[c].strip() and "\0" not in repo[c]
        for c in ("id", "url", "commit")
    ):
        raise ErroCorpus("Entrada inválida na configuração: esperava id, url e commit.")
    repo_id, url, commit = repo["id"], repo["url"], repo["commit"]
    if not _HASH.fullmatch(commit):
        raise ErroCorpus(f"{repo_id}: use o hash completo (40 caracteres hexadecimais).")
    return _partes_repo_id(repo_id)


def validar_config(config):
    """Valida a estrutura global e impede repos duplicados (inclusive por caixa)."""
    if not isinstance(config, dict) or not isinstance(config.get("repos"), list):
        raise ErroCorpus("esperava um objeto com a lista 'repos'.")
    if not config["repos"]:
        raise ErroCorpus("a lista 'repos' não pode ser vazia.")
    vistos = set()
    for repo in config["repos"]:
        # Cada entrada é validada antes do uso; na reconstrução, erros individuais
        # não impedem o processamento dos demais repositórios.
        if isinstance(repo, dict) and isinstance(repo.get("id"), str):
            chave = repo["id"].lower()
            if chave in vistos:
                raise ErroCorpus(f"Repositório duplicado na configuração: {repo['id']}.")
            vistos.add(chave)
    return config


def carregar_config(caminho):
    return validar_config(json.loads(Path(caminho).read_text(encoding="utf-8"),
                                     object_pairs_hook=_objeto_sem_duplicatas))


def verificar_checkout(pasta, commit):
    """Confere raiz, commit, estado versionado e bytes dos arquivos regulares.

    O hash do blob inclui o cabeçalho Git. A verificação adicional detecta
    conversões de checkout que podem passar despercebidas no git status.
    Não segue links e não altera a cópia local.
    """
    _verificar_repositorio(pasta)
    atual = _commit_atual(pasta)
    if atual != commit:
        raise ErroCorpus(f"{pasta}: a cópia está no commit {atual}, mas a configuração pede {commit}.")
    if _git("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=none", cwd=pasta):
        raise ErroCorpus(f"{pasta}: há alterações nos arquivos versionados. Preserve suas alterações e reconstrua uma cópia limpa.")
    # Flags que podem esconder modificações do git status ou omitir arquivos.
    flags = _git("ls-files", "-v", "-z", cwd=pasta)
    if any(item[:1] == b"S" or item[:1].islower() for item in flags.split(b"\0") if item):
        raise ErroCorpus(f"{pasta}: índice com skip-worktree ou assume-unchanged; use uma cópia limpa.")
    arvore = _git("ls-tree", "-r", "-z", "HEAD", cwd=pasta)
    for item in arvore.split(b"\0"):
        if not item:
            continue
        meta, rel = item.split(b"\t", 1)
        modo, tipo, oid = meta.split()
        if modo not in (b"100644", b"100755") or tipo != b"blob":
            continue  # links e submódulos não fazem parte da busca
        caminho, motivo = _verificar_caminho(pasta, os.fsdecode(rel))
        if motivo is not None:
            raise ErroCorpus(f"{pasta}: arquivo versionado indisponível {os.fsdecode(rel)!r}: {motivo}.")
        try:
            with caminho.open("rb") as f:
                dados = f.read()
        except OSError as e:
            raise ErroCorpus(f"Não consegui verificar {caminho}: {e}") from e
        h = hashlib.sha1()  # formato de objetos dos commits SHA-1 fixados no corpus
        h.update(f"blob {len(dados)}\0".encode("ascii"))
        h.update(dados)
        if h.hexdigest().encode("ascii") != oid:
            raise ErroCorpus(f"{caminho}: bytes diferentes do commit (alteração local ou conversão de checkout).")


def reconstruir_repo(repo, destino):
    dono, nome = validar_entrada(repo)
    repo_id, url, commit = repo["id"], repo["url"], repo["commit"]
    pasta = Path(destino) / "repos" / dono / nome

    publicado = False
    try:
        if os.path.lexists(pasta):
            verificar_checkout(pasta, commit)
            return "já existe"

        _verificar_raiz(pasta.parent, permitir_ausente=True)
        pasta.parent.mkdir(parents=True, exist_ok=True)
        with _area_temporaria(pasta.parent, ".reconstrucao-") as area:
            tmp = area / "repo"
            tmp.mkdir()
            _git("init", "-q", cwd=tmp)
            # Desativa a conversão automática de fins de linha por core.autocrlf.
            _git("config", "core.autocrlf", "false", cwd=tmp)
            _git("remote", "add", "origin", url, cwd=tmp)
            _git("fetch", "-q", "--depth", "1", "origin", commit, cwd=tmp)
            _git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=tmp)
            verificar_checkout(tmp, commit)
            if os.path.lexists(pasta):
                raise ErroCorpus(f"A pasta {pasta} já existe.")
            tmp.rename(pasta)
            publicado = True
    except (ErroCorpus, OSError, ValueError) as e:
        if publicado:
            _desfazer_publicacao(pasta, e)
        if isinstance(e, ErroCorpus):
            raise
        raise ErroCorpus(f"Erro de arquivo ao reconstruir {repo_id}: {e}") from e
    return "reconstruído"


def main():
    try:
        config = carregar_config(CONFIG)
    except (ErroCorpus, OSError, ValueError, RecursionError) as e:
        print(f"Erro ao ler {CONFIG}: {e}", file=sys.stderr)
        return 1
    falhou = False
    for i, repo in enumerate(config["repos"], 1):
        rotulo = repo.get("id", f"entrada {i}") if isinstance(repo, dict) else f"entrada {i}"
        try:
            print(f"{rotulo}: {reconstruir_repo(repo, DESTINO)}")
        except (ErroCorpus, OSError) as e:
            print(f"Erro em {rotulo}: {e}", file=sys.stderr)
            falhou = True
    return 1 if falhou else 0


if __name__ == "__main__":
    raise SystemExit(main())