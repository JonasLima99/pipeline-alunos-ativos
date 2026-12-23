"""Testes das regras R1 a R5 e da anonimização.

Cada teste conta uma história pequena: monta um relatório com poucas linhas
e confere o que a regra deve decidir.
"""
import pandas as pd
import pytest

from anonimizar import anonimizar
from regras import (
    aplicar_regras, categoria_da_linha, classificar_matricula, nivel_do_curso, visao_pessoas,
)

SEGREDO = "segredo-de-teste"
PERIODO = "2026.2"


def linhas(aluno, situacoes, pessoa=None, tipo="GRADUAÇÃO", ano="2026", periodo="2"):
    """Linhas de uma matrícula, uma por situação informada."""
    pessoa = pessoa if pessoa is not None else "P" + aluno[1:]
    return [{
        "ALUNO": aluno, "PESSOA": pessoa, "TIPO_CURSO": tipo, "CURSO": "C01",
        "NOME_CURSO": "Curso Exemplo", "DESC_TURNO": "NOTURNO", "SERIE": "1",
        "ANO_INGRESSO": "2026", "SEM_INGRESSO": "1", "ANO": ano, "PERIODO": periodo,
        "SIT_MATRICULA": s,
    } for s in situacoes]


def rodar(*grupos, periodo=PERIODO):
    bruto = pd.DataFrame([linha for grupo in grupos for linha in grupo])
    return aplicar_regras(bruto, periodo, SEGREDO)


def situacao_de(matriculas, aluno):
    alvo = matriculas[matriculas["ALUNO_ID"] == anonimizar(aluno, SEGREDO, "A")].iloc[0]
    return alvo["SITUACAO_ATUAL"], alvo["SITUACAO_GERAL"]


# ---------------------------------------------------------------- R1 e R2: situação da matrícula

def test_matriculado_com_disciplina_cancelada_continua_ativo():
    m, _ = rodar(linhas("A0001", ["MATRICULADO", "CANCELADO"]))
    assert situacao_de(m, "A0001") == ("Matriculado", "ATIVA")


def test_resultado_dentro_do_periodo_conta_como_ativa():
    m, _ = rodar(linhas("A0001", ["APROVADO", "REP NOTA", "REP FREQ"]))
    assert situacao_de(m, "A0001") == ("Matriculado", "ATIVA")


def test_matricula_so_com_dispensa_e_indeterminada():
    m, _ = rodar(linhas("A0001", ["DISPENSADO", "DISPENSADO"]))
    assert situacao_de(m, "A0001") == ("Indeterminada", "INDETERMINADA")


def test_cancelada_com_disciplina_dispensada_continua_cancelada():
    m, _ = rodar(linhas("A0001", ["CANCELADO", "DISPENSADO"]))
    assert situacao_de(m, "A0001") == ("Cancelada", "CANCELADA")


def test_trancada_conta_como_ativa_mesmo_com_dispensa():
    m, _ = rodar(linhas("A0001", ["TRANCADO"]), linhas("A0002", ["TRANCADO", "DISPENSADO"]))
    assert situacao_de(m, "A0001") == ("Trancado", "ATIVA")
    assert situacao_de(m, "A0002") == ("Trancado", "ATIVA")


def test_pre_matricula_nao_e_ativa_e_tem_situacao_propria():
    m, _ = rodar(linhas("A0001", ["PRE-MATR NAO CONFIRMADO"]))
    assert situacao_de(m, "A0001") == ("Pré-matrícula", "PRE_MATRICULA")


def test_pre_matricula_nao_entra_na_contagem_de_ativas():
    m, _ = rodar(linhas("A0001", ["MATRICULADO"]), linhas("A0002", ["PRE-MATR NAO CONFIRMADO"]))
    assert (m["SITUACAO_GERAL"] == "ATIVA").sum() == 1
    assert (m["SITUACAO_GERAL"] == "PRE_MATRICULA").sum() == 1


