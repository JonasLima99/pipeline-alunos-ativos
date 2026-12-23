"""Carga incremental (regra R7): compara o que chegou com o que já está guardado.

Este arquivo só compara e monta tabelas. Quem grava é o destino (pasta destinos).
Cada matrícula do arquivo cai em exatamente um destes resultados:

    NOVA         a chave (matrícula + período) não existe na base
    ALTERADA     existe e alguma coluna que importa mudou
    INALTERADA   existe e nada mudou (nada é gravado)
    REAPARECEU   estava marcada como ausente e voltou a aparecer

E, se a carga declarar que cobre o bloco inteiro:

    AUSENTE      estava presente na base e não veio no arquivo

Nada é apagado: a matrícula ausente continua na base, só muda de marca.
"""
import hashlib
from dataclasses import dataclass

import pandas as pd

from regras import COLUNAS_MATRICULA

# Só estas colunas entram na impressão digital: se alguma mudar, a linha mudou.
COLUNAS_HASH = [
    "PESSOA_ID", "TIPO_CURSO", "CURSO", "NOME_CURSO", "DESC_TURNO", "SERIE",
    "ANO_INGRESSO", "SEM_INGRESSO", "SITUACAO_ATUAL", "SITUACAO_GERAL", "QTD_DISCIPLINAS",
]
SEPARADOR = "\x1f"

COLUNAS_TABELA = COLUNAS_MATRICULA + [
    "NIVEL", "HASH_LINHA", "PRESENCA", "PRIMEIRA_CARGA", "ULTIMA_CARGA",
]
COLUNAS_HISTORICO = [
    "CARGA_ID", "DATA_CARGA", "NIVEL", "PERIODO", "ALUNO_ID", "TIPO",
    "SITUACAO_ANTES", "SITUACAO_DEPOIS", "HASH_ANTES", "HASH_DEPOIS",
]
COLUNAS_ESTADO = ["ALUNO_ID", "HASH_LINHA", "PRESENCA", "SITUACAO_ATUAL", "PRIMEIRA_CARGA"]


def adicionar_hash(matriculas):
    df = matriculas.copy()
    if df.empty:
        df["HASH_LINHA"] = pd.Series(dtype=str)
        return df
    textos = df[COLUNAS_HASH].astype(str).apply(lambda linha: SEPARADOR.join(linha), axis=1)
    df["HASH_LINHA"] = [hashlib.sha256(t.encode("utf-8")).hexdigest()[:32] for t in textos]
    return df


@dataclass
class Resultado:
    nova: pd.DataFrame
    alterada: pd.DataFrame
    inalterada: pd.DataFrame
    reapareceu: pd.DataFrame
    ausente: pd.DataFrame

    def contagens(self):
        return {
            "NOVAS": len(self.nova), "ALTERADAS": len(self.alterada),
            "INALTERADAS": len(self.inalterada), "REAPARECERAM": len(self.reapareceu),
            "AUSENTES": len(self.ausente),
        }


def comparar(novas, existentes, completo=False):
    """Compara as matrículas do arquivo com o estado guardado do bloco (nível + período)."""
    if existentes is None or existentes.empty:
        existentes = pd.DataFrame(columns=COLUNAS_TABELA)

    anterior = existentes[COLUNAS_ESTADO].rename(columns={
        "HASH_LINHA": "HASH_ANTES", "PRESENCA": "PRESENCA_ANTES",
        "SITUACAO_ATUAL": "SITUACAO_ANTES", "PRIMEIRA_CARGA": "PRIMEIRA_CARGA_ANTES",
    })
    junto = novas.merge(anterior, on="ALUNO_ID", how="left")

    ja_existia = junto["HASH_ANTES"].notna()
    nova = junto[~ja_existia]
    voltou = junto[ja_existia & (junto["PRESENCA_ANTES"] == "AUSENTE")]
    presentes = junto[ja_existia & (junto["PRESENCA_ANTES"] == "PRESENTE")]
    mudou = presentes["HASH_LINHA"] != presentes["HASH_ANTES"]

    if completo:
        sumiu = existentes[
            (existentes["PRESENCA"] == "PRESENTE") & ~existentes["ALUNO_ID"].isin(novas["ALUNO_ID"])
        ]
    else:
        sumiu = existentes.iloc[0:0]

    return Resultado(nova=nova, alterada=presentes[mudou], inalterada=presentes[~mudou],
                     reapareceu=voltou, ausente=sumiu)


def preparar_gravacao(resultado, carga_id, data, nivel, periodo):
    """Monta as linhas que o destino precisa gravar: estado atual e histórico de mudanças."""
    escrever = []

    def com_marcas(df, primeira):
        out = df[COLUNAS_MATRICULA + ["HASH_LINHA"]].copy()
        out["NIVEL"] = nivel
        out["PRESENCA"] = "PRESENTE"
        out["PRIMEIRA_CARGA"] = primeira
        out["ULTIMA_CARGA"] = carga_id
        return out

    if not resultado.nova.empty:
        escrever.append(com_marcas(resultado.nova, carga_id))
    for df in (resultado.alterada, resultado.reapareceu):
        if not df.empty:
            escrever.append(com_marcas(df, df["PRIMEIRA_CARGA_ANTES"].astype(int).values))
    if not resultado.ausente.empty:
        ausentes = resultado.ausente[COLUNAS_TABELA].copy()
        ausentes["PRESENCA"] = "AUSENTE"
        ausentes["ULTIMA_CARGA"] = carga_id
        escrever.append(ausentes)

    estado = pd.concat(escrever, ignore_index=True)[COLUNAS_TABELA] if escrever else pd.DataFrame(columns=COLUNAS_TABELA)

    eventos = []

    def evento(df, tipo, antes, depois, hash_antes, hash_depois):
        if df.empty:
            return
        eventos.append(pd.DataFrame({
            "CARGA_ID": carga_id, "DATA_CARGA": data, "NIVEL": nivel, "PERIODO": periodo,
            "ALUNO_ID": df["ALUNO_ID"].values, "TIPO": tipo,
            "SITUACAO_ANTES": antes, "SITUACAO_DEPOIS": depois,
            "HASH_ANTES": hash_antes, "HASH_DEPOIS": hash_depois,
        }))

    r = resultado
    evento(r.nova, "NOVA", None, r.nova["SITUACAO_ATUAL"].values, None, r.nova["HASH_LINHA"].values)
    evento(r.alterada, "ALTERADA", r.alterada["SITUACAO_ANTES"].values, r.alterada["SITUACAO_ATUAL"].values,
           r.alterada["HASH_ANTES"].values, r.alterada["HASH_LINHA"].values)
    evento(r.reapareceu, "REAPARECEU", r.reapareceu["SITUACAO_ANTES"].values, r.reapareceu["SITUACAO_ATUAL"].values,
           r.reapareceu["HASH_ANTES"].values, r.reapareceu["HASH_LINHA"].values)
    evento(r.ausente, "AUSENTE", r.ausente["SITUACAO_ATUAL"].values, None, r.ausente["HASH_LINHA"].values, None)

    historico = pd.concat(eventos, ignore_index=True)[COLUNAS_HISTORICO] if eventos else pd.DataFrame(columns=COLUNAS_HISTORICO)
    return {"matricula_periodo": estado, "historico_mudancas": historico}
