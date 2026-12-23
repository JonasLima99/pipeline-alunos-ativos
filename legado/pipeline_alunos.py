import os
import glob
import shutil
from datetime import datetime, date
import pandas as pd
import gspread
from oauth2client.service_account import ServiceAccountCredentials

# ==========================================
# CONFIGURAÇÕES DE DIRETÓRIOS
# ==========================================
PASTA_RAIZ = os.path.dirname(os.path.abspath(__file__))
PASTA_BRUTOS = os.path.join(PASTA_RAIZ, "dados_brutos")
PASTA_PROCESSADOS = os.path.join(PASTA_RAIZ, "dados_processados")
PASTA_TRATADOS = os.path.join(PASTA_RAIZ, "dados_tratados")
PASTA_BI = os.path.join(PASTA_RAIZ, "dados_bi")
ARQUIVO_CREDENCIAIS = os.path.join(PASTA_RAIZ, "credenciais.json")

NOME_PLANILHA_GOOGLE = "PLANILHA-ALUNOS-ATIVOS"
PADRAO_ARQUIVO = "Relatorio_Alunos_x_Turmas_x_Situacao_*"

STATUS_MATRICULADOS = ["MATRICULADO", "APROVADO", "REP FREQ", "REP NOTA", "DISPENSADO"]
SITUACOES_ATIVAS = STATUS_MATRICULADOS + ["TRANCADO", "PRE-MATR NAO CONFIRMADO"]

COLUNAS_ESTRATEGICAS = [
    'CPF', 'PESSOA', 'ALUNO', 'NOME_ALUNO', 'SITUACAO_GERAL', 'SITUACAO_ATUAL',
    'CURSO', 'NOME_CURSO', 'TURNO', 'DESC_TURNO', 'TURMA_PREF', 
    'ANO_INGRESSO', 'SEM_INGRESSO', 'PERIODO_INGRESSO', 'TIPO_CURSO'
]

def filtrar_arquivos_do_dia_vigente():
    padrao = os.path.join(PASTA_BRUTOS, PADRAO_ARQUIVO)
    todos_arquivos = glob.glob(padrao)
    arquivos_do_dia = []
    hoje = date.today()
    
    for arquivo in todos_arquivos:
        timestamp_modificacao = os.path.getmtime(arquivo)
        data_modificacao = datetime.fromtimestamp(timestamp_modificacao).date()
        if data_modificacao == hoje:
            arquivos_do_dia.append(arquivo)
            
    return arquivos_do_dia

def mapear_situacao_atual(status_linha):
    status = str(status_linha).strip().upper()
    if status in STATUS_MATRICULADOS:
        return "MATRICULADO"
    elif status == "TRANCADO":
        return "TRANCADO"
    elif "PRE-MATR" in status:
        return "PRÉ-MATRÍCULA"
    else:
        return "CANCELADO"

def processar_arquivo(caminho_arquivo):
    tipos = {'CPF': str, 'PESSOA': str, 'ALUNO': str, 'ANO_INGRESSO': str, 'SEM_INGRESSO': str, 'CURSO': str}
    
    if caminho_arquivo.endswith('.csv'):
        df = pd.read_csv(caminho_arquivo, sep=None, engine='python', dtype=tipos)
    else:
        df = pd.read_excel(caminho_arquivo, dtype=tipos)
        
    df['SIT_MATRICULA'] = df['SIT_MATRICULA'].astype(str).str.strip().str.upper()
    df['TIPO_CURSO'] = df['TIPO_CURSO'].astype(str).str.strip().str.upper()
    df['CPF'] = df['CPF'].astype(str).str.strip()
    df['CURSO'] = df['CURSO'].astype(str).str.strip()

    df['STATUS_GERAL_AUX'] = df['SIT_MATRICULA'].apply(
        lambda x: 'ATIVO' if x in SITUACOES_ATIVAS else 'CANCELADO'
    )
    
    df['SITUACAO_ATUAL'] = df['SIT_MATRICULA'].apply(mapear_situacao_atual)
    
    peso_status = {"MATRICULADO": 1, "TRANCADO": 2, "PRÉ-MATRÍCULA": 3, "CANCELADO": 4}
    df['PESO'] = df['SITUACAO_ATUAL'].map(peso_status).fillna(5)
    
    # Ordena para garantir que a situação mais relevante fique no topo antes do drop_duplicates interno
    df = df.sort_values(by=['CPF', 'CURSO', 'PESO'], ascending=[True, True, True])
    
    # AJUSTE 1: Chave Composta interna por arquivo [CPF + CURSO]
    df_unico = df.drop_duplicates(subset=['CPF', 'CURSO'], keep='first').copy()
    
    df_unico['SITUACAO_GERAL'] = df_unico['STATUS_GERAL_AUX']
    df_unico['PERIODO_INGRESSO'] = df_unico['ANO_INGRESSO'] + "." + df_unico['SEM_INGRESSO']
    
    return df_unico[COLUNAS_ESTRATEGICAS].fillna("")

