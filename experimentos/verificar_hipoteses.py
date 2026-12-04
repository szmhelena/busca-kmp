import json

from experimentos.rodar import CONFIG, DADOS, carregar_corpus

config = json.loads(CONFIG.read_text(encoding="utf-8"))
arquivos, _ = carregar_corpus(config, DADOS)
textos = [a[2] for a in arquivos]
N = sum(len(t) for t in textos)

# Diagnóstico para o relatório (não faz parte da busca): conta caractere a caractere.
espacos = sum(1 for t in textos for c in t if c == " ")
print(f"N = {N}")
print(f"espaços no corpus = {espacos}   (KMP busca - N na família indentação = {5359241 - N})")

print("m, piso do ingênuo = soma de max(0, n_i - m + 1)")
for m in (4, 7, 9, 10, 34):
    print(m, sum(max(0, len(t) - m + 1) for t in textos))