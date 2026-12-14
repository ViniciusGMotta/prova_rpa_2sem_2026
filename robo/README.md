# RPA ContaFacil — Automação de Contas a Pagar

**RA:** 6326146  
**Projeto:** Prova RPA — 2º semestre de 2026  
**Linguagem:** Python 3  
**Ambiente:** Windows, navegador Chrome e sistemas locais da ContaFacil

## 1. Objetivo

Este projeto automatiza atividades do departamento de Contas a Pagar da empresa fictícia ContaFacil BPO.

O robô realiza processamento de lotes de pagamentos, validação de fornecedores, coleta de preços, leitura de faturas em PDF, geração de relatórios, integração com o ERP, aprovação de faturas no portal e envio de resumo por e-mail.

Também utiliza logs, tratamento de exceções e controle de operações já concluídas.

## 2. Funcionalidades

| Comando | Funcionalidade |
|---|---|
| `config` | Exibe as configurações e os respectivos tipos, protegendo credenciais |
| `lote` | Lê três lotes CSV e aplica as regras de aprovação e auditoria |
| `desktop` | Lança pagamentos aprovados no ERP Desktop com PyAutoGUI |
| `catalogo` | Coleta produtos e preços do catálogo com Requests e BeautifulSoup |
| `faturas` | Lê PDFs, consulta cotações e gera relatório Excel |
| `erp` | Envia faturas válidas à API REST do ERP |
| `portal` | Consulta e aprova faturas com Selenium |
| `email` | Envia resumo por SMTP com o Excel anexado |
| `tudo` | Executa lote, catálogo, faturas, ERP, portal e e-mail |

O comando `desktop` é independente e não faz parte da execução `tudo`.

## 3. Instalação

### Pré-requisitos

- Python 3 instalado.
- Chrome instalado.
- Ambiente Windows para a automação Desktop.
- Acesso aos arquivos e sistemas locais disponibilizados com a prova.

Na raiz do repositório, execute:

```powershell
cd robo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Se a ativação do ambiente virtual for bloqueada pelo PowerShell, é possível executar o interpretador diretamente em `.venv\Scripts\python.exe`, sem alterar as políticas de segurança.

### Configuração

Copie o arquivo de exemplo:

```powershell
Copy-Item .env.example .env
```

Preencha no `.env` as credenciais e configurações necessárias para os serviços.

As variáveis incluem identificação do robô, RA, limites de aprovação, URLs, credenciais do portal, token da API, configurações SMTP e endereços de e-mail.

Os limites padrão são:

- `LIMITE_ALCADA=10000.00`
- `LIMITE_MARKETING=5000.00`

Esses valores podem ser modificados sem alterar o código-fonte.

**Segurança:** o arquivo `.env` contém credenciais e não deve ser enviado ao GitHub.

## 4. Iniciar os sistemas locais

Abra um terminal na raiz do repositório e execute:

```powershell
python sistema/servidor.py
```

Mantenha o servidor aberto durante os testes das integrações web, API e SMTP.

O ambiente disponibiliza:

- Portal: `http://localhost:8000/portal/login.html`
- Catálogo: `http://localhost:8000/catalogo/`
- API de cotação: `http://localhost:8000/api/cotacao/USD-BRL`
- API ERP: `http://localhost:8000/api/erp/lancamentos`
- SMTP: `localhost:1025`

Para reiniciar os registros externos no cenário de teste, a prova disponibiliza:

```powershell
python sistema/servidor.py --reset
```

**Atenção:** o `--reset` redefine os registros do servidor. Se o estado local ainda contiver operações confirmadas, ele poderá divergir da situação real do sistema.

## 5. Executar o robô

Em outro terminal, dentro de `robo`:

```powershell
python main.py config
python main.py lote
python main.py catalogo
python main.py faturas
python main.py erp
python main.py portal
python main.py email
```

Para executar a sequência integrada:

```powershell
python main.py tudo
```

A ordem da execução é:

1. Processamento de lotes.
2. Coleta do catálogo.
3. Leitura das faturas.
4. Lançamentos na API do ERP.
5. Consulta e aprovação no portal.
6. Envio do e-mail.

