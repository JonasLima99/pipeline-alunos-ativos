"""Orquestra uma carga: extrair, aplicar regras, comparar com a base e gravar no destino."""
from datetime import datetime
from pathlib import Path

import pandas as pd

from extrair import hash_do_arquivo, ler_relatorio
from incremental import adicionar_hash, comparar, preparar_gravacao
from regras import aplicar_regras

LIMITE_AUSENTES = 0.5


def executar(caminho, periodo, destino, segredo, completo=False, nivel="graduacao",
             forcar=False, agora=None):
    """Roda uma carga e devolve o resumo com as contagens.

    completo: a carga declara que o arquivo cobre o bloco inteiro (nível + período).
              Só nesse caso quem não aparece é marcado como ausente.
    forcar:   permite marcar mais da metade da base como ausente de uma vez.
    """
    bruto = ler_relatorio(caminho)
    matriculas, pendencias = aplicar_regras(bruto, periodo, segredo)
    matriculas = adicionar_hash(matriculas)
    matriculas["NIVEL"] = nivel

    if completo and matriculas.empty:
        raise ValueError("O arquivo não tem nenhuma matrícula válida. Não vou marcar ninguém como ausente.")

    existentes = destino.estado_do_bloco(nivel, periodo)
    resultado = comparar(matriculas, existentes, completo)

    presentes_antes = int((existentes["PRESENCA"] == "PRESENTE").sum()) if not existentes.empty else 0
    if completo and presentes_antes and len(resultado.ausente) / presentes_antes > LIMITE_AUSENTES and not forcar:
        raise ValueError(
            f"{len(resultado.ausente)} de {presentes_antes} matrículas ficariam ausentes. "
            "Parece arquivo errado ou incompleto. Se estiver certo, rode de novo com forcar."
        )

    data = (agora or datetime.now()).isoformat(timespec="seconds")
    info = {
        "DATA_CARGA": data, "ARQUIVO": Path(caminho).name, "ARQUIVO_HASH": hash_do_arquivo(caminho),
        "NIVEL": nivel, "PERIODO": periodo, "COMPLETA": bool(completo), "LINHAS": int(len(bruto)),
        "PENDENCIAS": int(len(pendencias)), **resultado.contagens(),
    }

    def montar(carga_id):
        tabelas = preparar_gravacao(resultado, carga_id, data, nivel, periodo)
        tabelas["pendencias"] = pendencias.assign(CARGA_ID=carga_id)
        return tabelas

    info["CARGA_ID"] = destino.salvar_carga({k: v for k, v in info.items() if k != "CARGA_ID"}, montar)
    return info
