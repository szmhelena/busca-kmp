import json
from pathlib import Path

from busca.corpus import carregar_cadastro

cadastro = carregar_cadastro("data")
config = {
    "repos": [
        {"id": rid, "url": info["url"], "commit": info["commit"]}
        for rid, info in sorted(cadastro.items())
    ]
}
destino = Path("experimentos/corpus.json")
destino.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Gravado {destino} com {len(config['repos'])} repositórios.")