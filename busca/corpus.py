import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

DIR_DADOS = Path("data")

_PADRAO_URL = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


class ErroCorpus(Exception):
    """Erro esperado (URL inválida, clone falhou, duplicado...)."""


# ---------- Git ----------

def _git(*args, cwd=None):
    """Roda um comando git e devolve a saída em bytes."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")  # nunca ficar pedindo senha
    try:
        r = subprocess.run(
            ["git", *args], cwd=cwd, env=env, capture_output=True, timeout=300
        )
    except FileNotFoundError:
        raise ErroCorpus("Git não encontrado. Instale o Git e confira o PATH.")
    except subprocess.TimeoutExpired:
        raise ErroCorpus("O comando git demorou demais e foi cancelado.")
    if r.returncode != 0:
        msg = r.stderr.decode("utf-8", errors="replace").strip()
        raise ErroCorpus(f"git {args[0]} falhou: {msg}")
    return r.stdout


def _remover(pasta):
    """rmtree que funciona no Windows (arquivos de .git são somente leitura)."""
    def tornar_gravavel(func, caminho, _info):
        os.chmod(caminho, stat.S_IWRITE)
        func(caminho)
    shutil.rmtree(pasta, onerror=tornar_gravavel)


# ---------- Cadastro ----------

def interpretar_url(url):
    """Retorna ('dono/nome', url_normalizada) ou levanta ErroCorpus."""
    m = _PADRAO_URL.match(url.strip())
    if not m:
        raise ErroCorpus("URL inválida. Use o formato https://github.com/dono/nome")
    dono, nome = m.groups()
    if dono in (".", "..") or nome in (".", ".."):
        raise ErroCorpus("URL inválida.")
    return f"{dono}/{nome}", f"https://github.com/{dono}/{nome}"


def carregar_cadastro(dados=DIR_DADOS):
    arq = Path(dados) / "cadastro.json"
    if not arq.exists():
        return {}
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        # Não sobrescreve: melhor avisar do que perder o cadastro.
        raise ErroCorpus(f"Não consegui ler o cadastro ({arq}): {e}")


def _salvar_cadastro(cadastro, dados):
    arq = Path(dados) / "cadastro.json"
    tmp = arq.with_name("cadastro.json.tmp")
    tmp.write_text(json.dumps(cadastro, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, arq)  # troca atômica


def raiz_do_repo(info, dados=DIR_DADOS):
    return Path(dados) / info["caminho"]


def adicionar_repositorio(url, dados=DIR_DADOS):
    """Clona e cadastra. Retorna (repo_id, commit)."""
    dados = Path(dados)
    repo_id, url_limpa = interpretar_url(url)
    cadastro = carregar_cadastro(dados)

    if repo_id.lower() in {k.lower() for k in cadastro}:
        raise ErroCorpus(f"{repo_id} já está cadastrado.")

    dono, nome = repo_id.split("/")
    destino = dados / "repos" / dono / nome
    temporario = destino.with_name(nome + ".tmp")

    if destino.exists():
        raise ErroCorpus(
            f"A pasta {destino} já existe, mas não está no cadastro. "
            "Apague-a e tente de novo."
        )
    if temporario.exists():
        _remover(temporario)  # sobra de uma tentativa anterior
    temporario.parent.mkdir(parents=True, exist_ok=True)

    try:
        _git("clone", "--depth", "1", "--", url_limpa, str(temporario))
        commit = _git("rev-parse", "HEAD", cwd=temporario).decode().strip()
        temporario.rename(destino)
    except ErroCorpus:
        if temporario.exists():
            _remover(temporario)
        raise
    except OSError as e:
        if temporario.exists():
            _remover(temporario)
        raise ErroCorpus(f"Erro de arquivo ao adicionar {repo_id}: {e}") from e

    cadastro[repo_id] = {
        "url": url_limpa,
        "commit": commit,
        "caminho": destino.relative_to(dados).as_posix(),
    }
    _salvar_cadastro(cadastro, dados)
    return repo_id, commit


# ---------- Leitura dos arquivos ----------

def listar_versionados(raiz_repo):
    """Caminhos relativos (com /) dos arquivos versionados, via git ls-files."""
    saida = _git("ls-files", "-z", cwd=raiz_repo)
    return [os.fsdecode(p) for p in saida.split(b"\0") if p]


def ler_texto(caminho):
    """Retorna (texto, None) se pesquisável, ou (None, motivo) se ignorado."""
    if os.path.islink(caminho):
        return None, "link simbólico"
    if not os.path.isfile(caminho):
        return None, "não é arquivo regular"  # ex.: submódulo vazio
    try:
        with open(caminho, "rb") as f:
            dados = f.read()
    except OSError:
        return None, "falha de leitura"
    if 0 in dados:  # byte nulo: heurística clássica para binário
        return None, "binário"
    try:
        return dados.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "não UTF-8"


def iterar_arquivos(raiz_repo, ignorados):
    """Gera (caminho_relativo, texto) dos arquivos pesquisáveis.

    `ignorados` é um dict {motivo: quantidade} atualizado ao longo da iteração.
    """
    for rel in listar_versionados(raiz_repo):
        if ".git" in rel.split("/"):
            continue  # nunca entrar na pasta .git
        texto, motivo = ler_texto(os.path.join(raiz_repo, rel))
        if motivo is None:
            yield rel, texto
        else:
            ignorados[motivo] = ignorados.get(motivo, 0) + 1