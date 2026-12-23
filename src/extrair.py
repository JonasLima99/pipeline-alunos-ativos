"""Camada Extrair: lê o relatório bruto e devolve uma tabela de textos.

Tudo é lido como texto para o código do aluno não perder zeros à esquerda
nem virar número sem querer.
"""
import hashlib
from pathlib import Path

import pandas as pd


def ler_relatorio(caminho):
    caminho = Path(caminho)
    if caminho.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(caminho, dtype=str).fillna("")
    return pd.read_csv(
        caminho, sep=None, engine="python", dtype=str,
        encoding="utf-8-sig", keep_default_na=False,
    )


def hash_do_arquivo(caminho):
    """Impressão digital do conteúdo do arquivo. Guardada na carga só para rastrear."""
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()
