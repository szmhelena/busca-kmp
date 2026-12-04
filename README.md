# Motor de busca em código-fonte de múltiplos repositórios (KMP × busca ingênua)

Atividade prática de **Algoritmos e Estruturas de Dados**, UFRPE, Bacharelado em Ciência da Computação, 2026.2.
Aluna: Ana Helena de Souza Macedo.

O programa cadastra repositórios públicos do GitHub, mantém cópias locais e localiza **todas as ocorrências** de uma cadeia literal nos arquivos de texto desses repositórios. Os dois algoritmos de busca, a **busca ingênua** e o **KMP**, foram implementados do zero e são intercambiáveis. Ambos contam as comparações entre caracteres, o que permite compará-los experimentalmente sem medir tempo.

## Requisitos

- **Python 3.11** (versão em que o projeto foi desenvolvido e testado)
- **Git** 2.26 ou mais novo, instalado e disponível no PATH (confira com `git --version`)
- Acesso à Internet **somente** para o comando `add` (clonagem). A busca usa apenas as cópias locais.

## Instalação

Na raiz do projeto:

```
python -m venv .venv
```

Ative o ambiente virtual:

- Windows (PowerShell): `.venv\Scripts\Activate.ps1`
- Windows (Prompt de Comando): `.venv\Scripts\activate.bat`
- Linux/macOS: `source .venv/bin/activate`

Instale as dependências (`pytest` para os testes e `matplotlib` para os gráficos):

```
python -m pip install -r requirements.txt
```

> No PowerShell, se a ativação for bloqueada, rode uma vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Uso

Os comandos devem ser executados **na raiz do projeto**, com o ambiente virtual ativo.

### Cadastrar repositórios

```
python -m busca add https://github.com/pallets/click https://github.com/psf/requests https://github.com/pallets/flask
```

Cada repositório é clonado com `git clone --depth 1` em `data/repos/<dono>/<nome>` e registrado em `data/cadastro.json` com o hash completo do commit. Repositórios já cadastrados e falhas de clonagem são tratados sem alterar o cadastro existente.

### Listar repositórios

```
python -m busca list
```

Mostra o identificador, os 10 primeiros caracteres do commit e a URL de cada repositório (com um aviso se a cópia local tiver sumido).

### Buscar

```
python -m busca search "import os" --algorithm kmp
python -m busca search "import os" --algorithm naive
python -m busca search "import os" --resumo
```

Opções:

| Opção | Descrição |
|---|---|
| `--algorithm kmp` ou `--algorithm naive` | Algoritmo de busca (padrão: `kmp`). |
| `--resumo` | Imprime só os totais e as estatísticas, sem listar as ocorrências (útil para padrões muito frequentes). |
| `--dados PASTA` | Pasta do cadastro e dos clones (padrão: `data`). Deve vir depois do nome do comando. |

Observações sobre o padrão:

- É interpretado **literalmente**, com distinção entre maiúsculas e minúsculas; espaços e pontuação fazem parte dele. Não há expressões regulares nem curingas.
- Não pode ser vazio nem conter quebras de linha (a consulta é rejeitada com mensagem de erro).
- Se começar com `-`, coloque `--` antes do padrão, e as demais opções antes do `--`: `python -m busca search --resumo -- "-x"`.
- Use aspas ao redor de padrões com espaços.

### Formato da saída

Cada ocorrência é impressa como `repositório:arquivo:linha:coluna: conteúdo da linha`, com linha e coluna numeradas a partir de 1 e contadas em caracteres Unicode. Ao final aparecem os totais por arquivo com resultado, por repositório (inclusive com zero ocorrências) e geral, além das estatísticas da consulta. Exemplo do final de uma execução com `--resumo` (valores dos commits fixados em `experimentos/corpus.json`):

```
Total pallets/click: 29
Total pallets/flask: 22
Total psf/requests: 8
Total geral: 59

Algoritmo: kmp  |  Padrão: 'import os'
Arquivos pesquisados: 532
Arquivos ignorados: 13 (binário: 13)
Comparações no pré-processamento: 8
Comparações na busca: 4783098
```

O código de saída é 0 em caso de sucesso e 1 quando há erro (URL inválida, padrão vazio, nenhum repositório cadastrado, etc.).

### Quais arquivos são pesquisados

