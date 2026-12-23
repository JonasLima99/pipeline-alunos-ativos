"""Gera relatórios fictícios de alunos por disciplina, na estrutura do relatório real.

Nenhum registro real é usado, nem anonimizado. Os valores são inventados e padronizados:
    matrícula A0001, pessoa P0001, nome "Aluno 0001",
    CPF com dígito verificador inválido, e-mail em domínio reservado (example.com).

As proporções de trancamento, cancelamento e saída abaixo são provisórias.
A ideia é calibrá-las depois com estatísticas públicas do Censo da Educação Superior (Inep).

Arquivos gerados:
    relatorio_2025_2.csv        período já encerrado
    relatorio_2026_1.csv        período já encerrado
    relatorio_2026_2_dia1.csv   período atual, com casos difíceis de propósito
    relatorio_2026_2_dia2.csv   o dia seguinte: 1 aluno novo, 1 mudança de situação, 1 aluno ausente

Uso:
    python tools/gerar_dados_ficticios.py --destino dados_exemplo --semente 42
"""
import argparse
import random
from pathlib import Path

import pandas as pd

COLUNAS = [
    "ALUNO", "NOME_ALUNO", "NOME_SOCIAL", "PESSOA", "CPF", "MAILBOX", "E_MAIL", "E_MAIL_INTERNO",
    "DDD_FONE", "TELEFONE", "DDD_FONE_CELULAR", "CELULAR", "TIPO_CURSO", "ANO_INGRESSO",
    "SEM_INGRESSO", "CURSO", "NOME_CURSO", "TURNO", "DESC_TURNO", "CURRICULO", "SERIE",
    "UNIDADE_ENSINO", "NOME_UE", "UNIDADE_FISICA", "NOME_UF", "TURMA_PREF", "ANO", "PERIODO",
    "DISCIPLINA", "NOME_DISCIPLINA", "TURMA", "SIT_MATRICULA", "DT_MATRICULA",
    "PRE_MATR_CONFIRMADA", "DT_CONFIRMACAO_PRE_MTR", "PRE_MATR_ALOCADA", "TIPO_INGRESSO",
    "DT_VENC_BOL_PRIMEIRO_SEMESTRE", "DT_VENC_BOL_SEGUNDO_SEMESTRE", "DT_CANCEL_MATR",
    "INADIMPLENTE",
]

PERIODOS = ["2025.2", "2026.1", "2026.2"]
PERIODO_ATUAL = PERIODOS[-1]  # os anteriores são períodos encerrados

CURSOS = [("C01", "Administração"), ("C02", "Ciência de Dados"),
          ("C03", "Design Digital"), ("C04", "Engenharia de Software")]
TURNOS = [("I", "INTEGRAL"), ("N", "NOTURNO"), ("E", "EAD")]
TIPOS_INGRESSO = ["Vestibular", "ENEM", "Transferencia", "Portador_Curso_Super"]
DISCIPLINAS = [(f"D{i:02d}", f"Disciplina Exemplo {i:02d}") for i in range(1, 13)]

N_INICIAL = 250
SEMESTRES_DO_CURSO = 8

# Proporções provisórias (a calibrar com estatísticas públicas do Inep)
P_ESTADO_INICIAL = [("ativa", 0.93), ("trancada", 0.04), ("cancelada", 0.03)]
P_DE_ATIVA = [("ativa", 0.91), ("trancada", 0.04), ("cancelada", 0.03), ("fora", 0.02)]
P_DE_TRANCADA = [("ativa", 0.50), ("trancada", 0.30), ("cancelada", 0.20)]
TAXA_INGRESSANTES = 0.12
P_PRE_MATRICULA = 0.05


# ---------------------------------------------------------------- utilidades

def sorteia(rng, opcoes):
    """Escolhe um nome de uma lista [(nome, probabilidade), ...]."""
    r = rng.random()
    acumulado = 0.0
    for nome, p in opcoes:
        acumulado += p
        if r < acumulado:
            return nome
    return opcoes[-1][0]


def _digito(numeros):
    pesos = range(len(numeros) + 1, 1, -1)
    resto = (sum(n * p for n, p in zip(numeros, pesos)) * 10) % 11
    return 0 if resto == 10 else resto


def cpf_valido(cpf):
    d = [int(c) for c in cpf if c.isdigit()]
    if len(d) != 11 or len(set(d)) == 1:
        return False
    return d[9] == _digito(d[:9]) and d[10] == _digito(d[:10])


def cpf_invalido(rng):
    """CPF com formato correto e dígito verificador errado de propósito.

    Assim ele nunca pode pertencer a uma pessoa real.
    """
    base = [rng.randint(0, 9) for _ in range(9)]
    d1 = _digito(base)
    d2 = _digito(base + [d1])
    d = base + [d1, (d2 + 1) % 10]
    s = "".join(str(n) for n in d)
    return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"