def test_situacao_desconhecida_vira_cancelada():
    m, _ = rodar(linhas("A0001", ["SITUACAO NOVA QUE NINGUEM CADASTROU"]))
    assert situacao_de(m, "A0001") == ("Cancelada", "CANCELADA")


def test_espacos_e_minusculas_no_texto_da_situacao_nao_atrapalham():
    m, _ = rodar(linhas("A0001", ["  matriculado "]))
    assert situacao_de(m, "A0001") == ("Matriculado", "ATIVA")


def test_categoria_de_cada_situacao_do_relatorio():
    esperado = {
        "MATRICULADO": "matriculado", "TRANCADO": "trancado",
        "PRE-MATR NAO CONFIRMADO": "pre_matricula", "APROVADO": "resultado",
        "REP FREQ": "resultado", "REP NOTA": "resultado", "DISPENSADO": "dispensado",
        "CANCELADO": "cancelado", "QUALQUER OUTRA": "cancelado",
    }
    for situacao, categoria in esperado.items():
        assert categoria_da_linha(situacao) == categoria


# ---------------------------------------------------------------- R3: prioridade

@pytest.mark.parametrize("categorias, esperado", [
    ({"matriculado", "trancado"}, "Matriculado"),
    ({"trancado", "pre_matricula"}, "Trancado"),
    ({"pre_matricula", "cancelado"}, "Pré-matrícula"),
    ({"cancelado", "dispensado"}, "Cancelada"),
    ({"resultado", "cancelado"}, "Matriculado"),
    ({"dispensado"}, "Indeterminada"),
])
def test_prioridade_entre_situacoes(categorias, esperado):
    assert classificar_matricula(categorias)[0] == esperado


# ---------------------------------------------------------------- R4: matrícula e pessoa

def test_pessoa_com_duas_matriculas_conta_uma_vez_na_visao_de_pessoas():
    m, _ = rodar(
        linhas("A0001", ["MATRICULADO"], pessoa="P0001"),
        linhas("A0002", ["MATRICULADO"], pessoa="P0001"),
        linhas("A0003", ["MATRICULADO"], pessoa="P0002"),
    )
    pessoas = visao_pessoas(m)
    assert (m["SITUACAO_GERAL"] == "ATIVA").sum() == 3   # matrículas ativas
    assert (pessoas["SITUACAO_GERAL"] == "ATIVA").sum() == 2  # pessoas ativas


def test_pessoa_com_uma_matricula_ativa_e_uma_cancelada_e_ativa():
    m, _ = rodar(
        linhas("A0001", ["MATRICULADO"], pessoa="P0001"),
        linhas("A0002", ["CANCELADO"], pessoa="P0001"),
    )
    pessoas = visao_pessoas(m)
    assert pessoas.iloc[0]["SITUACAO_GERAL"] == "ATIVA"


def test_pessoa_so_com_pre_matricula_nao_e_ativa():
    m, _ = rodar(linhas("A0001", ["PRE-MATR NAO CONFIRMADO"], pessoa="P0001"))
    assert visao_pessoas(m).iloc[0]["SITUACAO_GERAL"] == "PRE_MATRICULA"


def test_pessoa_sem_nenhuma_matricula_ativa():
    m, _ = rodar(linhas("A0001", ["CANCELADO"], pessoa="P0001"))
    assert visao_pessoas(m).iloc[0]["SITUACAO_GERAL"] == "SEM_MATRICULA_ATIVA"


def test_uma_linha_por_matricula_e_conta_as_disciplinas():
    m, _ = rodar(linhas("A0001", ["MATRICULADO"] * 5))
    assert len(m) == 1
    assert m.iloc[0]["QTD_DISCIPLINAS"] == 5


# ---------------------------------------------------------------- R5: nada some, tudo vira pendência com motivo

def motivos(pendencias):
    return list(pendencias["MOTIVO"])