São pesquisados os arquivos versionados (`git ls-files`) que sejam regulares e textuais em UTF-8. São **ignorados e contabilizados**, por motivo: links simbólicos, submódulos, arquivos binários (que contêm byte nulo) e arquivos que não decodificam em UTF-8. Os links simbólicos são reconhecidos pelo modo registrado no Git (e não pelo sistema de arquivos), então o resultado é o mesmo no Windows, no Linux e no macOS. A pasta `.git` nunca é percorrida, e nenhum código dos repositórios é executado.

Duas observações sobre o conteúdo lido:

- As cópias locais são clonadas com `core.autocrlf=false`, ou seja, **sem conversão de fim de linha**: o texto pesquisado é exatamente o versionado, em qualquer sistema operacional. Isso mantém os números dos experimentos reproduzíveis.
- Um BOM UTF-8 no início do arquivo é tratado como um caractere comum (U+FEFF), sem normalização do texto, como pede o enunciado.

## Estrutura do projeto

```
busca/
  algoritmos.py      busca ingênua, tabela de prefixos e KMP
  consulta.py        orquestra a consulta: tabela do KMP calculada uma vez, laço pelos arquivos
  localizacao.py     conversão de posição em linha e coluna
  corpus.py          clonagem, cadastro em JSON, git ls-files, leitura e filtros
  saida.py           formatação e totais
  cli.py, __main__.py  interface de linha de comando
tests/               testes automatizados
experimentos/        scripts dos experimentos e resultados (CSV e gráficos)
relatorio/           relatório técnico
data/                cadastro e clones da CLI (não versionado)
data_exp/            clones dos experimentos (não versionado)
```

## Testes

```
python -m pytest
```

O arquivo `pytest.ini` restringe a coleta à pasta `tests/`, para que o pytest não tente importar os testes dos repositórios clonados. Os testes usam resultados esperados escritos à mão e repositórios Git locais temporários, sem acesso à Internet. A suíte tem 81 testes. Em sistemas que não permitem criar links simbólicos sem privilégios (o caso do Windows), 1 deles é ignorado automaticamente: o que cria um link de verdade no sistema de arquivos. Os testes que precisam do protocolo v2 do Git (reconstrução de um commit pelo hash num repositório local) são ignorados com Git anterior à versão 2.26.

Cobertura exigida pelo enunciado: texto vazio, padrão maior que o texto, padrão vazio (rejeitado), padrão igual ao texto, padrão de um caractere, ocorrências sobrepostas, prefixos e sufixos repetidos, padrão ausente, diferença de caixa, espaços, pontuação e acentos, e arquivos e repositórios distintos. Há ainda a comparação entre os dois algoritmos em textos aleatórios, a verificação dos limites de comparações (pré-processamento do KMP de no máximo 2(m − 1), busca do KMP entre n e 2n, ingênuo entre n − m + 1 e (n − m + 1)·m), e o fluxo completo de `add` e de reconstrução do corpus, feitos sem Internet com repositórios locais.

## Reproduzindo os experimentos

Os experimentos comparam os algoritmos **apenas pelo número de comparações entre caracteres**, sobre os mesmos arquivos e padrões, em três repositórios reais fixados por commit.

```
python -m experimentos.gerar_config          # só se for recriar o corpus.json a partir do cadastro de data/
python -m experimentos.reconstruir_corpus    # recria o corpus em data_exp/ nos commits exatos
python -m experimentos.rodar                 # roda as séries, verifica as ocorrências e grava os CSVs
python -m experimentos.graficos              # gera os gráficos em PNG
python -m experimentos.verificar_hipoteses   # confere as contagens auxiliares da discussão
```

- `experimentos/corpus.json` fixa a URL e o **hash completo do commit** de cada repositório; os clones não fazem parte da entrega e são reconstruídos a partir dele.
- A execução leva alguns minutos e é **determinística** (semente fixa 42, só contagens): duas execuções produzem resultados idênticos.
- Em cada configuração, a lista exata de ocorrências do ingênuo é comparada com a do KMP, e o experimento aborta se houver qualquer diferença.
- Saídas em `experimentos/resultados/`: `resultados.csv` (uma linha por configuração, com N, arquivos, m, ocorrências e comparações de pré-processamento e de busca), `corpus.csv`, `meta.json`, `comparacoes_vs_N.png`, `comparacoes_vs_m.png` e `razao_naive_kmp.png`.

## Relatório

O relatório técnico (solução, análise de complexidade, metodologia, resultados e discussão) está na pasta `relatorio/`.