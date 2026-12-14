
import csv
import hashlib
import json
import logging
import os
import smtplib

from collections import Counter
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from openpyxl import load_workbook

from config.config import Configuracao


logger = logging.getLogger(__name__)


# =============================================
# LEITURA DOS RESULTADOS
# =============================================

def ler_csv(caminho: Path) -> list[dict]:
    """Lê os registros de um CSV obrigatório."""

    if not caminho.is_file():
        raise FileNotFoundError(
            f"Arquivo não encontrado: {caminho.name}"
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

        return list(leitor)


def ler_relatorio(caminho: Path) -> dict:
    """Lê as abas relevantes do relatório Excel."""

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
        resultado = {}

        for nome in (
            "faturas",
            "pendencias",
            "anomalias",
        ):
            if nome not in livro.sheetnames:
                raise ValueError(
                    f"Aba obrigatória ausente: {nome}"
                )

            aba = livro[nome]
            linhas = aba.iter_rows(values_only=True)

            cabecalho = [
                str(campo)
                for campo in next(linhas)
            ]

            registros = []

            for valores in linhas:
                if not any(
                    valor is not None
                    for valor in valores
                ):
                    continue

                registros.append({
                    coluna: str(valor) if valor is not None else ""
                    for coluna, valor in zip(
                        cabecalho,
                        valores,
                    )
                })

            resultado[nome] = registros

        return resultado

    finally:
        livro.close()


def contar_status(
    registros: list[dict],
) -> dict:
    """Conta os status presentes nos registros."""

    return dict(
        Counter(
            str(item.get("status") or "").strip()
            for item in registros
        )
    )


# =============================================
# RESUMO
# =============================================

def carregar_resultados(config: Configuracao) -> dict:
    """Reúne os dados dos módulos anteriores."""

    pasta = config.PASTA_SAIDA

    dados = {
        "pagamentos": ler_csv(
            pasta / "lote_resultado.csv"
        ),
        "catalogo": ler_csv(
            pasta / "catalogo.csv"
        ),
        "relatorio": ler_relatorio(
            pasta / "relatorio_faturas.xlsx"
        ),
        "erp": ler_csv(
            pasta / "lancamentos_erp.csv"
        ),
    }

    portal = pasta / "portal_aprovacoes.csv"

    if portal.is_file():
        dados["portal"] = ler_csv(portal)
    else:
        dados["portal"] = None

    return dados


def gerar_resumo(
    config: Configuracao,
    dados: dict,
) -> str:
    """Monta o texto do e-mail."""

    pagamentos = contar_status(
        dados["pagamentos"]
    )

    erp = contar_status(
        dados["erp"]
    )

    portal = (
        contar_status(dados["portal"])
        if dados["portal"] is not None
        else {}
    )

    relatorio = dados["relatorio"]

    if dados["portal"] is None:
        texto_portal = "Portal ainda não executado."
    else:
        texto_portal = (
            f"Aprovadas: {portal.get('APROVADA', 0)}\n"
            f"Aguardando humano: "
            f"{portal.get('AGUARDANDO_HUMANO', 0)}"
        )

    return f"""
RPA ContaFacil - Resumo da execução

Robô: {config.BOT_NAME}
RA: {config.RA}

========================================
PAGAMENTOS
========================================
Aprovados: {pagamentos.get('APROVADO', 0)}
Auditoria: {pagamentos.get('AUDITORIA', 0)}
Rejeitados: {pagamentos.get('REJEITADO_CADASTRO', 0)}
Erros críticos: {pagamentos.get('ERRO_CRITICO', 0)}
Não processados: {pagamentos.get('NAO_PROCESSADO', 0)}

========================================
FATURAS PDF
========================================
Faturas válidas: {len(relatorio['faturas'])}
Pendências: {len(relatorio['pendencias'])}
Anomalias: {len(relatorio['anomalias'])}

========================================
LANÇAMENTOS NO ERP
========================================
Lançados: {erp.get('LANCADO', 0)}
Já lançados: {erp.get('JA_LANCADO', 0)}
Falhas: {erp.get('FALHA', 0)}

========================================
CATÁLOGO
========================================
Produtos coletados: {len(dados['catalogo'])}

========================================
PORTAL DE FORNECEDORES
========================================
{texto_portal}

Relatório anexado: relatorio_faturas.xlsx

Mensagem automática do robô ContaFacil.
""".strip()


# =============================================
# IDENTIFICAÇÃO DO RESUMO
# =============================================

def gerar_identificador(
    config: Configuracao,
    dados: dict,
) -> str:
    """
    Identifica o conteúdo de um resumo.

    LANCADO e JA_LANCADO representam uma
    operação já confirmada e, por isso,
    não provocam um novo e-mail.
    """

    erp_normalizado = []

    for registro in dados["erp"]:
        item = dict(registro)

        if item.get("status") in {
            "LANCADO",
            "JA_LANCADO",
        }:
            item["status"] = "CONFIRMADO"

        # Tentativas não alteram o resultado
        # financeiro do resumo.
        item.pop("tentativas", None)

        erp_normalizado.append(item)

    conteudo = {
        "ra": config.RA,
        "remetente": config.EMAIL_REMETENTE,
        "destinatario": config.EMAIL_DESTINATARIO,
        "pagamentos": dados["pagamentos"],
        "catalogo": dados["catalogo"],
        "relatorio": dados["relatorio"],
        "erp": erp_normalizado,
        "portal": dados["portal"],
    }

    texto = json.dumps(
        conteudo,
        ensure_ascii=False,
        sort_keys=True,
    )

    return hashlib.sha256(
        texto.encode("utf-8")
    ).hexdigest()


# =============================================
# ESTADO PERSISTENTE
# =============================================

def carregar_estado(caminho: Path) -> dict:
    """Lê o estado sem modificar os dados do ERP."""

    if not caminho.exists():
        return {}

    with caminho.open(
        "r",
        encoding="utf-8",
    ) as arquivo:
        estado = json.load(arquivo)

    if not isinstance(estado, dict):
        raise ValueError(
            "O estado.json precisa conter um objeto."
        )

    return estado


def salvar_estado(
    caminho: Path,
    estado: dict,
) -> None:
    """Salva o estado usando arquivo temporário."""

    caminho.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporario = caminho.with_suffix(".tmp")

    with temporario.open(
        "w",
        encoding="utf-8",
    ) as arquivo:
        json.dump(
            estado,
            arquivo,
            indent=2,
            ensure_ascii=False,
        )

    os.replace(
        temporario,
        caminho,
    )


# =============================================
# ENVIO DO E-MAIL
# =============================================

def executar_email(config: Configuracao) -> bool:
    """Envia o resumo apenas se ainda não foi enviado."""

    if (
        not config.EMAIL_REMETENTE
        or not config.EMAIL_DESTINATARIO
    ):
        logger.error(
            "Configure remetente e destinatário no .env."
        )
        return False

    caminho_estado = (
        config.PASTA_ESTADO / "estado.json"
    )

    caminho_excel = (
        config.PASTA_SAIDA / "relatorio_faturas.xlsx"
    )

    try:
        dados = carregar_resultados(config)
        resumo = gerar_resumo(config, dados)

        identificador = gerar_identificador(
            config,
            dados,
        )

        estado = carregar_estado(caminho_estado)

        controle_email = estado.get("email", {})

        if not isinstance(controle_email, dict):
            raise ValueError(
                "Controle de e-mail inválido no estado."
            )

        envios = controle_email.get("envios", {})

        if not isinstance(envios, dict):
            raise ValueError(
                "Histórico de e-mails inválido."
            )

        # Evita repetir o mesmo resumo.
        if identificador in envios:
            print("\nE-MAIL JÁ ENVIADO")
            print(
                "Resumo já confirmado anteriormente."
            )
            print(
                "Nenhuma nova mensagem foi enviada."
            )

            logger.info(
                "E-mail já enviado. Reenvio ignorado."
            )

            return True

        mensagem = EmailMessage()

        mensagem["From"] = config.EMAIL_REMETENTE
        mensagem["To"] = config.EMAIL_DESTINATARIO
        mensagem["Subject"] = (
            "[RPA ContaFacil] Resumo da execucao"
        )

        mensagem.set_content(resumo)

        with caminho_excel.open("rb") as arquivo:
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

        # O estado só é atualizado depois que
        # o SMTP confirma a aceitação do envio.
        envios[identificador] = {
            "destinatario": config.EMAIL_DESTINATARIO,
            "enviado_em": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        controle_email["envios"] = envios
        estado["email"] = controle_email

        salvar_estado(
            caminho_estado,
            estado,
        )

        print("\nEMAIL ENVIADO COM SUCESSO")
        print(
            f"Destinatário: {config.EMAIL_DESTINATARIO}"
        )
        print(
            "Assunto: [RPA ContaFacil] Resumo da execucao"
        )
        print("Anexo: relatorio_faturas.xlsx")

        logger.info(
            "Resumo enviado e registrado no estado."
        )

        return True

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        smtplib.SMTPException,
    ) as erro:

        logger.error(
            "Erro no envio de e-mail: %s",
            erro,
        )

        return False