def verificar_se_houve_alteracao(df_novo_consolidado):
    arquivo_bi_atual = os.path.join(PASTA_BI, "base_consolidada_bi.csv")
    if not os.path.exists(arquivo_bi_atual):
        return True
        
    df_anterior = pd.read_csv(arquivo_bi_atual, dtype=str).fillna("")
    
    df_novo_comp = df_novo_consolidado.astype(str).sort_values(by=['CPF', 'CURSO']).reset_index(drop=True)
    df_ant_comp = df_anterior.astype(str).sort_values(by=['CPF', 'CURSO']).reset_index(drop=True)
    
    return not df_novo_comp.equals(df_ant_comp)

def descobrir_subpasta_por_conteudo(df_arquivo):
    if df_arquivo.empty:
        return None
        
    # AJUSTE 2: Mapeamento robusto que aceita arquivos híbridos (Especialização + Mestrado juntos)
    tipos_presentes = df_arquivo['TIPO_CURSO'].str.upper().unique()
    
    tem_lato = any("ESPECIALIZA" in t for t in tipos_presentes)
    tem_stricto = any("MESTRADO" in t or "DOUTORADO" in t for t in tipos_presentes)
    tem_grad = any("GRADUA" in t for t in tipos_presentes)
    
    if tem_lato and tem_stricto:
        return "lato_e_stricto"
    elif tem_lato:
        return "lato_sensu"
    elif tem_stricto:
        return "stricto_sensu"
    else:
        return "graduacao"

