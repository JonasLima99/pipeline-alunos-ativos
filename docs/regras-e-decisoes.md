# Pipeline de alunos ativos: regras e decisões

Status: em desenvolvimento. As regras R1 a R7, a anonimização, o gerador de dados fictícios, a carga incremental e os destinos CSV e SQL (SQLite) já estão implementados e testados. PostgreSQL, MongoDB e Google Sheets vêm a seguir.
Última atualização: 2026-12-23

## 1. Objetivo

Manter uma base atualizada, ligada ao Power BI, para as lideranças acompanharem os alunos ativos e decidirem com base em número.

A base é viva: recebe cargas frequentes (por exemplo, diárias) e precisa identificar sozinha o que é novo e o que mudou, sem reprocessar tudo nem perder o que já existia.

A partir do relatório "Alunos x Turmas x Situação" da secretaria acadêmica, o pipeline responde duas perguntas diferentes:

1. Quantas **matrículas** ativas existem.
2. Quantos **alunos** ativos existem, contando cada pessoa uma vez só.

As duas perguntas dão números diferentes quando uma pessoa faz mais de um curso. Por isso o projeto mantém duas visões, e não uma só.

### Escopo e uso no Power BI

O que o relatório por disciplina consegue responder:

| Indicador | Vem do relatório por disciplina? |
|---|---|
| Matriculados, trancados, cancelados | Sim, pelas regras R1 a R3 |
| Aprovados e reprovados | Sim. A situação é por disciplina, então é exatamente o que o relatório mede |
| Ingressantes, continuantes, trancamentos e retornos | Sim, comparando um período com o anterior. Exige guardar cada carga por período |
| Evadidos | Só como indício: matrícula presente num período e ausente no seguinte, sem cancelamento. Sem o relatório de situação no curso, não dá para separar evasão de conclusão |
| Concluintes e jubilados | Não. São situações do aluno no curso e precisam de outro relatório |

Escopo por etapas:

- **Etapa 1, graduação com histórico por período.** O semestre muda a cada seis meses, então cada carga é guardada por período e nunca sobrescreve as anteriores.
- **Etapa 2, movimentos entre períodos** e painéis por coorte de ingresso.
- **Etapa 3, especialização, mestrado e doutorado**, cada nível com seu conjunto de regras, mais concluintes e jubilados quando houver o relatório de situação do aluno no curso.

Consequência para a arquitetura: as regras ficam organizadas por nível de curso, um conjunto por tipo, escolhido por configuração. Somar um nível não mexe nos outros.

## 2. Entrada

O relatório traz uma linha por aluno por disciplina. Cada matrícula aparece em várias linhas, e é daí que vem a necessidade de agrupar.

O próprio relatório traz as duas chaves de que o pipeline precisa:

- **ALUNO** identifica a matrícula. Uma pessoa com dois cursos tem dois códigos ALUNO.
- **PESSOA** identifica a pessoa.

Colunas usadas: ALUNO, PESSOA, TIPO_CURSO, CURSO, NOME_CURSO, DESC_TURNO, SERIE, ANO_INGRESSO, SEM_INGRESSO, ANO, PERIODO, DISCIPLINA, NOME_DISCIPLINA e SIT_MATRICULA.

Colunas calculadas: SITUACAO_ATUAL (o rótulo), SITUACAO_GERAL (ativa, pré-matrícula, indeterminada ou cancelada) e PERIODO_INGRESSO (ano e semestre de ingresso juntos).

CPF, nome, nome social, e-mails, telefones, dados de boleto e inadimplência nunca são lidos para a saída.

## 3. Regras de negócio

### R1. O que cada situação do relatório significa

O relatório mostra a situação de cada **disciplina**, e não a situação do aluno no curso. Por isso as situações valem de forma diferente como prova de matrícula ativa:

| Situação na linha | O que prova |
|---|---|
| MATRICULADO | O aluno está cursando a disciplina. Prova de matrícula ativa |
| TRANCADO | Matrícula trancada. Conta como ativa: o aluno renovou a matrícula e trancou, e mantém o vínculo com a instituição |
| PRE-MATR NAO CONFIRMADO | Pré-matrícula. Não é matrícula ativa: é um lead já captado que ainda precisa pagar ou entregar documento obrigatório. Tem situação própria |
| APROVADO, REP FREQ, REP NOTA | Resultado de uma disciplina cursada. Prova que o aluno cursou o período, mas só vale dentro do período de referência |
| DISPENSADO | Disciplina dispensada, sem cursar. Não prova nada sobre a matrícula, porque uma matrícula cancelada pode ter linhas dispensadas |
| CANCELADO e qualquer outra | Cancelada |

