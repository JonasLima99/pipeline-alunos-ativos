"""Testes da leitura do .env na linha de comando."""
import os

from main import carregar_env


def test_le_o_segredo_do_arquivo_env(tmp_path, monkeypatch):
    monkeypatch.delenv("PIPELINE_SEGREDO", raising=False)
    env = tmp_path / ".env"
    env.write_text("# comentario\nPIPELINE_SEGREDO=\"abc123\"\n", encoding="utf-8")
    carregar_env(env)
    assert os.environ["PIPELINE_SEGREDO"] == "abc123"


def test_variavel_do_terminal_tem_prioridade(tmp_path, monkeypatch):
    monkeypatch.setenv("PIPELINE_SEGREDO", "do-terminal")
    env = tmp_path / ".env"
    env.write_text("PIPELINE_SEGREDO=do-arquivo\n", encoding="utf-8")
    carregar_env(env)
    assert os.environ["PIPELINE_SEGREDO"] == "do-terminal"


def test_env_vazio_ou_ausente_nao_define_nada(tmp_path, monkeypatch):
    monkeypatch.delenv("PIPELINE_SEGREDO", raising=False)
    carregar_env(tmp_path / "nao_existe.env")
    (tmp_path / ".env").write_text("PIPELINE_SEGREDO=\n", encoding="utf-8")
    carregar_env(tmp_path / ".env")
    assert "PIPELINE_SEGREDO" not in os.environ
