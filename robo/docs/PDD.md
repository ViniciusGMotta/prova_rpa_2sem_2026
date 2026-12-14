# PDD — Automação de Contas a Pagar

**Projeto:** RPA ContaFacil BPO  
**RA:** 6326146  
**Data:** 13/12/2026  
**Versão:** 1.0

## 1. Objetivo

O objetivo deste projeto é automatizar atividades repetitivas do setor de Contas a Pagar da empresa fictícia ContaFacil BPO.

O processo envolve recebimento e validação de pagamentos, consulta de fornecedores, lançamento de informações em sistemas, leitura de faturas, aprovação de documentos e comunicação dos resultados.

A automação busca reduzir erros de digitação, diminuir o tempo gasto em atividades manuais e melhorar a rastreabilidade das operações.

Decisões que envolvem valores acima dos limites definidos ou informações inconsistentes devem continuar sob responsabilidade humana.

## 2. Matriz de viabilidade

| Etapa | Regras claras | Dados estruturados | Volume e repetição | Estabilidade | Decisão |
|---|---|---|---|---|---|
| Processamento de lotes CSV | Sim | Sim | Alta | Alta | Automatizar |
| Consulta de fornecedores no Excel | Sim | Sim | Alta | Alta | Automatizar |
| ERP Desktop | Sim | Sim | Alta | Média | Automatizar com supervisão |
| Portal de fornecedores | Sim | Sim | Alta | Média | Automatizar com controles |
| Consulta do catálogo | Sim | Sim | Média | Média | Automatizar |
| Leitura de faturas PDF | Parcial | Parcial | Alta | Média | Automatizar com validação |
| Lançamento pela API do ERP | Sim | Sim | Alta | Alta | Automatizar |
| Envio de e-mail | Sim | Sim | Alta | Alta | Automatizar |
| Aprovação acima da alçada | Sim | Sim | Variável | Alta | Manter decisão humana |
| Resolução de pendências documentais | Parcial | Não | Variável | Baixa | Encaminhar a humano |

**Justificativa:** atividades com regras objetivas e dados padronizados são adequadas para automação. Já a resolução de documentos ilegíveis, divergências cadastrais e aprovações acima dos limites exige análise humana.

A interface do ERP Desktop e a do portal web apresentam maior risco de alteração visual, exigindo verificações antes de executar ações.

## 3. Processo atual — AS-IS

Antes da automação, o processo é realizado manualmente:

1. O funcionário recebe arquivos contendo pagamentos.
2. Confere os valores, datas e CNPJs dos fornecedores.
3. Consulta a planilha de fornecedores para identificar informações cadastrais.
4. Verifica os limites financeiros estabelecidos pela empresa.
5. Separa pagamentos aprovados daqueles que precisam de auditoria.
6. Digita os pagamentos aprovados no ERP Desktop.
7. Acessa o portal de fornecedores e consulta as faturas pendentes.
8. Aprova as faturas que estão dentro da alçada permitida.
9. Consulta o catálogo de produtos e preços.
10. Abre os PDFs das faturas e transcreve suas informações para uma planilha.
11. Lança as faturas no ERP.
12. Envia um resumo da execução ao responsável.

Esse processo apresenta riscos de erro humano, duplicidade de lançamentos e demora na conferência dos documentos.

## 4. Processo automatizado — TO-BE

O processo proposto com o robô segue estas etapas:

1. Carregar as configurações e credenciais por variáveis de ambiente.
2. Ler os três lotes CSV de pagamentos.
3. Normalizar valores, datas e CNPJs.
4. Consultar a planilha de fornecedores e aplicar regras de aprovação.
5. Gerar o arquivo `lote_resultado.csv`.
6. Lançar os pagamentos aprovados no ERP Desktop, quando esse comando for executado.
7. Acessar o catálogo web, respeitar o `robots.txt` e gerar `catalogo.csv`.
8. Ler as faturas PDF, consultar cotações e gerar o relatório Excel.
9. Enviar os lançamentos das faturas à API do ERP.
10. Consultar e processar as pendências do portal de fornecedores.
11. Gerar um resumo da execução e enviá-lo por e-mail.
12. Registrar logs e salvar informações de execução para evitar duplicidades.

O comando `tudo` deverá executar lote, catálogo, faturas, ERP, portal e e-mail, nessa ordem. A etapa Desktop será executada separadamente.