### R2. Situação da matrícula (aluno + curso) no período de referência

O pipeline recebe o período de referência como configuração (por exemplo, 2026.2). Só as linhas desse período servem de prova. Linhas de outros períodos são registradas como "fora do período" e não entram na classificação.

A matrícula é classificada olhando juntas todas as linhas dela dentro do período:

- **Ativa:** pelo menos uma linha MATRICULADO ou TRANCADO, ou uma linha APROVADO, REP FREQ ou REP NOTA. Na graduação isso é seguro porque o relatório traz só as disciplinas do período atual.
- **Indeterminada:** nenhuma prova de ativa e nenhuma linha de cancelamento. Na graduação é o caso de uma matrícula que só tem linhas DISPENSADO. Também fica reservada para os relatórios dos outros níveis (etapa 3), em que o período não é confiável. Não entra na contagem de ativas nem na de canceladas e aparece numa visão própria.
- **Pré-matrícula:** não tem prova de ativa, mas tem linha PRE-MATR NAO CONFIRMADO. É um lead, não conta como ativa nem como cancelada e aparece numa visão própria (situação geral PRE_MATRICULA).
- **Cancelada:** tem linha de cancelamento e nenhuma prova de ativa nem pré-matrícula.

As matrículas ativas mostram o rótulo Matriculado ou Trancado, conforme a regra R3. As linhas de resultado dão o rótulo Matriculado.

### R3. Prioridade quando a matrícula tem linhas de situações diferentes

Prevalece a mais forte: Matriculado (1), Trancado (2), Pré-matrícula (3), Cancelada (4), Indeterminada (5).

Motivo: o relatório tem uma linha por disciplina, então a mesma matrícula pode ter linhas com situações diferentes (por exemplo, uma disciplina cancelada e outra em andamento). A matrícula não pode aparecer como cancelada por causa de uma disciplina isolada.

### R4. Chave de identificação

- **Matrícula:** o código ALUNO. Uma linha por matrícula.
- **Pessoa:** o código PESSOA. Uma linha por pessoa. A pessoa é ativa se tiver pelo menos uma matrícula ativa. Se não tiver nenhuma, mas tiver uma pré-matrícula, aparece como PRE_MATRICULA. Caso contrário, SEM_MATRICULA_ATIVA.

O CPF não é necessário em nenhuma das duas chaves.

### R5. Linha que não se encaixa

Nenhuma linha é descartada em silêncio. Se o tipo de curso for desconhecido, o nível estiver fora do escopo da etapa, a linha for de outro período ou o identificador estiver vazio, a linha vai para um registro de pendências com o motivo. O resumo no fim da execução mostra quantas linhas foram para lá.

Alternativa descartada: parar a execução inteira ao primeiro problema. Pararia o trabalho por causa de poucas linhas, e o registro de pendências já garante que nada se perde.

### R6. Chave e histórico por período

A chave de uma linha guardada é matrícula + período. Uma carga só atualiza as linhas do período a que se refere, comparando com o que já está guardado (regra R7). Os períodos anteriores nunca são alterados por uma carga nova. Uma matrícula que não aparece num período não é apagada dos períodos anteriores.

### R7. Carga incremental (base viva)

Cada carga pode trazer alunos novos e mudanças de situação. Para cada matrícula do arquivo, o pipeline compara com o que já está guardado, usando a chave da regra R6 e uma impressão digital (hash) das colunas que importam:

| Resultado | Quando | O que acontece |
|---|---|---|
| Nova | A chave não existe na base | É inserida e entra no histórico de mudanças como "nova" |
| Alterada | A chave existe, mas a situação ou outra coluna mudou | O estado atual é atualizado e a mudança (valor antes e depois, com a data da carga) entra no histórico |
| Inalterada | A chave existe e nada mudou | Nada é gravado |
| Ausente | Estava na base para o período e não veio no arquivo | Nada é apagado. A matrícula é marcada como ausente naquela carga, e a regra R8 interpreta isso |
| Pendência | A linha não se encaixa (regra R5) | Vai para o registro de pendências |

A situação da matrícula é calculada com todas as linhas dela (regra R2), então uma disciplina nova no arquivo pode mudar a situação. A comparação é feita depois dessa classificação.

