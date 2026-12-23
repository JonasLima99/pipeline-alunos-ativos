"""Testes do gerador de dados fictícios e das regras aplicadas a esses dados."""
import hashlib
import re

import pandas as pd
import pytest

from gerar_dados_ficticios import COLUNAS, cpf_valido, gerar
from regras import aplicar_regras, visao_pessoas

SEGREDO = "segredo-de-teste"


def ler(caminho):
    return pd.read_csv(caminho, sep=";", dtype=str, encoding="utf-8-sig", keep_default_na=False)


def hash_do_arquivo(caminho):
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def arquivos(tmp_path_factory):
    return gerar(tmp_path_factory.mktemp("dados"), semente=42)


@pytest.fixture(scope="module")
def dia1(arquivos):
    return ler(arquivos["2026.2_dia1"])


@pytest.fixture(scope="module")
def dia2(arquivos):
    return ler(arquivos["2026.2_dia2"])


# ---------------------------------------------------------------- o gerador

def test_estrutura_de_41_colunas_na_mesma_ordem(arquivos):
    for caminho in arquivos.values():
        assert list(ler(caminho).columns) == COLUNAS
    assert len(COLUNAS) == 41


def test_mesma_semente_gera_os_mesmos_arquivos(arquivos, tmp_path):
    outros = gerar(tmp_path / "repetido", semente=42)
    for chave in arquivos:
        assert hash_do_arquivo(arquivos[chave]) == hash_do_arquivo(outros[chave])


def test_semente_diferente_gera_dados_diferentes(arquivos, tmp_path):
    outros = gerar(tmp_path / "outra", semente=7)
    assert hash_do_arquivo(arquivos["2026.2_dia1"]) != hash_do_arquivo(outros["2026.2_dia1"])


def test_todos_os_dados_sao_inventados(arquivos):
    for caminho in arquivos.values():
        df = ler(caminho)
        cpfs = df.loc[df["CPF"] != "", "CPF"]
        assert not any(cpf_valido(c) for c in cpfs), "CPF válido poderia ser de gente real"
        assert df["E_MAIL"].str.endswith("@example.com").all()
        assert df["E_MAIL_INTERNO"].str.endswith("@example.org").all()
        assert df["NOME_ALUNO"].str.fullmatch(r"Aluno \d{4}").all()
        assert df["ALUNO"].str.fullmatch(r"A\d{4}").all()
        assert df.loc[df["PESSOA"] != "", "PESSOA"].str.fullmatch(r"P\d{4}").all()


def test_periodos_encerrados_nao_tem_matriculado(arquivos):
    for chave in ("2025.2", "2026.1"):
        sits = set(ler(arquivos[chave])["SIT_MATRICULA"])
        assert "MATRICULADO" not in sits
        assert {"APROVADO", "DISPENSADO"} <= sits


def test_periodo_atual_tem_matriculado(dia1):
    assert "MATRICULADO" in set(dia1["SIT_MATRICULA"])


def test_casos_dificeis_estao_presentes_no_dia1(dia1):
    assert "CURSO LIVRE" in set(dia1["TIPO_CURSO"])
    assert "MESTRADO PROFISSIONAL" in set(dia1["TIPO_CURSO"])
    assert (dia1["PESSOA"] == "").any()
    assert ((dia1["ANO"] == "2025") & (dia1["PERIODO"] == "2")).any()

    sits_por_aluno = dia1.groupby("ALUNO")["SIT_MATRICULA"].agg(set)
    assert (sits_por_aluno == {"DISPENSADO"}).any()
    assert (sits_por_aluno == {"CANCELADO", "DISPENSADO"}).any()
    assert (sits_por_aluno == {"TRANCADO", "DISPENSADO"}).any()

    alunos_por_pessoa = dia1[dia1["PESSOA"] != ""].groupby("PESSOA")["ALUNO"].nunique()
    assert (alunos_por_pessoa >= 2).any()


def test_dia2_tem_um_novo_uma_mudanca_e_um_ausente(dia1, dia2):
    antes, depois = set(dia1["ALUNO"]), set(dia2["ALUNO"])
    assert len(depois - antes) == 1   # aluno novo
    assert len(antes - depois) == 1   # aluno que sumiu do arquivo

    sits1 = dia1.groupby("ALUNO")["SIT_MATRICULA"].agg(lambda s: tuple(sorted(s)))
    sits2 = dia2.groupby("ALUNO")["SIT_MATRICULA"].agg(lambda s: tuple(sorted(s)))
    comuns = antes & depois
    mudaram = [a for a in comuns if sits1[a] != sits2[a]]
    assert len(mudaram) == 1          # aluno que mudou de situação


# ---------------------------------------------------------------- as regras sobre esses dados

def test_regras_no_dia1_nao_perdem_nenhuma_linha(dia1):
    matriculas, pendencias = aplicar_regras(dia1, "2026.2", SEGREDO)
    assert matriculas["QTD_DISCIPLINAS"].sum() + len(pendencias) == len(dia1)


def test_regras_no_dia1_registram_os_quatro_motivos(dia1):
    _, pendencias = aplicar_regras(dia1, "2026.2", SEGREDO)
    assert set(pendencias["MOTIVO"]) == {
        "identificador vazio", "tipo de curso desconhecido",
        "nível fora do escopo da etapa 1", "fora do período de referência",
    }


def test_regras_no_dia1_encontram_as_tres_situacoes_gerais(dia1):
    matriculas, _ = aplicar_regras(dia1, "2026.2", SEGREDO)
    assert {"ATIVA", "CANCELADA", "INDETERMINADA"} <= set(matriculas["SITUACAO_GERAL"])
    assert {"Matriculado", "Trancado", "Cancelada", "Indeterminada"} <= set(matriculas["SITUACAO_ATUAL"])


def test_matriculas_ativas_e_pessoas_ativas_dao_numeros_diferentes(dia1):
    matriculas, _ = aplicar_regras(dia1, "2026.2", SEGREDO)
    ativas = (matriculas["SITUACAO_GERAL"] == "ATIVA").sum()
    pessoas_ativas = (visao_pessoas(matriculas)["SITUACAO_GERAL"] == "ATIVA").sum()
    assert pessoas_ativas < ativas


def test_saida_das_regras_nao_tem_dado_pessoal(dia1):
    matriculas, pendencias = aplicar_regras(dia1, "2026.2", SEGREDO)
    proibidas = {"CPF", "NOME_ALUNO", "NOME_SOCIAL", "E_MAIL", "E_MAIL_INTERNO", "MAILBOX",
                 "TELEFONE", "CELULAR", "INADIMPLENTE"}
    for tabela in (matriculas, pendencias):
        assert not proibidas & set(tabela.columns)
        texto = tabela.astype(str).to_string()
        assert "example." not in texto
        assert not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", texto)
