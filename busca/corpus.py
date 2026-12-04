import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

DIR_DADOS = Path("data")

_PADRAO_URL = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)

# Modos do Git para entradas que não são arquivos regulares.
_MODO_LINK = "120000"       # link simbólico
_MODO_SUBMODULO = "160000"  # submódulo (gitlink)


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
    if sys.version_info >= (3, 12):
        shutil.rmtree(pasta, onexc=tornar_gravavel)
    else:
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


def _validar_cadastro(cadastro, arq):
    """Garante que o cadastro tem a estrutura esperada, antes de qualquer uso."""
    if not isinstance(cadastro, dict):
        raise ErroCorpus(f"Cadastro inválido ({arq}): esperava um objeto JSON.")
    for repo_id, info in cadastro.items():
        campos_ok = isinstance(info, dict) and all(
            isinstance(info.get(c), str) for c in ("url", "commit", "caminho")
        )
        if not campos_ok:
            raise ErroCorpus(f"Cadastro inválido ({arq}): entrada {repo_id!r} incompleta.")
        caminho = info["caminho"]
        fora_da_pasta = any(
            tipo(caminho).is_absolute() or ".." in tipo(caminho).parts
            for tipo in (PurePosixPath, PureWindowsPath)
        )
        if caminho == "" or fora_da_pasta:
            raise ErroCorpus(f"Cadastro inválido ({arq}): caminho inseguro em {repo_id!r}.")


def carregar_cadastro(dados=DIR_DADOS):
    arq = Path(dados) / "cadastro.json"
    if not arq.exists():
        return {}
    try:
        cadastro = json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:  # ValueError cobre JSON inválido e UTF-8 inválido
        # Não sobrescreve: melhor avisar do que perder o cadastro.
        raise ErroCorpus(f"Não consegui ler o cadastro ({arq}): {e}")
    _validar_cadastro(cadastro, arq)
    return cadastro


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
        # core.autocrlf=false: a cópia local tem exatamente o conteúdo versionado,
        # sem conversão de fim de linha, em qualquer sistema operacional.
        _git("clone", "--depth", "1", "--config", "core.autocrlf=false",
             "--", url_limpa, str(temporario))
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
    try:
        _salvar_cadastro(cadastro, dados)
    except OSError as e:
        _remover(destino)  # não deixa uma cópia órfã, fora do cadastro
        raise ErroCorpus(f"Não consegui gravar o cadastro: {e}") from e
    return repo_id, commit


# ---------- Leitura dos arquivos ----------

def listar_entradas(raiz_repo):
    """Itens versionados como [(modo, caminho_relativo)], via git ls-files -s.

    O modo vem do índice do Git (120000 = link simbólico, 160000 = submódulo,
    100644/100755 = arquivo regular), e não do sistema de arquivos: assim os
    links simbólicos são reconhecidos também onde o sistema não os cria (por
    exemplo, no Windows sem privilégios), em que viram arquivos de texto comuns.
    """
    saida = _git("ls-files", "-s", "-z", cwd=raiz_repo)
    entradas, vistos = [], set()
    for item in saida.split(b"\0"):
        if not item:
            continue
        meta, _, caminho = item.partition(b"\t")
        rel = os.fsdecode(caminho)
        if rel in vistos:  # só acontece com conflitos de merge (vários estágios)
            continue
        vistos.add(rel)
        entradas.append((meta.split(b" ")[0].decode("ascii"), rel))
    return entradas


def listar_versionados(raiz_repo):
    """Caminhos relativos (com /) dos arquivos versionados, via git ls-files."""
    return [rel for _modo, rel in listar_entradas(raiz_repo)]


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


def _contar(ignorados, motivo):
    ignorados[motivo] = ignorados.get(motivo, 0) + 1


def iterar_arquivos(raiz_repo, ignorados):
    """Gera (caminho_relativo, texto) dos arquivos pesquisáveis.

    `ignorados` é um dict {motivo: quantidade} atualizado ao longo da iteração.
    """
    for modo, rel in listar_entradas(raiz_repo):
        if ".git" in rel.split("/"):
            continue  # nunca entrar na pasta .git
        if modo == _MODO_LINK:
            _contar(ignorados, "link simbólico")
            continue
        if modo == _MODO_SUBMODULO:
            _contar(ignorados, "não é arquivo regular")
            continue
        texto, motivo = ler_texto(os.path.join(raiz_repo, rel))
        if motivo is None:
            yield rel, texto
        else:
            _contar(ignorados, motivo)
