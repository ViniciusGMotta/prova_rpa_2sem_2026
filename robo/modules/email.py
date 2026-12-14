
import csv
import logging
import smtplib
from collections import Counter
from email.message import EmailMessage
from pathlib import Path

from openpyxl import load_workbook

from config.config import Configuracao


logger = logging.getLogger(__name__)


def contar_csv(
    caminho: Path,
    coluna: str = "",
) -> dict:
    """Conta registros e, opcionalmente, valores de uma coluna."""

    if not caminho.is_file():
        raise FileNotFoundError(
            f"Arquivo obrigatório não encontrado: {caminho.name}"
        )

    with caminho.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as arquivo:
        leitor = csv.DictReader(arquivo)

        if not leitor.fieldnames:
            raise ValueError(
                f"CSV sem cabeçalho: {caminho.name}"
            )

        if coluna and coluna not in leitor.fieldnames:
            raise ValueError(
                f"Coluna {coluna} ausente em {caminho.name}"
            )

        registros = list(leitor)

    if coluna:
        return dict(
            Counter(
                str(registro.get(coluna) or "").strip()
                for registro in registros
            )
        )

    return {"total": len(registros)}


def contar_planilha(
    caminho: Path,
) -> dict:
    """Conta faturas, pendências e anomalias do relatório."""

    if not caminho.is_file():
        raise FileNotFoundError(
            "Relatório de faturas não encontrado."
        )

    livro = load_workbook(
        caminho,
        read_only=True,
        data_only=True,
    )

    try:
        abas = {
            "faturas": "faturas",
            "pendencias": "pendencias",
            "anomalias": "anomalias",
        }

        resultado = {}

        for chave, nome_aba in abas.items():
            if nome_aba not in livro.sheetnames:
                raise ValueError(
                    f"Aba obrigatória não encontrada: {nome_aba}"
                )

            aba = livro[nome_aba]

            quantidade = sum(
                1 for linha in aba.iter_rows(
                    min_row=2,
                    values_only=True,
                )
                if any(
                    valor is not None
                    for valor in linha
                )
            )

            resultado[chave] = quantidade

        return resultado

    finally:
        livro.close()


def gerar_resumo(config: Configuracao) -> str:
    """Monta o resumo a partir dos arquivos gerados."""

    pasta = config.PASTA_SAIDA

    pagamentos = contar_csv(
        pasta / "lote_resultado.csv",
        "status",
    )

    faturas = contar_planilha(
        pasta / "relatorio_faturas.xlsx"
    )

    lancamentos = contar_csv(
        pasta / "lancamentos_erp.csv",
        "status",
    )

    catalogo = contar_csv(
        pasta / "catalogo.csv"
    )

    # O portal será incorporado ao resumo
    # quando o módulo Selenium estiver pronto.
    caminho_portal = pasta / "portal_aprovacoes.csv"

    if caminho_portal.is_file():
        portal = contar_csv(
            caminho_portal,
            "status",
        )

        texto_portal = (
            f"Aprovadas: {portal.get('APROVADO', 0)}\n"
            f"Aguardando humano: "
            f"{portal.get('AGUARDANDO_HUMANO', 0)}"
        )
    else:
        texto_portal = (
            "Portal ainda não executado."
        )

    mensagem = f"""
RPA ContaFacil - Resumo da execução
Robô: {config.BOT_NAME}
RA: {config.RA}

========================================
1. PAGAMENTOS
========================================
Aprovados: {pagamentos.get('APROVADO', 0)}
Auditoria: {pagamentos.get('AUDITORIA', 0)}
Rejeitados: {pagamentos.get('REJEITADO_CADASTRO', 0)}
Erros críticos: {pagamentos.get('ERRO_CRITICO', 0)}
Não processados: {pagamentos.get('NAO_PROCESSADO', 0)}

========================================
2. FATURAS PDF
========================================
Faturas válidas: {faturas['faturas']}
Pendências: {faturas['pendencias']}
Anomalias: {faturas['anomalias']}

========================================
3. LANÇAMENTOS NO ERP
========================================
Lançados nesta execução: {lancamentos.get('LANCADO', 0)}
Já lançados: {lancamentos.get('JA_LANCADO', 0)}
Falhas: {lancamentos.get('FALHA', 0)}

========================================
4. CATÁLOGO
========================================
Produtos coletados: {catalogo['total']}

========================================
5. PORTAL
========================================
{texto_portal}

========================================
RELATÓRIO ANEXADO
========================================
relatorio_faturas.xlsx

Mensagem automática do robô ContaFacil.
"""

    return mensagem.strip()


def executar_email(config: Configuracao) -> bool:
    """Envia o resumo por SMTP com o Excel anexado."""

    if not config.EMAIL_REMETENTE:
        logger.error(
            "EMAIL_REMETENTE não configurado."
        )
        return False

    if not config.EMAIL_DESTINATARIO:
        logger.error(
            "EMAIL_DESTINATARIO não configurado."
        )
        return False

    relatorio = (
        config.PASTA_SAIDA
        / "relatorio_faturas.xlsx"
    )

    try:
        texto = gerar_resumo(config)

        mensagem = EmailMessage()

        mensagem["From"] = config.EMAIL_REMETENTE
        mensagem["To"] = config.EMAIL_DESTINATARIO
        mensagem["Subject"] = (
            "[RPA ContaFacil] Resumo da execucao"
        )

        mensagem.set_content(texto)

        with relatorio.open("rb") as arquivo:
            mensagem.add_attachment(
                arquivo.read(),
                maintype="application",
                subtype=(
                    "vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
                filename="relatorio_faturas.xlsx",
            )

        logger.info(
            "Conectando ao servidor SMTP."
        )

        with smtplib.SMTP(
            config.SMTP_HOST,
            config.SMTP_PORTA,
            timeout=config.TIMEOUT_SEGUNDOS,
        ) as servidor:

            if config.SMTP_TLS:
                servidor.starttls()

            if config.SMTP_USUARIO:
                servidor.login(
                    config.SMTP_USUARIO,
                    config.SMTP_SENHA,
                )

            servidor.send_message(mensagem)

        print("\nEMAIL ENVIADO COM SUCESSO")
        print(
            f"Destinatário: {config.EMAIL_DESTINATARIO}"
        )
        print(
            "Assunto: [RPA ContaFacil] Resumo da execucao"
        )
        print("Anexo: relatorio_faturas.xlsx")

        logger.info(
            "Resumo enviado via SMTP."
        )

        return True

    except (
        OSError,
        ValueError,
        KeyError,
        smtplib.SMTPException,
    ) as erro:
        logger.error(
            "Falha no envio do e-mail: %s",
            erro,
        )

        return False
