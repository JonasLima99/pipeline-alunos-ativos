# Pipeline de alunos ativos

Pipeline em Python que lê relatórios de matrículas de uma instituição de ensino, aplica regras de negócio para decidir quem é aluno ativo e mantém uma base atualizada, com histórico de mudanças, pronta para alimentar um painel de BI.

Todos os dados deste repositório são fictícios. O projeto nasceu de uma rotina real de secretaria acadêmica, mas nenhum dado de aluno, nome de instituição ou credencial faz parte do código ou do histórico.

## O problema

O sistema acadêmico entrega o relatório de matrículas como planilha, com várias linhas por aluno (uma por disciplina) e situações que só fazem sentido para quem conhece a rotina da secretaria. Contar alunos ativos na mão é lento e muda de resultado conforme quem conta. O objetivo é ter uma base que:

- aplique sempre as mesmas regras;
- se atualize a cada novo relatório, identificando alunos novos, mudanças de situação e saídas;
- guarde o histórico, para calcular evasão, retenção e trancamentos entre semestres;
- não carregue dados pessoais que a análise não precisa.

## Como funciona

O código é dividido em camadas, e cada uma faz uma coisa só.

| Camada | O que faz | Arquivos |
| --- | --- | --- |
| Extrair | Lê o relatório (CSV ou Excel) | `src/extrair.py` |
| Regras | Classifica cada matrícula e cada pessoa, sem ler nem gravar nada | `src/regras.py`, `src/anonimizar.py` |
| Comparar | Decide o que é novo, alterado, inalterado, reapareceu ou ausente | `src/incremental.py` |
| Orquestrar | Encadeia as camadas e devolve um resumo da carga | `src/pipeline.py`, `src/main.py` |
| Carregar | Grava no destino escolhido | `src/destinos/` |

Os destinos disponíveis hoje são SQL (SQLite ou PostgreSQL, trocando só a URL de conexão, via SQLAlchemy) e uma pasta de arquivos CSV.

## Regras de negócio, em resumo

Uma matrícula é classificada pelas situações das suas linhas. Resultados de disciplina (aprovado, reprovado por frequência ou por nota) só contam dentro do período de referência.

| Situação na matrícula | Resultado | Ativa? |
| --- | --- | --- |
| Matriculado, aprovado, reprovado por frequência ou por nota | Matriculado | Sim |
| Trancado | Trancado | Sim, o vínculo continua |
| Pré-matrícula não confirmada | Pré-matrícula | Não, é um lead que ainda não concluiu a matrícula |
| Cancelado | Cancelada | Não |
| Apenas dispensas | Indeterminada | Não |

Uma pessoa é ativa se tiver ao menos uma matrícula ativa. Linhas que não se encaixam (identificador vazio, tipo de curso desconhecido, nível fora do escopo, fora do período) vão para uma tabela de pendências com o motivo. Nenhuma linha se perde.

A lista completa das regras e o porquê de cada decisão estão em [`docs/regras-e-decisoes.md`](docs/regras-e-decisoes.md).

## Carga incremental

A base é viva: a cada relatório novo ela se atualiza em vez de ser refeita.

- Cada matrícula é identificada por matrícula mais período.
- Cada linha ganha uma impressão digital (hash) das colunas que importam. Se o hash mudou, houve alteração.
- Cada matrícula cai em um destes resultados: nova, alterada, inalterada, reapareceu ou ausente.
- Alunos ausentes só são marcados quando a carga é declarada completa (`--completo`). Uma carga parcial nunca marca ninguém como ausente.
- Nada é apagado. As mudanças ficam num histórico que só cresce.
- Rodar o mesmo arquivo duas vezes não muda nada.
- Duas travas evitam acidente: um arquivo sem matrículas válidas nunca marca ausentes, e uma carga completa que marcaria mais da metade da base como ausente é barrada, a menos que se use `--forcar`.

## Privacidade

O pipeline não lê CPF, nome nem dados de contato. Os códigos de matrícula e de pessoa são pseudonimizados com HMAC-SHA256 e um segredo que fica fora do repositório. Quem não tem o segredo não consegue refazer os identificadores.

O segredo é lido da variável de ambiente `PIPELINE_SEGREDO` ou do arquivo `.env`. O repositório inclui apenas o `.env.example`, com o valor vazio.

## Como rodar

Requisitos: Python 3 e as bibliotecas de `requirements.txt`.

```
pip install -r requirements.txt
copy .env.example .env
```

Abra o `.env` e preencha `PIPELINE_SEGREDO` com um texto longo qualquer. Depois, rode os testes:

```
python -m pytest
```

Os dados fictícios de exemplo ficam em `dados_exemplo/`. Para ver a carga incremental funcionando:

```
python src/main.py dados_exemplo/relatorio_2026_2_dia1.csv --periodo 2026.2 --banco sqlite:///base.db --completo
python src/main.py dados_exemplo/relatorio_2026_2_dia2.csv --periodo 2026.2 --banco sqlite:///base.db --completo
```

A primeira carga registra 282 matrículas novas. A segunda registra 1 nova, 1 alterada (passou para trancado), 280 inalteradas e 1 ausente. Abra o `base.db` para ver as tabelas `matricula_periodo`, `historico_mudancas`, `cargas` e `pendencias`.

Para gravar em CSV em vez de banco, use `--pasta-csv saida` no lugar de `--banco`.

## Dados fictícios

O script `tools/gerar_dados_ficticios.py` gera relatórios com a mesma estrutura do real, mas com valores inventados: matrículas `A0001`, pessoas `P0001`, CPFs com dígito verificador inválido e e-mails em domínios reservados. A semente fixa torna os arquivos repetíveis, e os casos difíceis das regras são incluídos de propósito.

## Estrutura

```
src/              código do pipeline
src/destinos/     um arquivo por destino (SQL, CSV)
tests/            testes automatizados
tools/            gerador de dados fictícios
dados_exemplo/    relatórios fictícios de exemplo
docs/             regras de negócio e decisões
legado/           versão inicial do script, anterior à refatoração (só como registro)
```

## Próximos passos

- Destino PostgreSQL com a mesma lógica de SQL.
- Destino MongoDB, para mostrar a arquitetura com um banco não relacional.
- Destino Google Sheets.
- Movimentos entre períodos (ingressou, continuou, trancou, retornou, cancelou) e painéis por coorte, para evasão e retenção.
- Outros níveis de curso (lato sensu, stricto sensu) e concluintes.

## Sobre o projeto

Projeto pessoal de estudo, desenvolvido em etapas, com as regras de negócio escritas a partir da rotina de secretaria acadêmica e o código refatorado para ser testável e escalável.
