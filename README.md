# Automação de Alunos Ativos

Este projeto consiste em um pipeline de dados reativo e de alta performance desenvolvido em Python para extrair, tratar, unificar e carregar os dados de alunos ativos da instituição direto para o Google Sheets, servindo como fonte de dados automatizada para o Power BI.

---

## 🛡️ Política de Segurança e LGPD (Security by Design)

* **Zero Hardcoding:** Nenhuma senha, token ou link de produção fica exposto no código. Todas as chaves são gerenciadas via variáveis de ambiente (`.env`).
* **Minimização de Dados:** Em conformidade com a LGPD, o script descarta colunas sensíveis de contato (Telefones, E-mails) e dados de inadimplência logo na leitura. Apenas dados estratégicos acadêmicos povoam a nuvem.

---

## 📁 Estrutura de Diretórios

O projeto respeita rigorosamente a seguinte arquitetura física local:

```text
automacao_alunos_ativos/
│
├── 📁 dados_brutos/          # Porta de entrada. Arquivos gerados no dia vigente.
├── 📁 dados_bi/              # Backup mestre consolidado da última execução local.
├── 📁 dados_tratados/        # Dados limpos divididos por nível (Consumo local).
│   ├── 📁 graduacao/
│   ├── 📁 lato_sensu/
│   └── 📁 stricto_sensu/
├── 📁 dados_processados/     # Histórico/Arquivo dos relatórios brutos originais.
│   ├── 📁 graduacao/
│   ├── 📁 lato_sensu/
│   └── 📁 stricto_sensu/
│
├── 📄 credenciais.json       # Chave privada da Conta de Serviço do Google Cloud.
├── 📄 .env                   # Arquivo isolado de credenciais e links confidenciais.
└── 📄 pipeline_alunos.py     # Script core da automação.
```

---

## ⚙️ Regras de Negócio Implementadas

### 1. Consolidação de Aluno Único (Garantia de Linha Única)
O relatório original traz o aluno duplicado por disciplina. O robô remove as duplicidades baseando-se no `CPF`, mantendo apenas uma linha por estudante.

### 2. Priorização de Status (`SITUACAO_ATUAL`)
Durante o desempate de linhas do mesmo aluno, o script aplica um peso de relevância para garantir que o status mais forte prevaleça no painel:
1. `MATRICULADO` (Agrupa: MATRICULADO, APROVADO, REP FREQ, REP NOTA, DISPENSADO)
2. `TRANCADO`
3. `PRÉ-MATRÍCULA` (Agrupa: PRE-MATR NAO CONFIRMADO)
4. `CANCELADO` (Demais status)

### 3. Filtro Ativo / Cancelado (`SITUACAO_GERAL`)
Identifica de forma binária se o vínculo macro do estudante com a instituição está ativo (`ATIVO` para Matriculados, Trancados e Pré-matrículas) ou inativo (`CANCELADO`).

---

## 🧠 Inteligência Reativa e Performance

* **Filtro de Dia Vigente:** Para evitar lentidão e gargalos de I/O caso a pasta acumule milhares de arquivos, o robô analisa estritamente os arquivos cujos metadados de modificação do Windows correspondam à data do dia atual.
* **Guardião de Alterações:** Antes de fazer o upload para a nuvem, o robô compara a base gerada na memória com o último arquivo da pasta `dados_bi`. Se os dados forem idênticos, a execução é abortada sem consumir largura de banda ou cotas da API do Google.

---

## 🚀 Como Executar o Projeto

### Pré-requisitos
Certifique-se de ter o Python instalado e as bibliotecas necessárias:
```bash
pip install pandas openpyxl gspread oauth2client python-dotenv
```

### Configuração do Ambiente (`.env`)
Crie um arquivo `.env` na raiz com o seguinte padrão:
```text
EMAIL_REMETENTE=seu_email@example.com
EMAIL_SENHA=sua_senha_de_aplicativo
LINK_GOOGLE_SHEETS=https://docs.google.com/spreadsheets/d/sua_planilha
```

### Execução Manual
Deposite os arquivos brutos do sistema que começam com `Relatorio_Alunos_x_Turmas_x_Situacao_*` na pasta `dados_brutos` e execute:
```bash
python pipeline_alunos.py