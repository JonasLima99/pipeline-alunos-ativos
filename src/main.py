"""Linha de comando do pipeline.

Exemplos:
    python src/main.py relatorio.csv --periodo 2026.2 --banco sqlite:///base.db
    python src/main.py relatorio.csv --periodo 2026.2 --pasta-csv saida --completo

O segredo da anonimização vem da variável de ambiente PIPELINE_SEGREDO.
Ela pode ser definida no terminal ou num arquivo .env na raiz do projeto
(copie o .env.example). Uma variável já definida no terminal tem prioridade.
"""
import argparse
import os
import sys
from pathlib import Path

from destinos.arquivos_csv import DestinoCSV
from destinos.sql import DestinoSQL
from pipeline import executar


def carregar_env(caminho=None):
    """Lê linhas CHAVE=VALOR de um arquivo .env. Não sobrescreve o que já está definido."""
    caminho = Path(caminho) if caminho else Path(__file__).resolve().parent.parent / ".env"
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        valor = valor.strip().strip('"').strip("'")
        if valor:
            os.environ.setdefault(chave.strip(), valor)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("arquivo", help="relatório bruto (CSV ou Excel)")
    p.add_argument("--periodo", required=True, help="período de referência, por exemplo 2026.2")
    destino = p.add_mutually_exclusive_group(required=True)
    destino.add_argument("--banco", help="URL do banco, por exemplo sqlite:///base.db")
    destino.add_argument("--pasta-csv", help="pasta onde gravar as tabelas em CSV")
    p.add_argument("--completo", action="store_true",
                   help="o arquivo cobre o bloco inteiro: quem não aparecer é marcado como ausente")
    p.add_argument("--forcar", action="store_true", help="permite marcar mais da metade como ausente")
    args = p.parse_args(argv)

    carregar_env()
    segredo = os.environ.get("PIPELINE_SEGREDO")
    if not segredo:
        print("Defina PIPELINE_SEGREDO no terminal ou no arquivo .env antes de rodar.", file=sys.stderr)
        return 1

    dest = DestinoSQL(args.banco) if args.banco else DestinoCSV(args.pasta_csv)
    r = executar(args.arquivo, args.periodo, dest, segredo, completo=args.completo, forcar=args.forcar)

    print(f"Carga {r['CARGA_ID']} concluída: {r['LINHAS']} linhas lidas, {r['PENDENCIAS']} em pendências")
    print(f"  novas {r['NOVAS']}, alteradas {r['ALTERADAS']}, inalteradas {r['INALTERADAS']}, "
          f"reapareceram {r['REAPARECERAM']}, ausentes {r['AUSENTES']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
