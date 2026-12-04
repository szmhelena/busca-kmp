from dataclasses import dataclass, field

from busca.algoritmos import construir_tabela, kmp, naive
from busca.corpus import (
    DIR_DADOS,
    ErroCorpus,
    carregar_cadastro,
    iterar_arquivos,
    raiz_do_repo,
)
from busca.localizacao import conteudo_da_linha, inicios_de_linhas, linha_coluna

ALGORITMOS = ("kmp", "naive")


@dataclass
class Ocorrencia:
    repo: str
    caminho: str
    posicao: int      # base 0, em caracteres, dentro do arquivo
    linha: int        # base 1
    coluna: int       # base 1
    conteudo: str


@dataclass
class ResultadoBusca:
    padrao: str
    algoritmo: str
    ocorrencias: list = field(default_factory=list)
    por_arquivo: dict = field(default_factory=dict)  # (repo, caminho) -> total (só com resultado)
    por_repo: dict = field(default_factory=dict)     # repo -> total (inclusive zero)
    arquivos_pesquisados: int = 0
    ignorados: dict = field(default_factory=dict)    # motivo -> quantidade
    falhas: dict = field(default_factory=dict)       # repo -> mensagem
    comparacoes_pre: int = 0
    comparacoes_busca: int = 0
    repos_sem_busca: set = field(default_factory=set)

    @property
    def total(self):
        return sum(self.por_repo.values())


def validar_padrao(padrao):
    if padrao == "":
        raise ValueError("O padrão não pode ser vazio.")
    if any(c == "\n" or c == "\r" for c in padrao):
        raise ValueError("O padrão não pode conter quebras de linha.")


def _preparar(algoritmo, padrao):
    """Devolve (buscar, comparacoes_pre). Ambos os algoritmos têm o mesmo contrato:
    buscar(texto) -> (posicoes, comparacoes)."""
    if algoritmo == "kmp":
        lps, pre = construir_tabela(padrao)       # uma única vez por consulta
        return (lambda texto: kmp(texto, padrao, lps)), pre
    if algoritmo == "naive":
        return (lambda texto: naive(texto, padrao)), 0
    raise ValueError(f"Algoritmo desconhecido: {algoritmo!r}. Use um de {ALGORITMOS}.")


def executar_busca(padrao, algoritmo, dados=DIR_DADOS, *, detalhar=True):
    """Busca sobre o corpus; detalhar=False guarda apenas totais e estatísticas."""
    validar_padrao(padrao)
    buscar, pre = _preparar(algoritmo, padrao)
    cadastro = carregar_cadastro(dados)
    res = ResultadoBusca(padrao=padrao, algoritmo=algoritmo, comparacoes_pre=pre)

    for repo_id in sorted(cadastro):
        res.por_repo[repo_id] = 0
        raiz = raiz_do_repo(cadastro[repo_id], dados)
        pesquisados_antes = res.arquivos_pesquisados
        falhas_antes = res.ignorados.get("falha de leitura", 0)
        try:
            if not raiz.is_dir():
                res.falhas[repo_id] = "cópia local não encontrada"
                res.repos_sem_busca.add(repo_id)
                continue
            for caminho, texto in iterar_arquivos(raiz, res.ignorados):
                res.arquivos_pesquisados += 1
                posicoes, comps = buscar(texto)
                res.comparacoes_busca += comps
                if not posicoes:
                    continue
                if detalhar:
                    inicios = inicios_de_linhas(texto)
                    for p in posicoes:
                        linha, coluna = linha_coluna(p, inicios)
                        res.ocorrencias.append(Ocorrencia(
                            repo_id, caminho, p, linha, coluna,
                            conteudo_da_linha(texto, inicios, linha),
                        ))
                res.por_arquivo[(repo_id, caminho)] = len(posicoes)
                res.por_repo[repo_id] += len(posicoes)
        except (ErroCorpus, OSError) as e:
            res.falhas[repo_id] = str(e)
        falhas_leitura = res.ignorados.get("falha de leitura", 0) - falhas_antes
        if falhas_leitura:
            aviso = f"{falhas_leitura} arquivo(s) com falha de leitura"
            res.falhas[repo_id] = "; ".join(filter(None, (res.falhas.get(repo_id), aviso)))
        if repo_id in res.falhas and res.arquivos_pesquisados == pesquisados_antes:
            res.repos_sem_busca.add(repo_id)

    return res