Para limpar o estado local e iniciar uma nova execução:

```powershell
python main.py tudo --limpar-estado
```

Essa opção apaga o histórico local do robô, mas não desfaz operações confirmadas nos sistemas externos.

## 6. ERP Desktop

Abra a interface gráfica, a partir da raiz do repositório:

```powershell
python sistema/erp_desktop.py
```

Com a janela aberta, execute no terminal da pasta `robo`:

```powershell
python main.py desktop
```

O robô utiliza PyAutoGUI para preencher os campos dos pagamentos aprovados.

A automação verifica a janela antes de digitar e mantém o mecanismo de segurança `FAILSAFE` habilitado.

As capturas de tela são armazenadas em `robo/saida/evidencias/`.

A automação visual depende da posição da janela e da escala da tela. Caso a interface seja alterada, as coordenadas precisam ser revisadas.

## 7. Arquivos de saída

Os resultados ficam em `robo/saida/`.

| Arquivo | Conteúdo |
|---|---|
| `lote_resultado.csv` | Pagamentos, validações e status |
| `catalogo.csv` | Produtos, fornecedores, preços e promoções |
| `relatorio_faturas.xlsx` | Relatório de faturas em quatro abas |
| `lancamentos_erp.csv` | Resultados dos lançamentos enviados à API |
| `portal_pendencias.csv` | Faturas encontradas no portal |
| `portal_aprovacoes.csv` | Aprovações, centros de custo, status e protocolos |
| `evidencias/` | Capturas da automação Desktop |

O relatório Excel contém as abas `faturas`, `pendencias`, `resumo_fornecedor` e `anomalias`.

Os logs são registrados em `robo/saida/logs/`.

## 8. Regras de negócio

### Processamento de lotes

O robô aplica as regras na ordem:

1. Valor inválido ou menor ou igual a zero: `ERRO_CRITICO`, interrompendo o lote.
2. CNPJ inválido: `REJEITADO_CADASTRO`.
3. Valor acima do limite de alçada: `AUDITORIA`.
4. Pagamento de Marketing acima do limite específico: `AUDITORIA`.
5. Demais registros válidos: `APROVADO`.

Os registros após um erro crítico são identificados como `NAO_PROCESSADO`, sem impedir a leitura dos outros lotes.

### Faturas

O robô extrai dados dos PDFs, consulta fornecedores cadastrados, converte moedas estrangeiras para BRL e identifica pendências e anomalias.

Arquivos ilegíveis, campos ausentes e fornecedores não cadastrados devem ser registrados como pendências.

### Portal

O robô aprova faturas dentro do limite configurado, seleciona o centro de custo correspondente e registra o protocolo da aprovação.

Valores acima da alçada recebem `AGUARDANDO_HUMANO`.

## 9. Decisões técnicas

### 9.1. Separação em módulos

**Decisão:** organizar as etapas em arquivos independentes dentro de `modules/`.

**Motivo:** facilita testes, manutenção e identificação de falhas.

**Alternativa descartada:** colocar toda a automação em um único arquivo Python, o que aumentaria o acoplamento.

### 9.2. Selenium para o portal

**Decisão:** utilizar Selenium com esperas explícitas.

**Motivo:** o portal possui tabela paginada, campos dinâmicos, iframe, confirmação e nova aba de comprovante.

**Alternativa descartada:** utilizar somente Requests para executar as ações, pois isso não demonstraria a automação da interface web exigida na prova.

### 9.3. PyAutoGUI para o ERP Desktop

**Decisão:** preencher os campos com mouse e teclado por meio do PyAutoGUI.

**Motivo:** o ERP é um aplicativo gráfico e a prova exige interação pela interface.

**Alternativa descartada:** gravar diretamente nos arquivos de registros do ERP, pois isso não representaria o uso real da aplicação.

### 9.4. Estado persistente para evitar duplicidade

**Decisão:** registrar operações confirmadas em `estado/estado.json` e consultar os resultados anteriores.

**Motivo:** uma nova execução não deve repetir lançamentos e aprovações já confirmados.

**Alternativa descartada:** tratar cada execução como totalmente nova, o que poderia causar operações duplicadas.

