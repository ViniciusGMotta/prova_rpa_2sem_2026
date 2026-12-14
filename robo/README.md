# RPA ContaFacil

**RA:** 6326146  
**Linguagem:** Python 3  
**Projeto:** Prova RPA — 2º semestre de 2026

## 1. Objetivo

Automatizar o processo de Contas a Pagar da ContaFacil BPO, desde a leitura dos pagamentos e faturas até os lançamentos no ERP, aprovações no portal e envio do relatório por e-mail.

## 2. Instalação

É necessário ter Python, Windows e Google Chrome.

Na raiz do projeto, execute:

```powershell
cd robo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Preencha as configurações e credenciais no `.env`.

## 3. Execução

Na raiz do projeto, inicie o servidor:

```powershell
python sistema/servidor.py
```

Em outro terminal, dentro da pasta `robo`, execute:

```powershell
python main.py tudo
```

Comandos disponíveis:

| Comando | Função |
|---|---|
| `config` | Exibe as configurações |
| `lote` | Processa os pagamentos |
| `catalogo` | Coleta produtos e preços |
| `faturas` | Lê PDFs e gera o Excel |
| `erp` | Realiza lançamentos pela API |
| `portal` | Aprova faturas |
| `email` | Envia o relatório |
| `desktop` | Registra pagamentos no ERP Desktop |
| `tudo` | Executa as etapas, exceto Desktop |

Para executar o Desktop, abra o sistema pela raiz do projeto:

```powershell
python sistema/erp_desktop.py
```

Depois, dentro de `robo`:

```powershell
python main.py desktop
```

Para reiniciar o ambiente de testes, utilize `python sistema/servidor.py --reset` e depois `python main.py tudo --limpar-estado` na pasta `robo`.

Limpar o estado local não desfaz operações realizadas no servidor.

## 4. Arquitetura

O `main.py` organiza a execução dos módulos. Os resultados ficam na pasta `saida/`.

```mermaid
flowchart TD
    A[main.py] --> B[Lotes]
    A --> C[Catalogo]
    A --> D[Faturas]
    A --> E[ERP API]
    A --> F[Portal]
    A --> G[Email]
    A --> H[Desktop]

    I[dados/lotes] --> B
    J[fornecedores.xlsx] --> B
    J --> D
    K[dados/faturas] --> D
    L[API de cotacao] --> D
    M[Catalogo web] --> C

    B --> N[lote_resultado.csv]
    N --> H
    C --> O[catalogo.csv]
    D --> P[relatorio_faturas.xlsx]
    P --> E
    E --> Q[lancamentos_erp.csv]
    F --> R[portal_pendencias.csv]
    F --> S[portal_aprovacoes.csv]
    H --> T[Evidencias]

    N --> G
    O --> G
    P --> G
    Q --> G
    S --> G
    G --> U[SMTP]
```

## 5. Decisões técnicas

- **Módulos:** separei as funcionalidades para conseguir testar cada etapa sem precisar executar o robô inteiro. Colocar tudo no `main.py` dificultaria as correções.
- **Selenium:** utilizado no portal por causa da paginação, iframe e abertura de comprovantes. Requests sozinho não atenderia à automação da interface.
- **PyAutoGUI:** utilizado para preencher o ERP Desktop, em vez de alterar diretamente os arquivos do sistema.
- **Estado local:** no segundo teste do ERP, as 12 faturas foram reconhecidas sem novos lançamentos. Sem esse controle, poderiam ocorrer duplicidades.
- **Concorrência:** utilizei trabalhadores no ERP e `asyncio.gather()` nas cotações, evitando realizar todas as consultas em sequência.

## 6. Limitações e melhorias

- O ERP Desktop depende da posição da janela. Uma melhoria seria localizar os campos por reconhecimento de imagem.
- Se o robô for interrompido antes de salvar o estado, uma operação pode ser repetida. Uma melhoria seria consultar o sistema externo antes de tentar novamente.
- Mudanças no HTML do portal podem afetar os seletores do Selenium.

## 7. Testes realizados

| Etapa | Resultado |
|---|---|
| Lotes | 19 registros |
| Testes unitários | 14 aprovados |
| Desktop | 7 pagamentos |
| Catálogo | 27 produtos |
| Faturas | 12 válidas, 3 pendências e 1 anomalia |
| ERP | 12 lançamentos |
| Portal | 10 aprovadas e 3 aguardando humano |
| E-mail | Enviado com sucesso |
| Cotações | 3,061 segundos |
| Execução completa | 6 de 6 etapas |

Os testes de repetição do ERP e do e-mail também funcionaram sem duplicar as operações.

Para executar os testes unitários:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

Os resultados acima são dos testes realizados durante o desenvolvimento.

## 8. Documentação e segurança

- `docs/PDD.md`: descrição do processo e regras de negócio.
- `docs/USO_DE_IA.md`: registro do uso de inteligência artificial.
- `saida/`: relatórios, resultados e evidências.

As credenciais ficam no `.env`. Esse arquivo, o estado local e os logs não devem ser enviados ao GitHub.

Os arquivos originais de `dados/` e `sistema/` devem ser preservados.