Cada carga declara o bloco que cobre (por exemplo, graduação do período 2026.2). O arquivo pode ser parcial: "ausente" só é marcado dentro do bloco declarado, e fora dele nada é tocado. Carregar o mesmo arquivo duas vezes não muda nada, porque a comparação é feita pelo conteúdo e não pela data de modificação do arquivo.

Duas proteções evitam acidente: um arquivo sem nenhuma matrícula válida nunca marca ninguém como ausente, e uma carga completa que deixaria mais da metade da base como ausente é barrada, a menos que seja forçada de propósito.

Rodar duas vezes o mesmo arquivo não muda nada: a segunda carga resulta em zero novas e zero alteradas. Cada execução termina com um resumo que mostra a contagem de cada resultado.

### R8. Movimento entre períodos (proposta)

Comparando a mesma matrícula em dois períodos seguidos, o pipeline atribui um movimento:

| Movimento | Quando |
|---|---|
| Ingressou | O período é o de ingresso da matrícula (ANO_INGRESSO e SEM_INGRESSO) |
| Continuou | Ativa nos dois períodos |
| Trancou | Ativa no período anterior e trancada no atual |
| Retornou | Trancada no período anterior e ativa no atual |
| Cancelou | Ativa no período anterior e cancelada no atual |
| Ausente | Estava no período anterior e não aparece no atual, sem linha de cancelamento. É indício de saída (evasão ou conclusão), não prova |

## 4. Dados pessoais

- CPF, nome, nome social, contato, dados de boleto e inadimplência nunca são lidos para a saída.
- Os códigos ALUNO e PESSOA são trocados por um identificador anônimo: HMAC-SHA256 com um segredo guardado em variável de ambiente. Um hash sem segredo seria reversível por tentativa e erro quando o espaço de valores é pequeno. O segredo é o que impede isso.
- Chaves, credenciais e links nunca ficam no repositório. Ficam no `.env`, que o `.gitignore` bloqueia, e o repositório tem só um `.env.example` sem valores reais.
- O repositório público usa apenas dados fictícios.

## 5. Dados de exemplo

Gerados do zero por script, com semente fixa para o resultado ser repetível. Não são derivados de nenhum registro real, nem mesmo anonimizado: dado anonimizado ainda pode identificar alguém pela combinação de curso, turno e ingresso. Do relatório real só aproveitam a estrutura de colunas e o vocabulário de situações. As proporções (quantos trancam, cancelam ou saem) são provisórias e serão calibradas com estatísticas públicas do Censo da Educação Superior do Inep, e não com números de nenhuma instituição.

Os dados cobrem vários semestres seguidos: um com matrículas remanescentes e os seguintes com continuantes, ingressantes, trancados e saídas, para testar a carga incremental.

Os valores são inventados e padronizados: matrícula `A0001`, pessoa `P0001`, cursos fictícios, nomes como "Aluno 0001", CPF com dígito verificador inválido e e-mail em domínio reservado (`example.com`).

Casos difíceis incluídos: aluno em várias disciplinas, pessoa com duas matrículas, trancado, pré-matrícula, matrícula só com dispensa, matrícula cancelada com linha dispensada, tipo de curso desconhecido, identificador vazio e linhas de fora do período de referência. Na etapa 1 os dados simulam só graduação. Os outros níveis entram na etapa 3.

## 6. Arquitetura

| Camada | O que faz | Arquivo |
|---|---|---|
| Extrair | Lê o arquivo bruto (CSV ou Excel) | `extrair.py` |
| Regras | Funções que recebem uma tabela e devolvem outra, sem saber o destino. É onde ficam os testes | `regras.py`, `anonimizar.py` |
| Comparar | Compara a carga com o que já está guardado e monta as linhas a gravar | `incremental.py` |
| Orquestrar | Encadeia as camadas e produz o resumo da carga | `pipeline.py`, `main.py` |
| Carregar | Um módulo por destino, todos com as mesmas funções `estado_do_bloco` e `salvar_carga` | `destinos/` |

Tabelas: `matricula_periodo` (uma linha por matrícula e período, com a situação, a impressão digital e a marca de presente ou ausente), `historico_mudancas` (uma linha por mudança detectada, só acrescenta, nunca altera), `cargas` (uma linha por execução, com as contagens) e `pendencias` (linhas que não se encaixaram, com o motivo). A tabela `disciplina_resultado` (resultado por disciplina) fica para a etapa 2.

