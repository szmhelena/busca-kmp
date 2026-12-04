import argparse
import sys
from pathlib import Path

from busca.consulta import ALGORITMOS, executar_busca
from busca.corpus import (
    DIR_DADOS,
    ErroCorpus,
    adicionar_repositorio,
    carregar_cadastro,
    raiz_do_repo,
)
from busca.saida import imprimir_cadastro, imprimir_resultado


def _criar_parser():
    comum = argparse.ArgumentParser(add_help=False)
    comum.add_argument(
        "--dados", default=str(DIR_DADOS),
        help="pasta do cadastro e dos clones (padrão: data)",
    )

    parser = argparse.ArgumentParser(
        prog="busca", description="Motor de busca em código-fonte de repositórios do GitHub."
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_add = sub.add_parser("add", parents=[comum], help="clona e cadastra repositórios")
    p_add.add_argument("urls", nargs="+", help="ex.: https://github.com/pallets/flask")

    sub.add_parser("list", parents=[comum], help="lista os repositórios cadastrados")

    p_search = sub.add_parser("search", parents=[comum], help="busca um padrão no corpus local")
    p_search.add_argument("padrao", help="texto literal, sensível a maiúsculas/minúsculas")
    p_search.add_argument("--algorithm", choices=ALGORITMOS, default="kmp")
    p_search.add_argument("--resumo", action="store_true",
                          help="imprime só os totais e as estatísticas")
    return parser


def _cmd_add(args, dados):
    falhou = False
    for url in args.urls:
        try:
            repo_id, commit = adicionar_repositorio(url, dados)
            print(f"Adicionado: {repo_id} (commit {commit[:10]})")
        except (ErroCorpus, OSError) as e:
            print(f"Erro ao adicionar {url}: {e}", file=sys.stderr)
            falhou = True
    return 1 if falhou else 0


def _cmd_list(args, dados):
    cadastro = carregar_cadastro(dados)
    ausentes = {rid for rid, info in cadastro.items() if not raiz_do_repo(info, dados).is_dir()}
    imprimir_cadastro(cadastro, ausentes)
    return 0


def _cmd_search(args, dados):
    res = executar_busca(args.padrao, args.algorithm, dados, detalhar=not args.resumo)
    if not res.por_repo:
        print("Nenhum repositório cadastrado. Use o comando 'add' primeiro.", file=sys.stderr)
        return 1
    imprimir_resultado(res, mostrar_ocorrencias=not args.resumo)
    return 1 if res.falhas else 0


def main(argv=None):
    args = _criar_parser().parse_args(argv)
    dados = Path(args.dados)
    comandos = {"add": _cmd_add, "list": _cmd_list, "search": _cmd_search}
    try:
        return comandos[args.comando](args, dados)
    except (ErroCorpus, OSError, ValueError) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1