def semestres(periodo):
    ano, sem = periodo.split(".")
    return int(ano) * 2 + int(sem) - 1


def semestres_cursados(m, periodo):
    return semestres(periodo) - semestres(m["ingresso"]) + 1


def serie_em(m, periodo):
    return max(1, min(SEMESTRES_DO_CURSO, semestres_cursados(m, periodo)))


# ---------------------------------------------------------------- pessoas e matrículas

def nova_pessoa(contador, pessoas, rng):
    contador["pessoa"] += 1
    codigo = f"P{contador['pessoa']:04d}"
    pessoas[codigo] = cpf_invalido(rng)
    return codigo


def nova_matricula(contador, pessoa, pessoas, ingresso, rng, curso=None):
    contador["aluno"] += 1
    return {
        "aluno": f"A{contador['aluno']:04d}",
        "pessoa": pessoa,
        "cpf": pessoas[pessoa],
        "curso": curso or rng.choice(CURSOS),
        "turno": rng.choice(TURNOS),
        "ingresso": ingresso,
        "tipo_ingresso": rng.choice(TIPOS_INGRESSO),
        "inadimplente": "S" if rng.random() < 0.12 else "N",
        "tipo_curso": "GRADUAÇÃO",
        "estado": None,
    }


def linha(m, periodo, disciplina, situacao, pessoa_vazia=False, **extra):
    """Monta uma linha do relatório: uma disciplina de uma matrícula."""
    ano, sem = periodo.split(".")
    ano_ing, sem_ing = m["ingresso"].split(".")
    numero = m["aluno"][1:]
    cod_curso, nome_curso = m["curso"]
    cod_turno, desc_turno = m["turno"]
    serie = serie_em(m, periodo)
    cod_disc, nome_disc = disciplina
    registro = {
        "ALUNO": m["aluno"],
        "NOME_ALUNO": f"Aluno {numero}",
        "NOME_SOCIAL": "",
        "PESSOA": "" if pessoa_vazia else m["pessoa"],
        "CPF": "" if pessoa_vazia else m["cpf"],
        "MAILBOX": f"MB{numero}",
        "E_MAIL": f"aluno{numero}@example.com",
        "E_MAIL_INTERNO": f"a{numero}@example.org",
        "DDD_FONE": "00",
        "TELEFONE": f"0000{numero}",
        "DDD_FONE_CELULAR": "00",
        "CELULAR": f"90000{numero}",
        "TIPO_CURSO": m["tipo_curso"],
        "ANO_INGRESSO": ano_ing,
        "SEM_INGRESSO": sem_ing,
        "CURSO": cod_curso,
        "NOME_CURSO": nome_curso,
        "TURNO": cod_turno,
        "DESC_TURNO": desc_turno,
        "CURRICULO": "2024",
        "SERIE": str(serie),
        "UNIDADE_ENSINO": "U1",
        "NOME_UE": "Unidade Exemplo",
        "UNIDADE_FISICA": "F1",
        "NOME_UF": "Campus Exemplo",
        "TURMA_PREF": f"{cod_curso}{cod_turno}{serie}",
        "ANO": ano,
        "PERIODO": sem,
        "DISCIPLINA": cod_disc,
        "NOME_DISCIPLINA": nome_disc,
        "TURMA": f"{cod_curso}{cod_turno}{serie}",
        "SIT_MATRICULA": situacao,
        "DT_MATRICULA": f"{ano_ing}-{'02' if sem_ing == '1' else '08'}-05",
        "PRE_MATR_CONFIRMADA": "",
        "DT_CONFIRMACAO_PRE_MTR": "",
        "PRE_MATR_ALOCADA": "",
        "TIPO_INGRESSO": m["tipo_ingresso"],
        "DT_VENC_BOL_PRIMEIRO_SEMESTRE": f"{ano}-02-10",
        "DT_VENC_BOL_SEGUNDO_SEMESTRE": f"{ano}-08-10",
        "DT_CANCEL_MATR": "",
        "INADIMPLENTE": m["inadimplente"],
    }
    registro.update(extra)
    return registro


