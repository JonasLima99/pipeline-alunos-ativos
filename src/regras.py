"""Regras de negócio do pipeline de alunos ativos.

Cada trecho aqui segue uma regra do documento regras-e-decisoes.md (R1 a R5).
Este arquivo não lê nem grava arquivos: recebe uma tabela e devolve outra.
Isso deixa as regras fáceis de testar e independentes de onde os dados vão parar.
"""
import unicodedata

import pandas as pd

from anonimizar import anonimizar

# R1: o que cada situação do relatório significa.
# Qualquer situação que não esteja aqui (CANCELADO e outras) vale como "cancelado".
CATEGORIA_POR_SITUACAO = {
    "MATRICULADO": "matriculado",
    "TRANCADO": "trancado",
    "PRE-MATR NAO CONFIRMADO": "pre_matricula",
    "APROVADO": "resultado",
    "REP FREQ": "resultado",
    "REP NOTA": "resultado",
    "DISPENSADO": "dispensado",
}

COLUNAS_MATRICULA = [
    "ALUNO_ID", "PESSOA_ID", "TIPO_CURSO", "CURSO", "NOME_CURSO", "DESC_TURNO",
    "SERIE", "ANO_INGRESSO", "SEM_INGRESSO", "PERIODO", "PERIODO_INGRESSO",
    "SITUACAO_ATUAL", "SITUACAO_GERAL", "QTD_DISCIPLINAS",
]


def limpar(valor):
    """Texto sem espaços nas pontas. Vazio ou nulo vira texto vazio."""
    return "" if pd.isna(valor) else str(valor).strip()


def texto(valor):
    """Igual a limpar, mas em maiúsculas. Usado para comparar situações."""
    return limpar(valor).upper()


def sem_acento(valor):
    return "".join(c for c in unicodedata.normalize("NFD", valor) if unicodedata.category(c) != "Mn")


def nivel_do_curso(tipo_curso):
    """Devolve graduacao, lato_sensu ou stricto_sensu. Tipo desconhecido devolve None."""
    t = sem_acento(texto(tipo_curso))
    if t.startswith("GRADUACAO"):
        return "graduacao"
    if t.startswith("ESPECIALIZACAO"):
        return "lato_sensu"
    if t.startswith(("MESTRADO", "DOUTORADO")):
        return "stricto_sensu"
    return None


def categoria_da_linha(situacao):
    """R1: traduz a situação de uma linha (uma disciplina) para uma categoria."""
    return CATEGORIA_POR_SITUACAO.get(texto(situacao), "cancelado")


def classificar_matricula(categorias):
    """R2 e R3: decide a situação da matrícula olhando todas as linhas dela juntas.

    Devolve (rótulo, situação geral). A ordem dos ifs é a prioridade da R3:
    Matriculado, Trancado, Pré-matrícula, Cancelada e, por último, Indeterminada.
    A pré-matrícula não é matrícula ativa: é um lead que ainda precisa pagar ou
    entregar documento. Por isso tem situação geral própria (PRE_MATRICULA).
    """
    if "matriculado" in categorias or "resultado" in categorias:
        return "Matriculado", "ATIVA"
    if "trancado" in categorias:
        return "Trancado", "ATIVA"
    if "pre_matricula" in categorias:
        return "Pré-matrícula", "PRE_MATRICULA"
    if "cancelado" in categorias:
        return "Cancelada", "CANCELADA"
    # só sobrou DISPENSADO, que não prova nada sobre a matrícula (D9)
    return "Indeterminada", "INDETERMINADA"


