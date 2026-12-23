"""Destino SQL. O mesmo código serve para SQLite e PostgreSQL: só muda a URL.

    sqlite:///base.db
    postgresql+psycopg2://usuario:senha@servidor/banco   (a senha vem do ambiente, nunca do código)
"""
import pandas as pd
from sqlalchemy import (
    Boolean, Column, Integer, MetaData, String, Table, create_engine, delete, insert, select,
)

from incremental import COLUNAS_HISTORICO, COLUNAS_TABELA

metadata = MetaData()

matricula_periodo = Table(
    "matricula_periodo", metadata,
    Column("ALUNO_ID", String(40), primary_key=True),
    Column("PERIODO", String(10), primary_key=True),
    Column("NIVEL", String(20), nullable=False),
    Column("PESSOA_ID", String(40), nullable=False),
    Column("TIPO_CURSO", String(60)),
    Column("CURSO", String(20)),
    Column("NOME_CURSO", String(120)),
    Column("DESC_TURNO", String(30)),
    Column("SERIE", String(10)),
    Column("ANO_INGRESSO", String(10)),
    Column("SEM_INGRESSO", String(10)),
    Column("PERIODO_INGRESSO", String(12)),
    Column("SITUACAO_ATUAL", String(30)),
    Column("SITUACAO_GERAL", String(30)),
    Column("QTD_DISCIPLINAS", Integer),
    Column("HASH_LINHA", String(64), nullable=False),
    Column("PRESENCA", String(10), nullable=False),
    Column("PRIMEIRA_CARGA", Integer, nullable=False),
    Column("ULTIMA_CARGA", Integer, nullable=False),
)

cargas = Table(
    "cargas", metadata,
    Column("CARGA_ID", Integer, primary_key=True, autoincrement=True),
    Column("DATA_CARGA", String(30)),
    Column("ARQUIVO", String(255)),
    Column("ARQUIVO_HASH", String(64)),
    Column("NIVEL", String(20)),
    Column("PERIODO", String(10)),
    Column("COMPLETA", Boolean),
    Column("LINHAS", Integer),
    Column("NOVAS", Integer),
    Column("ALTERADAS", Integer),
    Column("INALTERADAS", Integer),
    Column("REAPARECERAM", Integer),
    Column("AUSENTES", Integer),
    Column("PENDENCIAS", Integer),
)

historico_mudancas = Table(
    "historico_mudancas", metadata,
    Column("ID", Integer, primary_key=True, autoincrement=True),
    Column("CARGA_ID", Integer, nullable=False),
    Column("DATA_CARGA", String(30)),
    Column("NIVEL", String(20)),
    Column("PERIODO", String(10)),
    Column("ALUNO_ID", String(40)),
    Column("TIPO", String(15)),
    Column("SITUACAO_ANTES", String(30)),
    Column("SITUACAO_DEPOIS", String(30)),
    Column("HASH_ANTES", String(64)),
    Column("HASH_DEPOIS", String(64)),
)

pendencias = Table(
    "pendencias", metadata,
    Column("ID", Integer, primary_key=True, autoincrement=True),
    Column("CARGA_ID", Integer, nullable=False),
    Column("ALUNO_ID", String(40)),
    Column("PESSOA_ID", String(40)),
    Column("TIPO_CURSO", String(60)),
    Column("CURSO", String(20)),
    Column("PERIODO", String(10)),
    Column("SIT_MATRICULA", String(60)),
    Column("MOTIVO", String(60)),
)

LOTE = 500


def _registros(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


class DestinoSQL:
    def __init__(self, url):
        self.engine = create_engine(url)
        metadata.create_all(self.engine)

    def estado_do_bloco(self, nivel, periodo):
        consulta = select(matricula_periodo).where(
            matricula_periodo.c.NIVEL == nivel, matricula_periodo.c.PERIODO == periodo
        )
        with self.engine.connect() as con:
            df = pd.read_sql(consulta, con)
        return df[COLUNAS_TABELA]

    def salvar_carga(self, info, montar_tabelas):
        """Grava a carga inteira numa transação só: ou entra tudo, ou nada."""
        with self.engine.begin() as con:
            carga_id = con.execute(insert(cargas).values(**info)).inserted_primary_key[0]
            tabelas = montar_tabelas(carga_id)

            estado = tabelas["matricula_periodo"]
            if not estado.empty:
                chaves = estado["ALUNO_ID"].tolist()
                for i in range(0, len(chaves), LOTE):
                    con.execute(delete(matricula_periodo).where(
                        matricula_periodo.c.PERIODO == info["PERIODO"],
                        matricula_periodo.c.ALUNO_ID.in_(chaves[i:i + LOTE]),
                    ))
                con.execute(insert(matricula_periodo), _registros(estado))

            for nome, tabela in (("historico_mudancas", historico_mudancas), ("pendencias", pendencias)):
                df = tabelas[nome]
                if not df.empty:
                    con.execute(insert(tabela), _registros(df))
        return carga_id

    def tabela(self, nome):
        with self.engine.connect() as con:
            return pd.read_sql(select(metadata.tables[nome]), con)