def linhas_da_matricula(m, periodo, rng):
    """Linhas (disciplinas) de uma matrícula num período, conforme o estado dela."""
    encerrado = periodo != PERIODO_ATUAL
    disciplinas = rng.sample(DISCIPLINAS, rng.randint(4, 7))
    estado = m["estado"]

    if estado == "ativa":
        if encerrado:
            sits = [sorteia(rng, [("APROVADO", 0.82), ("REP NOTA", 0.10),
                                  ("REP FREQ", 0.05), ("DISPENSADO", 0.03)]) for _ in disciplinas]
            if all(s == "DISPENSADO" for s in sits):
                sits[0] = "APROVADO"
        else:
            sits = [sorteia(rng, [("MATRICULADO", 0.95), ("DISPENSADO", 0.05)]) for _ in disciplinas]
            sits[0] = "MATRICULADO"
        return [linha(m, periodo, d, s) for d, s in zip(disciplinas, sits)]

    if estado == "trancada":
        pares = [(d, "TRANCADO") for d in disciplinas[:rng.randint(1, 3)]]
        if rng.random() < 0.10:
            pares.append((disciplinas[-1], "DISPENSADO"))
        return [linha(m, periodo, d, s) for d, s in pares]

    if estado == "pre":
        return [linha(m, periodo, d, "PRE-MATR NAO CONFIRMADO",
                      PRE_MATR_CONFIRMADA="N", PRE_MATR_ALOCADA="S")
                for d in disciplinas[:rng.randint(1, 3)]]

    # cancelada
    data_cancelamento = f"{periodo[:4]}-{'03' if periodo.endswith('1') else '09'}-20"
    pares = [(d, "CANCELADO") for d in disciplinas[:rng.randint(1, 4)]]
    if rng.random() < 0.25:
        pares.append((disciplinas[-1], "DISPENSADO"))
    return [linha(m, periodo, d, s, DT_CANCEL_MATR=data_cancelamento if s == "CANCELADO" else "")
            for d, s in pares]


# ---------------------------------------------------------------- simulação dos semestres

def estado_inicial(m, rng):
    if m["ingresso"] == PERIODOS[0] and rng.random() < P_PRE_MATRICULA:
        return "pre"
    return sorteia(rng, P_ESTADO_INICIAL)


def avancar(mats, periodo, rng, contador, pessoas):
    """Passa de um semestre para o próximo: muda estados e traz ingressantes."""
    ativas_antes = sum(1 for m in mats if m["estado"] == "ativa")
    for m in mats:
        atual = m["estado"]
        if atual == "ativa":
            if semestres_cursados(m, periodo) > SEMESTRES_DO_CURSO:
                m["estado"] = sorteia(rng, [("fora", 0.6), ("ativa", 0.4)])  # concluiu
            else:
                m["estado"] = sorteia(rng, P_DE_ATIVA)
        elif atual == "trancada":
            m["estado"] = sorteia(rng, P_DE_TRANCADA)
        elif atual == "pre":
            m["estado"] = "ativa"
        else:  # cancelada ou fora: deixa de aparecer no relatório
            m["estado"] = "fora"

    for _ in range(round(ativas_antes * TAXA_INGRESSANTES)):
        pessoa = nova_pessoa(contador, pessoas, rng)
        m = nova_matricula(contador, pessoa, pessoas, periodo, rng)
        m["estado"] = "pre" if rng.random() < P_PRE_MATRICULA else "ativa"
        mats.append(m)


def simular(rng):
    contador = {"aluno": 0, "pessoa": 0}
    pessoas = {}
    mats = []
    ingressos = ["2023.1", "2023.2", "2024.1", "2024.2", "2025.1", "2025.2"]
    for _ in range(N_INICIAL):
        pessoa = nova_pessoa(contador, pessoas, rng)
        mats.append(nova_matricula(contador, pessoa, pessoas, rng.choice(ingressos), rng))

    # duas pessoas que fazem um segundo curso
    for pessoa in ("P0003", "P0017"):
        atual = [m for m in mats if m["pessoa"] == pessoa][0]
        outros = [c for c in CURSOS if c != atual["curso"]]
        mats.append(nova_matricula(contador, pessoa, pessoas, "2025.1", rng, curso=rng.choice(outros)))

    relatorios = {}
    for i, periodo in enumerate(PERIODOS):
        if i == 0:
            for m in mats:
                m["estado"] = estado_inicial(m, rng)
        else:
            avancar(mats, periodo, rng, contador, pessoas)
        linhas = []
        for m in mats:
            if m["estado"] != "fora":
                linhas += linhas_da_matricula(m, periodo, rng)
        relatorios[periodo] = linhas
    return relatorios, mats, contador, pessoas


# ---------------------------------------------------------------- casos difíceis e dia seguinte