def aplicar_regras(bruto, periodo_ref, segredo):
    """Recebe o relatório bruto e devolve (matriculas, pendencias).

    - matriculas: uma linha por matrícula, já classificada e com IDs anônimos.
    - pendencias: toda linha que não entrou na classificação, com o motivo (R5).
    Nenhuma linha some: cada linha de entrada cai em um dos dois lados.
    """
    df = bruto.copy()
    for coluna in ("ALUNO", "PESSOA", "ANO", "PERIODO"):
        df[coluna] = df[coluna].map(limpar)
    df["SIT_MATRICULA"] = df["SIT_MATRICULA"].map(texto)
    df["NIVEL"] = df["TIPO_CURSO"].map(nivel_do_curso)
    df["PERIODO_LINHA"] = df["ANO"] + "." + df["PERIODO"]

    # R5: a primeira condição da lista que se aplica define o motivo.
    # A lista é percorrida de trás para frente para a primeira ter a palavra final.
    condicoes = [
        ("identificador vazio", (df["ALUNO"] == "") | (df["PESSOA"] == "")),
        ("tipo de curso desconhecido", df["NIVEL"].isna()),
        ("nível fora do escopo da etapa 1", df["NIVEL"].notna() & (df["NIVEL"] != "graduacao")),
        ("fora do período de referência", df["PERIODO_LINHA"] != periodo_ref),
    ]
    df["MOTIVO"] = ""
    for motivo, mascara in reversed(condicoes):
        df.loc[mascara, "MOTIVO"] = motivo

    pendencias = _montar_pendencias(df[df["MOTIVO"] != ""], segredo)
    matriculas = _montar_matriculas(df[df["MOTIVO"] == ""], periodo_ref, segredo)
    return matriculas, pendencias


def _id_anonimo(valor, segredo, prefixo):
    return anonimizar(valor, segredo, prefixo) if valor else ""


def _montar_pendencias(linhas, segredo):
    # Guarda só o necessário para investigar: nada de nome, CPF ou contato.
    return pd.DataFrame({
        "ALUNO_ID": [_id_anonimo(v, segredo, "A") for v in linhas["ALUNO"]],
        "PESSOA_ID": [_id_anonimo(v, segredo, "P") for v in linhas["PESSOA"]],
        "TIPO_CURSO": linhas["TIPO_CURSO"].values,
        "CURSO": linhas["CURSO"].values,
        "PERIODO": linhas["PERIODO_LINHA"].values,
        "SIT_MATRICULA": linhas["SIT_MATRICULA"].values,
        "MOTIVO": linhas["MOTIVO"].values,
    })


def _montar_matriculas(linhas, periodo_ref, segredo):
    if linhas.empty:
        return pd.DataFrame(columns=COLUNAS_MATRICULA)

    linhas = linhas.assign(CATEGORIA=linhas["SIT_MATRICULA"].map(categoria_da_linha))

    # Para cada matrícula, quais categorias aparecem entre as linhas dela.
    presenca = pd.crosstab(linhas["ALUNO"], linhas["CATEGORIA"]) > 0
    situacoes = presenca.apply(
        lambda l: classificar_matricula(set(l.index[l.values])), axis=1, result_type="expand"
    )
    situacoes.columns = ["SITUACAO_ATUAL", "SITUACAO_GERAL"]

    dados_do_curso = linhas.groupby("ALUNO").first()
    qtd_disciplinas = linhas.groupby("ALUNO").size().rename("QTD_DISCIPLINAS")
    m = dados_do_curso.join(situacoes).join(qtd_disciplinas).reset_index()

    m["ALUNO_ID"] = [anonimizar(v, segredo, "A") for v in m["ALUNO"]]
    m["PESSOA_ID"] = [anonimizar(v, segredo, "P") for v in m["PESSOA"]]
    m["PERIODO"] = periodo_ref
    m["PERIODO_INGRESSO"] = m["ANO_INGRESSO"].astype(str) + "." + m["SEM_INGRESSO"].astype(str)
    return m[COLUNAS_MATRICULA]


def visao_pessoas(matriculas):
    """R4: uma linha por pessoa.

    ATIVA se tiver ao menos uma matrícula ativa. Se não tiver, mas tiver uma
    pré-matrícula, PRE_MATRICULA. Caso contrário, SEM_MATRICULA_ATIVA.
    """
    def situacao(geral):
        if (geral == "ATIVA").any():
            return "ATIVA"
        if (geral == "PRE_MATRICULA").any():
            return "PRE_MATRICULA"
        return "SEM_MATRICULA_ATIVA"

    pessoas = matriculas.groupby("PESSOA_ID")["SITUACAO_GERAL"].agg(situacao)
    return pessoas.reset_index()