Destinos: CSV e SQL já existem. O destino SQL usa SQLAlchemy, então o mesmo código grava em SQLite e em PostgreSQL, e só muda a URL de conexão. Planejados: MongoDB e Google Sheets.

Cada carga é gravada numa transação só no destino SQL: ou entra inteira, ou nada entra.

Trocar ou somar um destino é escrever um módulo novo, sem tocar nas regras.

## 7. Registro de decisões

| # | Decisão | Motivo | Data |
|---|---|---|---|
| D1 | Duas visões: matrículas ativas e alunos ativos | Respondem perguntas diferentes e dão números diferentes | 2026-12-23 |
| D2 | Pré-matrícula não conta como ativa: é um lead (falta pagamento ou documento) e tem situação própria | O processo de matrícula trata esse aluno como lead captado, e ele ainda não tem vínculo ativo | 2026-12-23 |
| D3 | Linha problemática vai para pendências, nada é descartado | Tudo precisa ficar registrado | 2026-12-23 |
| D4 | ALUNO e PESSOA viram identificadores anônimos (HMAC com segredo). CPF, nome, contato e dados financeiros nunca são lidos | LGPD e segurança por construção | 2026-12-23 |
| D5 | Relacional primeiro: SQLite para desenvolvimento e testes, PostgreSQL como destino principal; MongoDB como segunda implementação | Os dados são tabulares e vão para o Power BI, que lê PostgreSQL direto. O MongoDB mostra que a arquitetura aceita os dois | 2026-12-23 |
| D6 | Repositório público só com dados fictícios gerados do zero, sem derivar de registros reais, nem anonimizados | Dado de aluno não pode ser publicado, e o anonimizado ainda pode identificar pela combinação de colunas | 2026-12-23 |
| D7 | Linha APROVADO, REP FREQ ou REP NOTA só conta como prova de matrícula ativa dentro do período de referência | Na graduação o relatório traz só o período atual, então a linha prova que o aluno cursou o período | 2026-12-23 |
| D8 | Etapa 1 só com graduação; os outros níveis ficam para a etapa 3 | As regras dos outros níveis são confusas e variam por nível. Reduzir o escopo permite fazer bem feito | 2026-12-23 |
| D9 | DISPENSADO nunca prova matrícula ativa. Matrícula só com dispensa é indeterminada, e com cancelamento é cancelada | Uma matrícula cancelada pode ter linhas dispensadas | 2026-12-23 |
| D10 | A matrícula é identificada por ALUNO e a pessoa por PESSOA. O CPF não entra | O relatório já traz as duas chaves, e o CPF seria um dado sensível a mais sem necessidade | 2026-12-23 |
| D11 | O histórico por período entra já na etapa 1 | A base recebe uma carga nova a cada semestre, e os painéis de status dependem de comparar períodos | 2026-12-23 |
| D12 | Dados públicos só para calibrar proporções, nunca como base | Não existe dado público por aluno no formato do relatório: o Inep divulga só contagens por instituição e curso | 2026-12-23 |
| D13 | Carga incremental por comparação de hash: identifica novas, alteradas, inalteradas e ausentes, e guarda o histórico das mudanças | A base é viva. Se hoje há 5.000 matrículas e amanhã 5.001, o pipeline precisa achar a nova e as que mudaram sem reprocessar tudo | 2026-12-23 |

## 8. Pontos em aberto

1. **Concluintes e jubilados.** Este relatório não traz a situação do aluno no curso. Um relatório de situação no curso (formado, jubilado, evadido) é necessário para esses painéis. Sem ele, ficam fora.
2. **Pré-matrícula.** O relatório tem a coluna PRE_MATR_CONFIRMADA. Falta decidir se ela passa a ser usada no lugar do texto da situação.
3. **Matrículas ausentes de um período.** Tratadas pela regra R8 (movimento "Ausente"), ainda em proposta.
4. **Fonte pública do Inep.** Conferir no dicionário de variáveis do arquivo de cursos quais contagens por situação existem (trancados, desvinculados, concluintes). O download é manual.

## 9. Plano

1. Documento de regras e decisões. Concluído.
2. Dados fictícios, regras, anonimização e testes. Concluído.
3. Carga incremental por bloco, com impressão digital por linha, histórico de mudanças e destinos CSV e SQLite. Concluído.
4. PostgreSQL (mesmo código SQL, outra URL) e MongoDB.
5. Google Sheets como destino.
6. Movimentos entre períodos e painéis por coorte.
7. Níveis de especialização, mestrado e doutorado.
