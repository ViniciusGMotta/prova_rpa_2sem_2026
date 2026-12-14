
import csv
import logging
from datetime import datetime
from pathlib import Path

import pyautogui
import pygetwindow as gw

from config.config import Configuracao


logger = logging.getLogger(__name__)

TITULO_ERP = "ERP Legado - Contas a Pagar"

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.2


def carregar_aprovados(caminho: Path) -> list[dict]:
    """Lê os pagamentos aprovados na ordem do CSV."""

    if not caminho.is_file():
        raise FileNotFoundError(
            "Execute o comando lote antes do desktop."
        )

    with caminho.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as arquivo:
        leitor = csv.DictReader(arquivo)

        obrigatorias = {
            "id_pagamento",
            "cnpj",
            "valor",
            "vencimento",
            "status",
        }

        if not obrigatorias.issubset(
            set(leitor.fieldnames or [])
        ):
            raise ValueError(
                "Colunas obrigatórias ausentes no CSV."
            )

        aprovados = []

        for linha in leitor:
            if linha["status"].strip() == "APROVADO":
                aprovados.append(linha)

    return aprovados


def encontrar_janela():
    """Localiza a janela do ERP pelo título."""

    janelas = gw.getWindowsWithTitle(TITULO_ERP)

    for janela in janelas:
        if TITULO_ERP in janela.title:
            return janela

    raise RuntimeError(
        "ERP Desktop não encontrado. "
        "Abra sistema/erp_desktop.py primeiro."
    )


def ativar_janela(janela) -> None:
    """Ativa o ERP antes de usar mouse ou teclado."""

    if janela.isMinimized:
        janela.restore()

    janela.activate()
    pyautogui.sleep(0.5)

    janela_ativa = gw.getActiveWindow()

    if (
        janela_ativa is None
        or TITULO_ERP not in janela_ativa.title
    ):
        raise RuntimeError(
            "Não foi possível ativar a janela do ERP."
        )


def formatar_valor(valor: str) -> str:
    """Prepara o valor para o ERP: 1234,56."""

    numero = float(valor.strip())

    if numero <= 0:
        raise ValueError("Valor inválido.")

    return f"{numero:.2f}".replace(".", ",")


def validar_pagamento(pagamento: dict) -> None:
    """Confere os formatos antes da digitação."""

    identificador = pagamento["id_pagamento"].strip()
    cnpj = pagamento["cnpj"].strip()
    vencimento = pagamento["vencimento"].strip()

    import re

    if not re.fullmatch(r"PG-\d{4}", identificador):
        raise ValueError("ID de pagamento inválido.")

    if not re.fullmatch(
        r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}",
        cnpj,
    ):
        raise ValueError("Formato do CNPJ inválido.")

    datetime.strptime(vencimento, "%d/%m/%Y")
    formatar_valor(pagamento["valor"])


def preencher_pagamento(janela, pagamento: dict) -> None:
    """Preenche o formulário usando somente a interface."""

    ativar_janela(janela)

    # Coordenadas relativas à janela do ERP da prova.
    # O primeiro campo fica abaixo do título.
    x_campo = janela.left + 260
    y_campo = janela.top + 100

    pyautogui.click(x_campo, y_campo)
    pyautogui.hotkey("ctrl", "a")

    campos = [
        pagamento["id_pagamento"].strip(),
        pagamento["cnpj"].strip(),
        formatar_valor(pagamento["valor"]),
        pagamento["vencimento"].strip(),
    ]

    for indice, valor in enumerate(campos):
        pyautogui.write(
            valor,
            interval=0.03,
        )

        if indice < len(campos) - 1:
            pyautogui.press("tab")

    # O ERP salva ao receber Enter.
    pyautogui.press("enter")
    pyautogui.sleep(0.5)


def executar_desktop(config: Configuracao) -> bool:
    """Digita pagamentos aprovados no ERP Desktop."""

    caminho = (
        config.PASTA_SAIDA / "lote_resultado.csv"
    )

    try:
        pagamentos = carregar_aprovados(caminho)

        if not pagamentos:
            logger.warning(
                "Nenhum pagamento aprovado encontrado."
            )
            return True

        # Não realiza nenhuma digitação sem localizar o ERP.
        janela = encontrar_janela()
        ativar_janela(janela)

        # Valida os dados antes de começar a automação.
        for pagamento in pagamentos:
            validar_pagamento(pagamento)

        pasta_evidencias = config.PASTA_EVIDENCIAS
        pasta_evidencias.mkdir(
            parents=True,
            exist_ok=True,
        )

        antes = pasta_evidencias / "desktop_antes.png"
        depois = pasta_evidencias / "desktop_depois.png"

        pyautogui.screenshot().save(antes)

        tentados = 0

        for pagamento in pagamentos:
            identificador = pagamento["id_pagamento"]

            logger.info(
                "Enviando pagamento %s ao ERP Desktop",
                identificador,
            )

            preencher_pagamento(
                janela,
                pagamento,
            )

            tentados += 1

        pyautogui.screenshot().save(depois)

        print("\nERP DESKTOP FINALIZADO")
        print(f"Pagamentos aprovados: {len(pagamentos)}")
        print(f"Envios tentados: {tentados}")
        print(f"Evidências: {pasta_evidencias}")

        logger.info(
            "Automação desktop finalizada: %s envios tentados.",
            tentados,
        )

        return True

    except pyautogui.FailSafeException:
        logger.error(
            "Automação interrompida pelo FailSafe."
        )
        print("Automação interrompida por segurança.")
        return False

    except (
        OSError,
        ValueError,
        RuntimeError,
        pyautogui.PyAutoGUIException,
    ) as erro:
        logger.error(
            "Falha no ERP Desktop: %s",
            erro,
        )
        print(f"Erro no Desktop: {erro}")
        return False