## 5. Regras de negócio

### 5.1. Pagamentos em lote

As regras devem ser aplicadas na seguinte ordem:

1. **ERRO_CRITICO:** valor inválido ou menor ou igual a zero. O lote atual é interrompido e os registros seguintes são marcados como `NAO_PROCESSADO`.
2. **REJEITADO_CADASTRO:** CNPJ inválido.
3. **AUDITORIA:** pagamento acima de `LIMITE_ALCADA`.
4. **AUDITORIA:** pagamento da categoria Marketing acima de `LIMITE_MARKETING`.
5. **APROVADO:** pagamento que não apresenta nenhuma das condições anteriores.

Os limites padrão são R$ 10.000,00 para alçada e R$ 5.000,00 para Marketing. Ambos são configuráveis, não devendo ficar fixos dentro das regras de decisão.

Um erro crítico em um lote não deve impedir a leitura dos outros lotes.

### 5.2. Portal de fornecedores

- Faturas até o limite de alçada podem ser aprovadas pelo robô.
- Faturas acima do limite recebem o status `AGUARDANDO_HUMANO`.
- Cada aprovação deve utilizar o centro de custo correspondente à categoria.
- A observação deve identificar a execução pelo RA configurado.
- Os protocolos de aprovação devem ser registrados para auditoria.

### 5.3. Faturas PDF

O robô deve extrair número da fatura, documento do fornecedor, datas, moeda, valor e contato.

Quando necessário, valores em moeda estrangeira serão convertidos para reais utilizando a cotação obtida pela API.

As faturas com problemas devem ser registradas como pendências, sem lançamento automático.

Também serão verificadas anomalias como números duplicados, vencimento anterior à emissão e valores acima do limite financeiro.

## 6. Exceções e tratamento

| Situação | Tratamento |
|---|---|
| CSV ausente ou ilegível | Registrar erro e continuar com os outros lotes |
| Valor de pagamento inválido | ERRO_CRITICO e interrupção do lote |
| CNPJ inválido | REJEITADO_CADASTRO |
| Pagamento acima da alçada | AUDITORIA |
| Fatura acima da alçada no portal | AGUARDANDO_HUMANO |
| PDF ilegível | Registrar ARQUIVO_ILEGIVEL |
| Campo obrigatório ausente no PDF | Registrar CAMPO_AUSENTE |
| Fornecedor não cadastrado | Registrar FORNECEDOR_NAO_CADASTRADO |
| Falha temporária de API | Tentar novamente dentro do limite configurado |
| Credencial inválida | Registrar falha e encerrar a integração afetada |
| ERP Desktop não aberto | Encerrar a automação Desktop sem digitar |
| Interrupção da execução | Preservar os itens concluídos para posterior retomada |

Os erros devem ser registrados em logs. Sempre que possível, uma falha individual não deve interromper o processamento dos demais itens.

## 7. Sistemas, credenciais, entradas e saídas

| Etapa | Sistema ou ferramenta | Entrada | Saída |
|---|---|---|---|
| Configuração | Python e `.env` | Variáveis de ambiente | Configurações carregadas |
| Pagamentos | Python e CSV | `dados/lotes/*.csv` e fornecedores.xlsx | `lote_resultado.csv` |
| ERP Desktop | Tkinter e PyAutoGUI | Pagamentos aprovados | Lançamentos e capturas de tela |
| Catálogo | HTTP, Requests e BeautifulSoup | Catálogo web | `catalogo.csv` |
| Faturas | PDFs, Regex e Excel | `dados/faturas/*.pdf` e fornecedores.xlsx | `relatorio_faturas.xlsx` |
| API ERP | API REST | Faturas válidas | `lancamentos_erp.csv` |
| Portal | Selenium | Faturas pendentes | `portal_pendencias.csv` e `portal_aprovacoes.csv` |
| E-mail | SMTP | Resultados e relatório | Mensagem com anexo |

Os sistemas web e as APIs estão disponíveis em `localhost:8000`, conforme o ambiente de teste. O SMTP utiliza `localhost:1025`.

Usuários, senhas e tokens devem ser obtidos do arquivo `.env` ou de variáveis de ambiente. O arquivo `.env` não deve ser enviado ao GitHub.

O arquivo `.env.example` deve conter somente a estrutura necessária para configurar o projeto.

## 8. Controles internos e riscos

### 8.1. Limite de alçada