def casos_dificeis(contador, pessoas, rng, periodo):
    """Linhas feitas de propósito para exercitar as regras do documento."""
    d = DISCIPLINAS
    data_canc = f"{periodo[:4]}-09-20"
    linhas = []

    def nova(**mudancas):
        pessoa = mudancas.pop("pessoa", None) or nova_pessoa(contador, pessoas, rng)
        m = nova_matricula(contador, pessoa, pessoas, "2025.1", rng)
        m.update(mudancas)
        return m

    # matrícula só com dispensa: indeterminada
    m = nova()
    linhas += [linha(m, periodo, d[i], "DISPENSADO") for i in range(3)]

    # matrícula cancelada que ainda tem uma disciplina dispensada: continua cancelada
    m = nova()
    linhas += [linha(m, periodo, d[0], "CANCELADO", DT_CANCEL_MATR=data_canc),
               linha(m, periodo, d[1], "CANCELADO", DT_CANCEL_MATR=data_canc),
               linha(m, periodo, d[2], "DISPENSADO")]

    # matrícula trancada com uma disciplina dispensada
    m = nova()
    linhas += [linha(m, periodo, d[0], "TRANCADO"), linha(m, periodo, d[1], "DISPENSADO")]

    # uma pessoa com duas matrículas ativas em cursos diferentes
    pessoa = nova_pessoa(contador, pessoas, rng)
    for curso in (CURSOS[0], CURSOS[1]):
        m = nova(pessoa=pessoa, curso=curso)
        linhas += [linha(m, periodo, d[i], "MATRICULADO") for i in range(3)]

    # tipo de curso desconhecido
    m = nova(tipo_curso="CURSO LIVRE")
    linhas.append(linha(m, periodo, d[0], "MATRICULADO"))

    # nível fora do escopo da etapa 1
    m = nova(tipo_curso="MESTRADO PROFISSIONAL", tipo_ingresso="Mestrado")
    linhas.append(linha(m, periodo, d[0], "MATRICULADO"))

    # identificador vazio
    m = nova()
    linhas.append(linha(m, periodo, d[0], "MATRICULADO", pessoa_vazia=True))

    # matrícula ativa com uma linha perdida de um período antigo
    m = nova()
    linhas.append(linha(m, periodo, d[0], "MATRICULADO"))
    linhas.append(linha(m, "2025.2", d[1], "APROVADO"))
    return linhas


def montar_dia2(linhas_dia1, mats, periodo, contador, pessoas, rng):
    """O dia seguinte: 1 aluno novo, 1 mudança de situação e 1 aluno que some do arquivo."""
    df = pd.DataFrame(linhas_dia1, columns=COLUNAS)
    ativas = [m["aluno"] for m in mats if m["estado"] == "ativa"]
    muda, some = ativas[0], ativas[1]

    df.loc[df["ALUNO"] == muda, "SIT_MATRICULA"] = "TRANCADO"
    df = df[df["ALUNO"] != some]

    pessoa = nova_pessoa(contador, pessoas, rng)
    novo = nova_matricula(contador, pessoa, pessoas, periodo, rng)
    novo["estado"] = "ativa"
    return pd.concat([df, pd.DataFrame(linhas_da_matricula(novo, periodo, rng), columns=COLUNAS)])


# ---------------------------------------------------------------- saída

def gravar(linhas, caminho):
    df = linhas if isinstance(linhas, pd.DataFrame) else pd.DataFrame(linhas, columns=COLUNAS)
    df = df.sort_values(["ALUNO", "DISCIPLINA"], kind="stable")
    df.to_csv(caminho, sep=";", index=False, encoding="utf-8-sig")
    return caminho


def gerar(destino, semente=42):
    """Gera os quatro arquivos em `destino` e devolve os caminhos por nome."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    rng = random.Random(semente)
    relatorios, mats, contador, pessoas = simular(rng)

    def nome(periodo, sufixo=""):
        return destino / f"relatorio_{periodo.replace('.', '_')}{sufixo}.csv"

    caminhos = {}
    for periodo in PERIODOS[:-1]:
        caminhos[periodo] = gravar(relatorios[periodo], nome(periodo))

    dia1 = relatorios[PERIODO_ATUAL] + casos_dificeis(contador, pessoas, rng, PERIODO_ATUAL)
    caminhos[f"{PERIODO_ATUAL}_dia1"] = gravar(dia1, nome(PERIODO_ATUAL, "_dia1"))

    dia2 = montar_dia2(dia1, mats, PERIODO_ATUAL, contador, pessoas, rng)
    caminhos[f"{PERIODO_ATUAL}_dia2"] = gravar(dia2, nome(PERIODO_ATUAL, "_dia2"))
    return caminhos


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--destino", default="dados_exemplo")
    parser.add_argument("--semente", type=int, default=42)
    args = parser.parse_args()
    for chave, caminho in gerar(args.destino, args.semente).items():
        print(f"{chave}: {caminho}")
