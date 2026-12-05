import sys

from busca.cli import main

# Garante UTF-8 no terminal (o Windows usa cp1252 por padrão e daria UnicodeEncodeError).
for fluxo in (sys.stdout, sys.stderr):
    try:
        fluxo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

raise SystemExit(main())