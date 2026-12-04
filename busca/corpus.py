import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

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

def _git(*args, cwd=None, entrada=None):
    """Roda um comando git e devolve a saída em bytes."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")  # nunca ficar pedindo senha
    try:
        r = subprocess.run(
            ["git", *args], cwd=cwd, env=env, input=entrada, capture_output=True, timeout=300
        )
    except FileNotFoundError:
        raise ErroCorpus("Git não encontrado ou diretório de execução indisponível. Confira o PATH e a pasta.")
    except subprocess.TimeoutExpired:
        raise ErroCorpus("O comando git demorou demais e foi cancelado.")
    except OSError as e:
        raise ErroCorpus(f"Não consegui executar git {args[0]}: {e}") from e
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


def _partes_repo_id(repo_id):
    """Valida o identificador antes de usá-lo como parte de um caminho."""
    if not isinstance(repo_id, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo_id
    ):
        raise ErroCorpus(f"Identificador de repositório inválido: {repo_id!r}.")
    dono, nome = repo_id.split("/")
    if dono in (".", "..") or nome in (".", ".."):
        raise ErroCorpus(f"Identificador de repositório inválido: {repo_id!r}.")
    return dono, nome


def _validar_cadastro(cadastro, arq):
    """Garante a estrutura e os caminhos gerados pelo próprio programa."""
    if not isinstance(cadastro, dict):
        raise ErroCorpus(f"Cadastro inválido ({arq}): esperava um objeto JSON.")
    vistos = set()
    for repo_id, info in cadastro.items():
        try:
            dono, nome = _partes_repo_id(repo_id)
        except ErroCorpus as e:
            raise ErroCorpus(f"Cadastro inválido ({arq}): {e}") from e
        if repo_id.lower() in vistos:
            raise ErroCorpus(f"Cadastro inválido ({arq}): repositório duplicado {repo_id!r}.")
        vistos.add(repo_id.lower())
        campos_ok = isinstance(info, dict) and all(
            isinstance(info.get(c), str) and info[c].strip()
            and "\0" not in info[c]
            for c in ("url", "commit", "caminho")
        )
        if not campos_ok:
            raise ErroCorpus(f"Cadastro inválido ({arq}): entrada {repo_id!r} incompleta.")
        # O add grava sempre esse caminho relativo, com separadores POSIX.
        # Não aceita aliases, caminhos absolutos ou redirecionamentos para outro repo.
        if info["caminho"] != f"repos/{dono}/{nome}":
            raise ErroCorpus(f"Cadastro inválido ({arq}): caminho inseguro em {repo_id!r}.")


def _objeto_sem_duplicatas(pares):
    objeto = {}
    for chave, valor in pares:
        if chave in objeto:
            raise ValueError(f"chave JSON duplicada: {chave!r}")
        objeto[chave] = valor
    return objeto


def carregar_cadastro(dados=DIR_DADOS):
    arq = Path(dados) / "cadastro.json"
    _verificar_raiz(arq.parent, permitir_ausente=True)
    try:
        info = arq.lstat()
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise ErroCorpus(f"Não consegui acessar o cadastro ({arq}): {e}") from e
    if _link_ou_reparse(info) or not stat.S_ISREG(info.st_mode):
        raise ErroCorpus(f"Cadastro inválido ({arq}): esperava um arquivo regular sem links.")
    try:
        cadastro = json.loads(arq.read_text(encoding="utf-8"),
                              object_pairs_hook=_objeto_sem_duplicatas)
    except (OSError, ValueError, RecursionError) as e:
        # Não sobrescreve: melhor avisar do que perder o cadastro.
        raise ErroCorpus(f"Não consegui ler o cadastro ({arq}): {e}") from e
    _validar_cadastro(cadastro, arq)
    return cadastro


def _salvar_cadastro(cadastro, dados):
    """Grava em arquivo temporário exclusivo e só então substitui o JSON."""
    arq = Path(dados) / "cadastro.json"
    _validar_cadastro(cadastro, arq)
    _verificar_raiz(arq.parent)
    tmp = None
    try:
        # delete=False e fechamento antes de os.replace permitem uso no Windows.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         prefix=".cadastro-", suffix=".tmp",
                                         dir=arq.parent, delete=False) as f:
            tmp = Path(f.name)
            json.dump(cadastro, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, arq)  # troca atômica, no mesmo sistema de arquivos
    except (OSError, ValueError) as e:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError as limpeza:
                raise ErroCorpus(
                    f"Falha ao gravar o cadastro: {e}; não consegui remover {tmp}: {limpeza}"
                ) from e
        raise ErroCorpus(f"Não consegui gravar o cadastro: {e}") from e


def raiz_do_repo(info, dados=DIR_DADOS):
    return Path(dados) / info["caminho"]


@contextmanager
def _area_temporaria(pai, prefixo):
    """Remove só a área criada pela operação, preservando o erro original."""
    area = Path(tempfile.mkdtemp(prefix=prefixo, dir=pai))
    try:
        yield area
    except BaseException as e:
        try:
            _remover(area)
        except OSError as limpeza:
            raise ErroCorpus(f"{e}; não consegui limpar {area}: {limpeza}") from e
        raise
    else:
        try:
            _remover(area)
        except OSError as e:
            raise ErroCorpus(f"Não consegui limpar {area}: {e}") from e


def _desfazer_publicacao(destino, erro):
    """Remove exclusivamente a cópia publicada pela operação que falhou."""
    try:
        _remover(destino)
    except OSError as limpeza:
        raise ErroCorpus(
            f"{erro}; não consegui remover a nova cópia {destino}: {limpeza}. "
            "Verifique essa pasta antes de tentar novamente."
        ) from erro


def adicionar_repositorio(url, dados=DIR_DADOS):
    """Clona e cadastra. Retorna (repo_id, commit)."""
    dados = Path(dados)
    repo_id, url_limpa = interpretar_url(url)
    cadastro = carregar_cadastro(dados)

    if repo_id.lower() in {k.lower() for k in cadastro}:
        raise ErroCorpus(f"{repo_id} já está cadastrado.")

    dono, nome = repo_id.split("/")
    destino = dados / "repos" / dono / nome
    if os.path.lexists(destino):
        raise ErroCorpus(
            f"A pasta {destino} já existe, mas não está no cadastro. "
            "Apague-a e tente de novo."
        )

    publicado = False
    try:
        _verificar_raiz(destino.parent, permitir_ausente=True)
        destino.parent.mkdir(parents=True, exist_ok=True)
        with _area_temporaria(destino.parent, ".clone-") as area:
            temporario = area / "repo"
            # Desativa a conversão automática de fins de linha por core.autocrlf.
            _git("clone", "--depth", "1", "--config", "core.autocrlf=false",
                 "--", url_limpa, str(temporario))
            _verificar_repositorio(temporario)
            commit = _git("rev-parse", "HEAD", cwd=temporario).decode().strip()
            if os.path.lexists(destino):
                raise ErroCorpus(f"A pasta {destino} já existe.")
            temporario.rename(destino)
            publicado = True

        cadastro[repo_id] = {
            "url": url_limpa,
            "commit": commit,
            "caminho": destino.relative_to(dados).as_posix(),
        }
        _salvar_cadastro(cadastro, dados)
    except (ErroCorpus, OSError, ValueError) as e:
        if publicado:
            _desfazer_publicacao(destino, e)
        if isinstance(e, ErroCorpus):
            raise
        raise ErroCorpus(f"Erro ao adicionar {repo_id}: {e}") from e
    return repo_id, commit


# ---------- Leitura dos arquivos ----------

def _link_ou_reparse(info):
    """Detecta links e pontos de reanálise do Windows de forma conservadora."""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _verificar_raiz(raiz_repo, permitir_ausente=False):
    """Rejeita uma raiz que não seja diretório regular ou passe por links."""
    raiz = Path(os.path.abspath(raiz_repo))
    for caminho in (*reversed(raiz.parents), raiz):
        try:
            info = caminho.lstat()
        except FileNotFoundError as e:
            if permitir_ausente:
                return
            raise ErroCorpus(f"Não consegui acessar {caminho}: {e}") from e
        except OSError as e:
            raise ErroCorpus(f"Não consegui acessar {caminho}: {e}") from e
        if _link_ou_reparse(info) or not stat.S_ISDIR(info.st_mode):
            raise ErroCorpus(f"Raiz do repositório inválida: {caminho}")


def _verificar_repositorio(raiz_repo):
    """Confirma que Git usa a raiz esperada, e não um repositório ancestral."""
    _verificar_raiz(raiz_repo)
    topo = os.fsdecode(_git("rev-parse", "--show-toplevel", cwd=raiz_repo)).removesuffix("\n")
    try:
        correto = os.path.samefile(raiz_repo, topo)
    except OSError as e:
        raise ErroCorpus(f"Não consegui verificar a raiz Git de {raiz_repo}: {e}") from e
    if not correto:
        raise ErroCorpus(f"{raiz_repo} não é a raiz do repositório Git (raiz encontrada: {topo}).")


def listar_entradas(raiz_repo):
    """Itens versionados como [(modo, caminho_relativo)], via git ls-files -s.

    O modo vem do índice do Git (120000 = link simbólico, 160000 = submódulo,
    100644/100755 = arquivo regular), e não do sistema de arquivos: assim os
    links simbólicos são reconhecidos também onde o sistema não os cria (por
    exemplo, no Windows sem privilégios), em que viram arquivos de texto comuns.
    """
    _verificar_repositorio(raiz_repo)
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


def _verificar_caminho(raiz_repo, rel):
    """Verifica os componentes internos antes de abrir um arquivo."""
    partes = rel.split("/")
    if any(p in ("", ".", "..") or p.lower() == ".git"
           or Path(p).name != p for p in partes):
        return None, "caminho inválido ou reservado"

    caminho = Path(raiz_repo)
    try:
        for i, parte in enumerate(partes):
            caminho = caminho / parte
            info = caminho.lstat()
            if _link_ou_reparse(info):
                return None, "link simbólico"
            if i < len(partes) - 1 and not stat.S_ISDIR(info.st_mode):
                return None, "não é arquivo regular"
        if not stat.S_ISREG(info.st_mode):
            return None, "não é arquivo regular"
    except OSError:
        return None, "falha de leitura"
    return caminho, None


def _binarios_declarados(raiz_repo, caminhos):
    """Consulta o atributo binary para todos os caminhos de uma vez."""
    if not caminhos:
        return set()
    entrada = b"\0".join(os.fsencode(rel) for rel in caminhos) + b"\0"
    saida = _git("check-attr", "--cached", "-z", "--stdin", "binary",
                 cwd=raiz_repo, entrada=entrada)
    campos = saida.split(b"\0")[:-1]
    return {os.fsdecode(campos[i]) for i in range(0, len(campos), 3)
            if campos[i + 2] == b"set"}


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
    entradas = listar_entradas(raiz_repo)
    binarios = _binarios_declarados(
        raiz_repo, [rel for modo, rel in entradas if modo in ("100644", "100755")]
    )
    for modo, rel in entradas:
        if modo == _MODO_LINK:
            _contar(ignorados, "link simbólico")
            continue
        if modo == _MODO_SUBMODULO or modo not in ("100644", "100755"):
            _contar(ignorados, "não é arquivo regular")
            continue

        caminho, motivo = _verificar_caminho(raiz_repo, rel)
        if motivo is None:
            if rel in binarios:
                motivo = "binário"
            else:
                texto, motivo = ler_texto(caminho)
        if motivo is None:
            yield rel, texto
        else:
            _contar(ignorados, motivo)