def executar_pipeline():
    if not os.path.exists(ARQUIVO_CREDENCIAIS):
        print(f"❌ Erro Crítico: O arquivo 'credenciais.json' não está na pasta raiz!")
        return

    hoje_str = datetime.now().strftime('%Y-%m-%d')
    print(f" Análise iniciada em: {hoje_str}")
    
    arquivos_brutos = filtrar_arquivos_do_dia_vigente()
    
    if not arquivos_brutos:
        print(f"🛑 Atenção: Nenhum arquivo modificado hoje ({hoje_str}) foi encontrado na pasta 'dados_brutos'.")
        return

    print(f"📦 Sucesso: Encontrado(s) {len(arquivos_brutos)} arquivo(s) para processar hoje.")
    
    lista_dataframes = []
    mapeamento_arquivos_originais = {}

    for caminho_arq in arquivos_brutos:
        try:
            df_tratado = processar_arquivo(caminho_arq)
            if not df_tratado.empty:
                lista_dataframes.append(df_tratado)
                subpasta_destino = descobrir_subpasta_por_conteudo(df_tratado)
                mapeamento_arquivos_originais[caminho_arq] = subpasta_destino
        except Exception as e:
            print(f"❌ Erro ao processar o arquivo {os.path.basename(caminho_arq)}: {e}")

    if not lista_dataframes:
        print("⚠️ Nenhum dado foi extraído dos arquivos.")
        return

    # Junta os arquivos brutos processados hoje
    df_novos_arquivos = pd.concat(lista_dataframes, ignore_index=True)

    # AJUSTE 3: Upsert Incremental (Carrega histórico local e aplica a sobreposição por CPF + CURSO)
    arquivo_bi_atual = os.path.join(PASTA_BI, "base_consolidada_bi.csv")
    if os.path.exists(arquivo_bi_atual):
        df_historico_antigo = pd.read_csv(arquivo_bi_atual, dtype=str).fillna("")
        # Concatenha histórico com dados novos (novos no final para terem preferência no keep='last')
        df_combinado = pd.concat([df_historico_antigo, df_novos_arquivos], ignore_index=True)
        # Drop duplicates com chave composta mantendo a linha mais recente
        df_consolidado_novo = df_combinado.drop_duplicates(subset=['CPF', 'CURSO'], keep='last').copy()
    else:
        df_consolidado_novo = df_novos_arquivos.drop_duplicates(subset=['CPF', 'CURSO'], keep='last').copy()

    if not verificar_se_houve_alteracao(df_consolidado_novo):
        print("⚖️ Alinhado: Os dados são idênticos ao backup anterior. Nenhuma modificação pendente.")
        for caminho_arq in arquivos_brutos:
            subpasta = mapeamento_arquivos_originais.get(caminho_arq, "")
            pasta_destino = os.path.join(PASTA_PROCESSADOS, subpasta)
            os.makedirs(pasta_destino, exist_ok=True)
            shutil.move(caminho_arq, os.path.join(pasta_destino, f"REPETIDO_{os.path.basename(caminho_arq)}"))
        print("🧹 Fila limpa.")
        return

    print(f"⚡ Atualizando tabelas locais e nuvem...")
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    df_consolidado_novo.to_csv(os.path.join(PASTA_BI, "base_consolidada_bi.csv"), index=False, encoding='utf-8-sig')

    escopo = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    credenciais = ServiceAccountCredentials.from_json_keyfile_name(ARQUIVO_CREDENCIAIS, escopo)
    cliente = gspread.authorize(credenciais)
    planilha = cliente.open(NOME_PLANILHA_GOOGLE)

    filtro_grupos = {
        "graduacao": df_consolidado_novo[df_consolidado_novo['TIPO_CURSO'].str.contains("GRADUAÇÃO|GRADUACAO", na=False)],
        "lato_sensu": df_consolidado_novo[df_consolidado_novo['TIPO_CURSO'].str.contains("ESPECIALIZAÇÃO|ESPECIALIZACAO", na=False)],
        "stricto_sensu": df_consolidado_novo[df_consolidado_novo['TIPO_CURSO'].str.contains("MESTRADO|DOUTORADO", na=False)]
    }

    abas_sheets = {
        "graduacao": "Graduacao",
        "lato_sensu": "Lato Sensu",
        "stricto_sensu": "Stricto Sensu"
    }

    for chave, df_grupo in filtro_grupos.items():
        if not df_grupo.empty:
            nome_saida_local = f"dados_limpos_{chave}_{timestamp}.csv"
            pasta_tratados_grupo = os.path.join(PASTA_TRATADOS, chave)
            os.makedirs(pasta_tratados_grupo, exist_ok=True)
            df_grupo.to_csv(os.path.join(pasta_tratados_grupo, nome_saida_local), index=False, encoding='utf-8-sig')

            try:
                aba = planilha.worksheet(abas_sheets[chave])
                aba.clear()
                matriz_dados = [df_grupo.columns.values.tolist()] + df_grupo.values.tolist()
                aba.update('A1', matriz_dados)
                print(f"☁️ Aba Google Sheets '{abas_sheets[chave]}' atualizada com sucesso.")
            except gspread.exceptions.WorksheetNotFound:
                print(f"⚠️ Alerta: A aba '{abas_sheets[chave]}' não existe no seu Google Sheets.")

    for caminho_arq in arquivos_brutos:
        subpasta = mapeamento_arquivos_originais.get(caminho_arq, "")
        pasta_destino_final = os.path.join(PASTA_PROCESSADOS, subpasta)
        os.makedirs(pasta_destino_final, exist_ok=True)
        shutil.move(caminho_arq, os.path.join(pasta_destino_final, os.path.basename(caminho_arq)))
        print(f"📦 Arquivo original movido para: dados_processados/{subpasta}/")

    print("🎉 Fim do processo.")

if __name__ == "__main__":
    executar_pipeline()