def test_linha_de_outro_periodo_vai_para_pendencias():
    m, p = rodar(linhas("A0001", ["APROVADO"], ano="2025", periodo="2"))
    assert m.empty
    assert motivos(p) == ["fora do período de referência"]


def test_tipo_de_curso_desconhecido_vai_para_pendencias():
    m, p = rodar(linhas("A0001", ["MATRICULADO"], tipo="CURSO LIVRE"))
    assert m.empty
    assert motivos(p) == ["tipo de curso desconhecido"]


def test_nivel_fora_do_escopo_da_etapa_1_vai_para_pendencias():
    m, p = rodar(linhas("A0001", ["MATRICULADO"], tipo="MESTRADO PROFISSIONAL"))
    assert m.empty
    assert motivos(p) == ["nível fora do escopo da etapa 1"]


def test_identificador_vazio_vai_para_pendencias():
    m, p = rodar(linhas("A0001", ["MATRICULADO"], pessoa=""))
    assert m.empty
    assert motivos(p) == ["identificador vazio"]


def test_nenhuma_linha_se_perde():
    entrada = [
        linhas("A0001", ["MATRICULADO", "CANCELADO", "DISPENSADO"]),
        linhas("A0002", ["APROVADO"], ano="2025", periodo="2"),
        linhas("A0003", ["MATRICULADO"], tipo="CURSO LIVRE"),
        linhas("A0004", ["MATRICULADO"], pessoa=""),
        linhas("A0005", ["TRANCADO"]),
    ]
    total = sum(len(g) for g in entrada)
    m, p = rodar(*entrada)
    assert m["QTD_DISCIPLINAS"].sum() + len(p) == total


def test_pendencias_nao_guardam_dado_pessoal():
    _, p = rodar(linhas("A0001", ["MATRICULADO"], pessoa=""))
    assert set(p.columns) == {"ALUNO_ID", "PESSOA_ID", "TIPO_CURSO", "CURSO", "PERIODO",
                              "SIT_MATRICULA", "MOTIVO"}


@pytest.mark.parametrize("tipo, esperado", [
    ("GRADUAÇÃO", "graduacao"), ("graduacao", "graduacao"), (" Graduação ", "graduacao"),
    ("ESPECIALIZAÇÃO", "lato_sensu"), ("MESTRADO PROFISSIONAL", "stricto_sensu"),
    ("DOUTORADO", "stricto_sensu"), ("PÓS-GRADUAÇÃO", None), ("CURSO LIVRE", None), ("", None),
])
def test_nivel_do_curso(tipo, esperado):
    assert nivel_do_curso(tipo) == esperado


# ---------------------------------------------------------------- anonimização (D4)

def test_mesma_entrada_gera_o_mesmo_id():
    assert anonimizar("A0001", SEGREDO, "A") == anonimizar("A0001", SEGREDO, "A")


def test_segredo_diferente_gera_id_diferente():
    assert anonimizar("A0001", SEGREDO, "A") != anonimizar("A0001", "outro-segredo", "A")


def test_entradas_diferentes_geram_ids_diferentes():
    assert anonimizar("A0001", SEGREDO) != anonimizar("A0002", SEGREDO)


def test_id_anonimo_nao_contem_o_valor_original():
    assert "0001" not in anonimizar("A0001", SEGREDO, "A")[1:]


def test_nao_anonimiza_valor_nem_segredo_vazio():
    with pytest.raises(ValueError):
        anonimizar("  ", SEGREDO)
    with pytest.raises(ValueError):
        anonimizar("A0001", "")


def test_saida_traz_so_ids_anonimos():
    m, _ = rodar(linhas("A0001", ["MATRICULADO"]))
    assert m.iloc[0]["ALUNO_ID"] != "A0001"
    assert m.iloc[0]["ALUNO_ID"].startswith("A") and len(m.iloc[0]["ALUNO_ID"]) == 17