O valor de `LIMITE_ALCADA` deve ser definido e autorizado pelo gestor financeiro da empresa, de acordo com sua política de pagamentos.

O robô apenas aplica esse limite e não deve alterá-lo por iniciativa própria.

Os pagamentos acima da alçada são direcionados para auditoria ou aprovação humana.

### 8.2. Segregação de funções

Existe risco quando o mesmo robô realiza lançamentos financeiros e também aprova operações.

Isso pode permitir que uma operação incorreta seja registrada e aprovada sem uma segunda conferência.

**Recomendação:** separar as permissões de lançamento e aprovação, mantendo aprovação humana para operações sensíveis ou de maior valor. Também é recomendado registrar o usuário, a data e o protocolo de cada ação.

### 8.3. Duplicidade de lançamentos

A execução repetida do robô pode provocar lançamentos duplicados.

Para reduzir esse risco, o projeto deve manter um histórico de itens concluídos e verificar se cada operação já foi realizada antes de enviá-la novamente.

No ERP via API, uma resposta indicando que o lançamento já existe deve ser tratada separadamente de uma falha.

### 8.4. Interrupções e retomada

Se a execução for interrompida, os resultados já confirmados devem permanecer registrados em `estado/estado.json`.

Ao reiniciar, o robô deverá continuar apenas os itens ainda pendentes.

Se o sistema externo confirmar uma operação, mas o robô for interrompido antes de salvar o estado, será necessário consultar a situação externa antes de repetir a ação.

Em caso de divergência, deve prevalecer a confirmação verificada no sistema de destino, evitando lançamentos e aprovações duplicados.

O estado será limpo apenas quando o operador solicitar uma nova execução completa com a opção prevista para esse fim.

### 8.5. Logs e rastreabilidade

Os logs devem registrar início e término das etapas, erros, avisos e resultados, sem expor senhas, tokens ou dados pessoais desnecessários.

As operações financeiras devem ser acompanhadas por identificadores e evidências de execução.

## 9. Segurança e conformidade

- Não incluir credenciais no código-fonte.
- Não alterar arquivos originais da pasta `dados/`.
- Não modificar diretamente os registros internos dos sistemas.
- Respeitar as permissões do catálogo web.
- Não aprovar operações acima dos limites autorizados.
- Registrar erros e eventos relevantes.
- Encaminhar documentos problemáticos à análise humana.

## 10. Critérios de aceitação

A automação será considerada validada quando:

1. Os arquivos CSV forem processados corretamente.
2. As regras de aprovação e auditoria forem respeitadas.
3. Os arquivos de saída apresentarem os formatos exigidos.
4. Os lançamentos e as aprovações não forem duplicados.
5. Os relatórios identificarem pendências e anomalias.
6. Os testes automatizados passarem.
7. As integrações funcionarem no ambiente disponibilizado.
8. As credenciais permanecerem protegidas.
9. A execução puder ser retomada após interrupção.

## 11. Situação da implementação

Na data de 14/12/2026, os módulos de configuração, processamento de lotes, ERP Desktop, catálogo, leitura de faturas, integração com a API do ERP, portal de fornecedores e envio de e-mail foram implementados.

Durante o desenvolvimento, foram obtidos os seguintes resultados:

| Teste realizado | Resultado |
|---|---|
| Leitura de faturas PDF | 12 faturas válidas, 3 pendências e 1 anomalia |
| ERP Desktop | 7 pagamentos enviados |
| API do ERP | 12 lançamentos realizados sem falhas finais |
| Segunda execução do ERP | 12 registros já lançados, com zero novas tentativas |
| Portal de fornecedores | 10 aprovações, 3 aguardando análise humana e nenhuma falha |
| Envio de e-mail | Enviado com sucesso |
| Segunda execução do e-mail | Reenvio bloqueado |
| Consulta de cotações | USD e EUR consultados em 3,061 segundos |
| Execução do comando tudo | 6 de 6 etapas concluídas |

Durante os testes, ocorreu uma indisponibilidade temporária da API do ERP. O mecanismo de novas tentativas permitiu concluir o lançamento.

O controle de estado demonstrou funcionamento nos testes de repetição do ERP e do envio de e-mail.

Ainda será realizada uma execução final em ambiente limpo, acompanhada da conferência dos arquivos de saída, dos testes automatizados e dos requisitos técnicos da prova.