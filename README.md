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

Cada repositório é clonado com `git clone --depth 1` em `data/repos/<dono>/<nome>` e registrado em `data/cadastro.json` com o hash completo do commit. Repositórios já cadastrados e falhas de clonagem são tratados sem alterar o cadastro existente. O cadastro é validado antes do uso: identificadores e campos obrigatórios, ausência de duplicatas e caminhos relativos no formato `repos/dono/nome` (o formato gerado pelo `add`). Um cadastro inválido ou redirecionado por link simbólico não é sobrescrito. O JSON é gravado em um arquivo temporário exclusivo no mesmo diretório e substituído atomicamente após a gravação. Se houver falha antes da substituição, a nova cópia local é removida, sem apagar os repositórios anteriores. Se o próprio sistema impedir a limpeza, o erro informa a pasta residual para verificação manual. O programa pressupõe operações de cadastro sequenciais; não há bloqueio entre processos concorrentes nem garantia de recuperação automática após interrupções abruptas.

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
| `--resumo` | Calcula só os totais e as estatísticas, sem montar objetos de ocorrência nem localizar linhas (útil para padrões muito frequentes). Os algoritmos ainda retornam as posições do arquivo corrente. |
| `--dados PASTA` | Pasta do cadastro e dos clones (padrão: `data`). Deve vir depois do nome do comando. |

Observações sobre o padrão:

- É interpretado **literalmente**, com distinção entre maiúsculas e minúsculas; espaços e pontuação fazem parte dele. Não há expressões regulares nem curingas.
- Não pode ser vazio nem conter quebras de linha (a consulta é rejeitada com mensagem de erro).
- Se começar com `-`, coloque `--` antes do padrão, e as demais opções antes do `--`: `python -m busca search --resumo -- "-x"`.
- Use aspas ao redor de padrões com espaços.

### Formato da saída

Cada ocorrência é impressa como `repositório:arquivo:linha:coluna: conteúdo da linha`, com linha e coluna numeradas a partir de 1 e contadas em caracteres Unicode. CR, LF e CRLF são reconhecidos sem normalizar o texto. Ao final aparecem os totais por arquivo com resultado, por repositório (inclusive com zero ocorrências) e geral, além das estatísticas da consulta. Exemplo do final de uma execução com `--resumo` (valores da execução histórica entregue, ainda sujeitos à revalidação com os filtros atuais):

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

O código de saída é 0 em caso de sucesso e 1 quando há erro (URL inválida, padrão vazio, nenhum repositório cadastrado ou consulta parcial). Repositórios indisponíveis aparecem como “não pesquisado”; totais incompletos são marcados como “parcial”. Arquivos binários e outros descartes previstos não são erros de leitura.

### Quais arquivos são pesquisados

São pesquisados os arquivos versionados (`git ls-files -s -z`) que sejam regulares e textuais em UTF-8. São **ignorados e contabilizados**, por motivo: links simbólicos registrados no Git ou presentes nos componentes internos dos caminhos, submódulos e outros arquivos não regulares, arquivos binários (atributo Git `binary` explicitamente definido ou presença de byte nulo), arquivos que não decodificam em UTF-8 e falhas de leitura. Raízes de repositórios e seus diretórios ancestrais com links simbólicos ou pontos de reanálise do Windows são rejeitados, de forma conservadora. A raiz Git é conferida com `git rev-parse --show-toplevel` para impedir o uso acidental do índice de um repositório ancestral. A pasta `.git` não é pesquisada, e nenhum código dos repositórios é executado pela ferramenta. O filtro de binários é heurístico e não reconhece necessariamente todos os formatos binários. A verificação dos caminhos pressupõe uma árvore de arquivos estável durante a consulta.

Duas observações sobre o conteúdo lido:

- As cópias locais são clonadas com `core.autocrlf=false`, desativando a conversão automática de fins de linha por essa configuração. Atributos do Git, filtros e alterações locais ainda podem influenciar o conteúdo da cópia de trabalho.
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

O arquivo `pytest.ini` restringe a coleta à pasta `tests/`, para que o pytest não tente importar os testes dos repositórios clonados. Os testes usam resultados esperados escritos à mão e repositórios Git locais temporários, sem acesso à Internet. A suíte tem 153 testes, incluindo regressões para falhas de leitura, gravação, substituição atômica, limpeza e reconstrução, padrões literais, localização em CR/LF/CRLF, resumo, raiz Git incorreta e alterações nos arquivos experimentais. Em sistemas que não permitem criar links simbólicos sem privilégios, os testes que criam links no sistema de arquivos podem ser ignorados automaticamente. Os testes que precisam do protocolo v2 do Git (reconstrução de um commit pelo hash num repositório local) são ignorados com Git anterior à versão 2.26.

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
- A execução é determinística para os mesmos textos, caminhos, configuração e ordem de embaralhamento (semente fixa 42; só contagens). Antes de usar uma cópia experimental, são conferidos a raiz Git, o commit, o estado dos arquivos versionados e os hashes dos bytes dos arquivos regulares em relação aos blobs do commit. Alterações locais e conversões de checkout que mudem os bytes são rejeitadas, sem apagar a cópia do usuário. Em caso de divergência, preserve suas alterações e reconstrua em uma pasta limpa. A assinatura SHA-256 do corpus efetivamente pesquisado passa a ser registrada em `meta.json`, permitindo comparar execuções. A configuração local de atributos Git ainda pode influenciar a classificação de binários; a assinatura identifica diferenças nos arquivos efetivamente pesquisados.
- Em cada configuração, a lista exata de ocorrências do ingênuo é comparada com a do KMP, e o experimento aborta se houver qualquer diferença.
- Saídas em `experimentos/resultados/`: `resultados.csv` (uma linha por configuração, com N, arquivos, m, ocorrências e comparações de pré-processamento e de busca), `corpus.csv`, `meta.json`, `comparacoes_vs_N.png`, `comparacoes_vs_m.png` e `razao_naive_kmp.png`.

Os CSVs, gráficos e PDF incluídos são da execução histórica. Após as alterações de filtragem, é necessário reconstruir os três repositórios públicos, gerar novamente as saídas e atualizar o relatório antes da entrega definitiva.

## Relatório

O relatório técnico (solução, análise de complexidade, metodologia, resultados e discussão) está na pasta `relatorio/`.