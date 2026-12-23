"""Testes da comparação (R7) sem banco: só tabelas em memória."""
import pandas as pd
import pytest

from incremental import COLUNAS_TABELA, adicionar_hash, comparar, preparar_gravacao
from regras import COLUNAS_MATRICULA


def matricula(aluno, situacao="Matriculado", geral="ATIVA", qtd=5):
    return {
        "ALUNO_ID": aluno, "PESSOA_ID": "P" + aluno, "TIPO_CURSO": "GRADUAÇÃO", "CURSO": "C01",
        "NOME_CURSO": "Curso Exemplo", "DESC_TURNO": "NOTURNO", "SERIE": "1", "ANO_INGRESSO": "2026",
        "SEM_INGRESSO": "1", "PERIODO": "2026.2", "PERIODO_INGRESSO": "2026.1",
        "SITUACAO_ATUAL": situacao, "SITUACAO_GERAL": geral, "QTD_DISCIPLINAS": qtd,
    }


def chegada(*linhas):
    return adicionar_hash(pd.DataFrame(list(linhas), columns=COLUNAS_MATRICULA))


def guardado(*linhas, presenca="PRESENTE"):
    """Estado da base como ficaria depois de uma carga com essas matrículas."""
    df = chegada(*linhas)
    df["NIVEL"] = "graduacao"
    df["PRESENCA"] = presenca
    df["PRIMEIRA_CARGA"] = 1
    df["ULTIMA_CARGA"] = 1
    return df[COLUNAS_TABELA]


def test_hash_igual_para_dados_iguais_e_diferente_se_algo_muda():
    a = chegada(matricula("A1"))["HASH_LINHA"][0]
    assert a == chegada(matricula("A1"))["HASH_LINHA"][0]
    assert a != chegada(matricula("A1", situacao="Trancado"))["HASH_LINHA"][0]
    assert a != chegada(matricula("A1", qtd=6))["HASH_LINHA"][0]


def test_base_vazia_tudo_e_novo():
    r = comparar(chegada(matricula("A1"), matricula("A2")), None)
    assert r.contagens() == {"NOVAS": 2, "ALTERADAS": 0, "INALTERADAS": 0, "REAPARECERAM": 0, "AUSENTES": 0}


def test_novo_alterado_e_inalterado():
    base = guardado(matricula("A1"), matricula("A2"))
    r = comparar(chegada(matricula("A1"), matricula("A2", situacao="Trancado"), matricula("A3")), base)
    assert list(r.nova["ALUNO_ID"]) == ["A3"]
    assert list(r.alterada["ALUNO_ID"]) == ["A2"]
    assert list(r.inalterada["ALUNO_ID"]) == ["A1"]


def test_ausente_so_quando_a_carga_cobre_o_bloco_inteiro():
    base = guardado(matricula("A1"), matricula("A2"))
    parcial = comparar(chegada(matricula("A1")), base, completo=False)
    completa = comparar(chegada(matricula("A1")), base, completo=True)
    assert len(parcial.ausente) == 0
    assert list(completa.ausente["ALUNO_ID"]) == ["A2"]


def test_ausente_nao_e_marcado_duas_vezes():
    base = guardado(matricula("A1"), matricula("A2"), presenca="AUSENTE")
    r = comparar(chegada(), base, completo=True)
    assert len(r.ausente) == 0


def test_quem_estava_ausente_e_volta_reaparece():
    base = guardado(matricula("A1"), presenca="AUSENTE")
    r = comparar(chegada(matricula("A1")), base, completo=True)
    assert list(r.reapareceu["ALUNO_ID"]) == ["A1"]
    assert len(r.inalterada) == 0


def test_historico_registra_antes_e_depois():
    base = guardado(matricula("A1"), matricula("A2"))
    r = comparar(chegada(matricula("A1", situacao="Trancado"), matricula("A3")), base, completo=True)
    t = preparar_gravacao(r, carga_id=2, data="2026-12-23T10:00:00", nivel="graduacao", periodo="2026.2")
    h = t["historico_mudancas"].set_index("ALUNO_ID")
    assert h.loc["A1", "TIPO"] == "ALTERADA"
    assert (h.loc["A1", "SITUACAO_ANTES"], h.loc["A1", "SITUACAO_DEPOIS"]) == ("Matriculado", "Trancado")
    assert h.loc["A3", "TIPO"] == "NOVA"
    assert h.loc["A2", "TIPO"] == "AUSENTE"


def test_alterada_mantem_a_primeira_carga_e_atualiza_a_ultima():
    base = guardado(matricula("A1"))
    r = comparar(chegada(matricula("A1", situacao="Trancado")), base)
    e = preparar_gravacao(r, 7, "d", "graduacao", "2026.2")["matricula_periodo"].iloc[0]
    assert (e["PRIMEIRA_CARGA"], e["ULTIMA_CARGA"], e["PRESENCA"]) == (1, 7, "PRESENTE")


def test_inalterada_nao_grava_nada():
    base = guardado(matricula("A1"))
    r = comparar(chegada(matricula("A1")), base)
    t = preparar_gravacao(r, 2, "d", "graduacao", "2026.2")
    assert t["matricula_periodo"].empty and t["historico_mudancas"].empty
