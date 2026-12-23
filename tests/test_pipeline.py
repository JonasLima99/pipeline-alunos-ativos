"""Testes da carga completa com os dados fictícios, nos dois destinos."""
import pandas as pd
import pytest

from destinos.arquivos_csv import DestinoCSV
from destinos.sql import DestinoSQL
from gerar_dados_ficticios import gerar
from pipeline import executar

SEGREDO = "segredo-de-teste"


@pytest.fixture(scope="module")
def arquivos(tmp_path_factory):
    return gerar(tmp_path_factory.mktemp("dados"), semente=42)


@pytest.fixture(params=["sql", "csv"])
def destino(request, tmp_path):
    if request.param == "sql":
        return DestinoSQL(f"sqlite:///{tmp_path / 'base.db'}")
    return DestinoCSV(tmp_path / "saida")


def carregar(arquivos, chave, destino, periodo="2026.2", **opcoes):
    return executar(arquivos[chave], periodo, destino, SEGREDO, **opcoes)


def estado(destino):
    return destino.tabela("matricula_periodo").sort_values(["ALUNO_ID", "PERIODO"]).reset_index(drop=True)


def test_primeira_carga_tudo_e_novo(arquivos, destino):
    r = carregar(arquivos, "2026.2_dia1", destino)
    assert r["NOVAS"] > 200 and r["ALTERADAS"] == 0 and r["AUSENTES"] == 0 and r["INALTERADAS"] == 0
    assert len(estado(destino)) == r["NOVAS"]
    assert (destino.tabela("historico_mudancas")["TIPO"] == "NOVA").all()


def test_rodar_o_mesmo_arquivo_duas_vezes_nao_muda_nada(arquivos, destino):
    primeira = carregar(arquivos, "2026.2_dia1", destino, completo=True)
    antes = estado(destino)
    historico_antes = len(destino.tabela("historico_mudancas"))

    segunda = carregar(arquivos, "2026.2_dia1", destino, completo=True)

    assert (segunda["NOVAS"], segunda["ALTERADAS"], segunda["AUSENTES"], segunda["REAPARECERAM"]) == (0, 0, 0, 0)
    assert segunda["INALTERADAS"] == primeira["NOVAS"]
    pd.testing.assert_frame_equal(estado(destino).astype(str), antes.astype(str))
    assert len(destino.tabela("historico_mudancas")) == historico_antes


def test_dia2_completo_acha_um_novo_um_alterado_e_um_ausente(arquivos, destino):
    dia1 = carregar(arquivos, "2026.2_dia1", destino, completo=True)
    dia2 = carregar(arquivos, "2026.2_dia2", destino, completo=True)
    assert (dia2["NOVAS"], dia2["ALTERADAS"], dia2["AUSENTES"], dia2["REAPARECERAM"]) == (1, 1, 1, 0)
    assert dia2["INALTERADAS"] == dia1["NOVAS"] - 2
    e = estado(destino)
    assert len(e) == dia1["NOVAS"] + 1
    assert (e["PRESENCA"] == "AUSENTE").sum() == 1


def test_dia2_parcial_nao_marca_ausente(arquivos, destino):
    carregar(arquivos, "2026.2_dia1", destino, completo=True)
    dia2 = carregar(arquivos, "2026.2_dia2", destino, completo=False)
    assert (dia2["NOVAS"], dia2["ALTERADAS"], dia2["AUSENTES"]) == (1, 1, 0)
    assert (estado(destino)["PRESENCA"] == "AUSENTE").sum() == 0


def test_voltar_ao_dia1_desfaz_as_mudancas_e_registra_tudo(arquivos, destino):
    carregar(arquivos, "2026.2_dia1", destino, completo=True)
    carregar(arquivos, "2026.2_dia2", destino, completo=True)
    volta = carregar(arquivos, "2026.2_dia1", destino, completo=True)
    # o aluno que sumiu reaparece, o que trancou volta, o novo passa a ausente
    assert (volta["REAPARECERAM"], volta["ALTERADAS"], volta["AUSENTES"], volta["NOVAS"]) == (1, 1, 1, 0)
    tipos = destino.tabela("historico_mudancas")["TIPO"].value_counts()
    assert tipos["ALTERADA"] == 2 and tipos["AUSENTE"] == 2 and tipos["REAPARECEU"] == 1


def test_periodo_anterior_nao_e_tocado_por_uma_carga_nova(arquivos, destino):
    carregar(arquivos, "2026.1", destino, periodo="2026.1", completo=True)
    antes = estado(destino)
    antes = antes[antes["PERIODO"] == "2026.1"].reset_index(drop=True)

    carregar(arquivos, "2026.2_dia1", destino, completo=True)
    carregar(arquivos, "2026.2_dia2", destino, completo=True)

    depois = estado(destino)
    depois = depois[depois["PERIODO"] == "2026.1"].reset_index(drop=True)
    pd.testing.assert_frame_equal(depois.astype(str), antes.astype(str))
    assert set(estado(destino)["PERIODO"]) == {"2026.1", "2026.2"}


