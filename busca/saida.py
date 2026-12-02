import sys


def formatar_ocorrencia(repo, caminho, linha, coluna, conteudo):
    return f"{repo}:{caminho}:{linha}:{coluna}: {conteudo}"


def imprimir_cadastro(cadastro, ausentes=(), out=None):
    out = out or sys.stdout
    if not cadastro:
        print("Nenhum repositório cadastrado.", file=out)
        return
    for repo_id in sorted(cadastro):
        info = cadastro[repo_id]
        marca = "  [cópia local ausente]" if repo_id in ausentes else ""
        print(f"{repo_id}  {info['commit'][:10]}  {info['url']}{marca}", file=out)


def imprimir_resultado(res, out=None, mostrar_ocorrencias=True):
    out = out or sys.stdout

    if mostrar_ocorrencias:
        for o in res.ocorrencias:
            print(formatar_ocorrencia(o.repo, o.caminho, o.linha, o.coluna, o.conteudo), file=out)
        print(file=out)

    for (repo, caminho), n in sorted(res.por_arquivo.items()):
        print(f"Total {repo}:{caminho}: {n}", file=out)
    for repo, n in sorted(res.por_repo.items()):
        print(f"Total {repo}: {n}", file=out)
    print(f"Total geral: {res.total}", file=out)
    print(file=out)

    n_ign = sum(res.ignorados.values())
    detalhe = ", ".join(f"{motivo}: {q}" for motivo, q in sorted(res.ignorados.items()))
    print(f"Algoritmo: {res.algoritmo}  |  Padrão: {res.padrao!r}", file=out)
    print(f"Arquivos pesquisados: {res.arquivos_pesquisados}", file=out)
    print(f"Arquivos ignorados: {n_ign}" + (f" ({detalhe})" if detalhe else ""), file=out)
    print(f"Comparações no pré-processamento: {res.comparacoes_pre}", file=out)
    print(f"Comparações na busca: {res.comparacoes_busca}", file=out)

    if res.falhas:
        print(file=out)
        print("Atenção: houve falhas em alguns repositórios (resultados parciais):", file=out)
        for repo, msg in sorted(res.falhas.items()):
            print(f"  {repo}: {msg}", file=out)