"""Destino em arquivos CSV: uma pasta com uma tabela por arquivo.

Serve para conferir o resultado no Excel e para o Power BI ler sem banco.
As tabelas são as mesmas do destino SQL.
"""
from pathlib import Path

import pandas as pd

from incremental import COLUNAS_HISTORICO, COLUNAS_TABELA

COLUNAS_CARGAS = [
    "CARGA_ID", "DATA_CARGA", "ARQUIVO", "ARQUIVO_HASH", "NIVEL", "PERIODO", "COMPLETA", "LINHAS",
    "NOVAS", "ALTERADAS", "INALTERADAS", "REAPARECERAM", "AUSENTES", "PENDENCIAS",
]
COLUNAS_PENDENCIAS = [
    "CARGA_ID", "ALUNO_ID", "PESSOA_ID", "TIPO_CURSO", "CURSO", "PERIODO", "SIT_MATRICULA", "MOTIVO",
]
COLUNAS = {
    "matricula_periodo": COLUNAS_TABELA,
    "historico_mudancas": COLUNAS_HISTORICO,
    "cargas": COLUNAS_CARGAS,
    "pendencias": COLUNAS_PENDENCIAS,
}
INTEIROS = ["QTD_DISCIPLINAS", "PRIMEIRA_CARGA", "ULTIMA_CARGA", "CARGA_ID", "LINHAS", "NOVAS",
            "ALTERADAS", "INALTERADAS", "REAPARECERAM", "AUSENTES", "PENDENCIAS"]


class DestinoCSV:
    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)

    def _caminho(self, nome):
        return self.pasta / f"{nome}.csv"

    def tabela(self, nome):
        caminho = self._caminho(nome)
        if not caminho.exists():
            return pd.DataFrame(columns=COLUNAS[nome])
        df = pd.read_csv(caminho, sep=";", dtype=str, encoding="utf-8-sig", keep_default_na=False)
        for coluna in INTEIROS:
            if coluna in df.columns:
                df[coluna] = pd.to_numeric(df[coluna])
        if "COMPLETA" in df.columns:
            df["COMPLETA"] = df["COMPLETA"] == "True"
        return df[COLUNAS[nome]]

    def _gravar(self, nome, df):
        df[COLUNAS[nome]].to_csv(self._caminho(nome), sep=";", index=False, encoding="utf-8-sig")

    def estado_do_bloco(self, nivel, periodo):
        df = self.tabela("matricula_periodo")
        return df[(df["NIVEL"] == nivel) & (df["PERIODO"] == periodo)].reset_index(drop=True)

    def salvar_carga(self, info, montar_tabelas):
        todas = self.tabela("cargas")
        carga_id = int(todas["CARGA_ID"].max()) + 1 if not todas.empty else 1
        tabelas = montar_tabelas(carga_id)

        linha = pd.DataFrame([{"CARGA_ID": carga_id, **info}])
        self._gravar("cargas", pd.concat([todas, linha], ignore_index=True))

        estado = tabelas["matricula_periodo"]
        if not estado.empty:
            atual = self.tabela("matricula_periodo")
            chaves = set(zip(estado["ALUNO_ID"], estado["PERIODO"]))
            manter = atual[[(a, p) not in chaves for a, p in zip(atual["ALUNO_ID"], atual["PERIODO"])]]
            self._gravar("matricula_periodo", pd.concat([manter, estado], ignore_index=True))

        for nome in ("historico_mudancas", "pendencias"):
            novo = tabelas[nome]
            if not novo.empty:
                self._gravar(nome, pd.concat([self.tabela(nome), novo], ignore_index=True))
        return carga_id