def test_historico_cresce_so_com_o_que_mudou(arquivos, destino):
    primeira = carregar(arquivos, "2026.2_dia1", destino, completo=True)
    carregar(arquivos, "2026.2_dia2", destino, completo=True)
    assert len(destino.tabela("historico_mudancas")) == primeira["NOVAS"] + 3


def test_cargas_ficam_registradas_com_as_contagens(arquivos, destino):
    carregar(arquivos, "2026.2_dia1", destino)
    carregar(arquivos, "2026.2_dia2", destino, completo=True)
    c = destino.tabela("cargas")
    assert list(c["CARGA_ID"]) == [1, 2]
    assert list(c["COMPLETA"].astype(bool)) == [False, True]
    assert c.loc[1, "AUSENTES"] == 1


def test_pendencias_da_carga_ficam_guardadas_sem_dado_pessoal(arquivos, destino):
    r = carregar(arquivos, "2026.2_dia1", destino)
    p = destino.tabela("pendencias")
    assert len(p) == r["PENDENCIAS"] > 0
    assert (p["CARGA_ID"] == r["CARGA_ID"]).all()
    assert not {"CPF", "NOME_ALUNO", "E_MAIL"} & set(p.columns)


def test_tabelas_nao_guardam_dado_pessoal(arquivos, destino):
    carregar(arquivos, "2026.2_dia1", destino)
    for nome in ("matricula_periodo", "historico_mudancas", "pendencias", "cargas"):
        t = destino.tabela(nome)
        assert not {"CPF", "NOME_ALUNO", "NOME_SOCIAL", "E_MAIL", "TELEFONE", "CELULAR"} & set(t.columns)
        assert "example." not in t.astype(str).to_string()


def test_arquivo_vazio_nao_marca_ninguem_como_ausente(arquivos, destino, tmp_path):
    carregar(arquivos, "2026.2_dia1", destino, completo=True)
    vazio = tmp_path / "vazio.csv"
    vazio.write_text(open(arquivos["2026.2_dia1"], encoding="utf-8-sig").readline(), encoding="utf-8-sig")
    with pytest.raises(ValueError, match="nenhuma matrícula válida"):
        executar(vazio, "2026.2", destino, SEGREDO, completo=True)
    assert (estado(destino)["PRESENCA"] == "AUSENTE").sum() == 0


def arquivo_com_poucos_alunos(arquivos, tmp_path, quantos=5):
    df = pd.read_csv(arquivos["2026.2_dia1"], sep=";", dtype=str, encoding="utf-8-sig", keep_default_na=False)
    pequeno = df[df["ALUNO"].isin(df["ALUNO"].unique()[:quantos])]
    caminho = tmp_path / "pequeno.csv"
    pequeno.to_csv(caminho, sep=";", index=False, encoding="utf-8-sig")
    return caminho


def test_arquivo_errado_que_apagaria_a_base_e_barrado(arquivos, destino, tmp_path):
    carregar(arquivos, "2026.2_dia1", destino, completo=True)
    antes = estado(destino)
    pequeno = arquivo_com_poucos_alunos(arquivos, tmp_path)
    with pytest.raises(ValueError, match="ficariam ausentes"):
        executar(pequeno, "2026.2", destino, SEGREDO, completo=True)
    pd.testing.assert_frame_equal(estado(destino).astype(str), antes.astype(str))


def test_forcar_libera_a_carga_que_marca_muitos_ausentes(arquivos, destino, tmp_path):
    carregar(arquivos, "2026.2_dia1", destino, completo=True)
    pequeno = arquivo_com_poucos_alunos(arquivos, tmp_path)
    r = executar(pequeno, "2026.2", destino, SEGREDO, completo=True, forcar=True)
    assert r["AUSENTES"] > 100


def test_destino_sql_e_csv_chegam_ao_mesmo_resultado(arquivos, tmp_path):
    sql = DestinoSQL(f"sqlite:///{tmp_path / 'b.db'}")
    csv = DestinoCSV(tmp_path / "pasta")
    for d in (sql, csv):
        carregar(arquivos, "2026.2_dia1", d, completo=True)
        carregar(arquivos, "2026.2_dia2", d, completo=True)
    a, b = estado(sql).astype(str), estado(csv).astype(str)
    pd.testing.assert_frame_equal(a[sorted(a.columns)], b[sorted(b.columns)])
    assert len(sql.tabela("historico_mudancas")) == len(csv.tabela("historico_mudancas"))