### 9.5. Concorrência e cotações assíncronas

**Decisão:** usar fila de tarefas e múltiplos trabalhadores no processamento da API do ERP, além de `asyncio.gather()` para consultar as cotações USD e EUR em paralelo.

**Motivo:** aproveitar operações de entrada e saída sem bloquear desnecessariamente o processamento.

**Alternativa descartada:** executar todas as requisições de forma estritamente sequencial.

## 10. Tratamento de falhas e continuidade

O robô utiliza:

- Tratamento de exceções nas integrações.
- Logs em arquivo e terminal.
- Tentativas adicionais em falhas temporárias do ERP.
- Arquivo de estado para operações confirmadas.
- Persistência de resultados para retomada.

Respostas definitivas de erro não devem provocar tentativas ilimitadas.

No ERP, uma operação identificada como já existente é registrada com status `JA_LANCADO`.

O controle do portal reutiliza protocolos de aprovações anteriores.

O módulo de e-mail registra os resumos já enviados e evita reenviar conteúdo equivalente enquanto a confirmação estiver preservada no estado.

## 11. Limitações conhecidas e melhorias

### Limitação 1 — Dependência visual do ERP Desktop

A automação Desktop utiliza posições da interface gráfica. Mudanças na resolução, na escala ou no layout podem provocar preenchimento incorreto.

**Possível melhoria:** implementar reconhecimento de elementos por imagem, validações adicionais de foco e confirmação individual de cada gravação.

### Limitação 2 — Interrupção entre confirmação externa e gravação do estado

Uma operação pode ser aceita pelo sistema externo, mas o robô ser interrompido antes de registrar sua confirmação local.

No envio de e-mail, isso pode provocar duplicidade após uma nova execução.

**Possível melhoria:** utilizar identificadores de idempotência aceitos pelo sistema externo, consulta de confirmação antes do reenvio e reconciliação automática.

### Limitação 3 — Alterações no HTML

O módulo Selenium depende de seletores e elementos da interface do portal.

**Possível melhoria:** utilizar atributos estáveis para automação e ampliar os testes de integração.

### Limitação 4 — Estado local e servidor redefinido separadamente

O `--limpar-estado` não altera registros já gravados no ERP ou no portal. Da mesma forma, o `--reset` do servidor não atualiza o arquivo de estado do robô.

**Possível melhoria:** oferecer uma etapa de reconciliação que compare o estado local com os sistemas externos antes de retomar ou repetir operações.

## 12. Testes

Os testes automatizados disponíveis utilizam `unittest`.

Dentro de `robo`, execute:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

Também devem ser conferidos os resultados das execuções integradas, a contagem dos registros e o conteúdo dos arquivos CSV e Excel.

Nos testes realizados com os dados originais, foram observados:

| Etapa | Resultado observado |
|---|---|
| Lotes | 19 registros |
| Testes unitários | 14 testes aprovados |
| Desktop | 7 pagamentos registrados |
| Catálogo | 27 produtos |
| Faturas | 12 válidas, 3 pendências e 1 anomalia |
| ERP API | 12 lançamentos, sem novas tentativas na segunda execução |
| Portal | 13 faturas, 10 aprovadas e 3 aguardando humano |
| E-mail | Envio aceito pelo SMTP e repetição ignorada |
| Execução `tudo` | 6 de 6 etapas concluídas |

Esses resultados correspondem ao ambiente e às configurações utilizados durante o desenvolvimento. Não substituem a validação final com o ambiente redefinido.

## 13. Documentação complementar

- `docs/PDD.md`: desenho do processo, regras, exceções e controles.
- `docs/USO_DE_IA.md`: registro da utilização de inteligência artificial no desenvolvimento.

## 14. Segurança

- Credenciais devem permanecer em `.env`.
- Não versionar `.env`, `estado/` ou logs.
- Não modificar diretamente os arquivos originais de `dados/` e `sistema/`.
- Não ultrapassar os limites de aprovação configurados.
- Respeitar o `robots.txt` do catálogo.
- Conferir os registros externos antes de repetir operações potencialmente duplicadas.