
import csv
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue

import requests
from openpyxl import load_workbook

from config.config import Configuracao


logger = logging.getLogger(__name__)

COLUNAS = [
    "numero",
    "status",
    "id_erp",
    "tentativas",
]


def ler_faturas(caminho: Path) -> list[dict]:
    """Lê as faturas válidas do relatório Excel."""

    livro = load_workbook(
        caminho,
        read_only=True,
        data_only=True,
    )

    try:
        aba = livro["faturas"]

        linhas = aba.iter_rows(values_only=True)
        cabecalho = next(linhas)

        nomes = [
            str(coluna).strip()
            for coluna in cabecalho
        ]

        obrigatorios = {
            "numero",
            "documento",
            "vencimento",
            "valor_brl",
        }

        if not obrigatorios.issubset(nomes):
            raise ValueError(
                "Colunas obrigatórias ausentes no Excel."
            )

        faturas = []

        for valores in linhas:
            registro = dict(zip(nomes, valores))

            if not registro.get("numero"):
                continue

            faturas.append({
                "numero": str(
                    registro["numero"]
                ).strip(),
                "documento": str(
                    registro["documento"]
                ).strip(),
                "vencimento": str(
                    registro["vencimento"]
                ).strip(),
                "valor_brl": round(
                    float(registro["valor_brl"]),
                    2,
                ),
            })

        return faturas

    finally:
        livro.close()


def carregar_estado(caminho: Path) -> dict:
    """Recupera lançamentos confirmados anteriormente."""

    if not caminho.exists():
        return {}

    with caminho.open(
        "r",
        encoding="utf-8",
    ) as arquivo:
        dados = json.load(arquivo)

    if not isinstance(dados, dict):
        raise ValueError("Estado inválido.")

    return dados


def salvar_estado(caminho: Path, estado: dict) -> None:
    """Salva o estado evitando escrita parcial."""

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

    os.replace(temporario, caminho)


def enviar_fatura(
    fatura: dict,
    config: Configuracao,
) -> dict:
    """Envia uma fatura com retry para falhas temporárias."""

    numero = fatura["numero"]
    tentativas = 0

    resultado = {
        "numero": numero,
        "status": "FALHA",
        "id_erp": "",
        "tentativas": 0,
    }

    total_permitido = 1 + config.MAX_RETRIES

    for tentativa in range(1, total_permitido + 1):
        tentativas = tentativa
        tentar_novamente = False

        try:
            resposta = requests.post(
                config.ERP_URL,
                json=fatura,
                headers={
                    "Authorization": (
                        f"Bearer {config.ERP_TOKEN}"
                    ),
                },
                timeout=config.TIMEOUT_SEGUNDOS,
            )

            if resposta.status_code == 201:
                dados = resposta.json()

                resultado["status"] = "LANCADO"
                resultado["id_erp"] = str(
                    dados.get("id_erp", "")
                )

                logger.info(
                    "Fatura %s lançada.",
                    numero,
                )
                break

            if resposta.status_code == 409:
                resultado["status"] = "JA_LANCADO"

                logger.info(
                    "Fatura %s já existe no ERP.",
                    numero,
                )
                break

            if resposta.status_code in (400, 401):
                logger.error(
                    "Erro definitivo %s na fatura %s.",
                    resposta.status_code,
                    numero,
                )
                break

            if resposta.status_code == 503:
                tentar_novamente = True
                logger.warning(
                    "ERP indisponível para %s. Tentativa %s.",
                    numero,
                    tentativa,
                )

            else:
                logger.error(
                    "HTTP %s na fatura %s.",
                    resposta.status_code,
                    numero,
                )
                break

        except (
            requests.Timeout,
            requests.ConnectionError,
        ) as erro:
            tentar_novamente = True

            logger.warning(
                "Falha de conexão na fatura %s: %s",
                numero,
                type(erro).__name__,
            )

        except requests.RequestException as erro:
            logger.error(
                "Erro HTTP na fatura %s: %s",
                numero,
                type(erro).__name__,
            )
            break

        if tentar_novamente and tentativa < total_permitido:
            atraso = min(2 ** (tentativa - 1), 8)
            time.sleep(atraso)

    resultado["tentativas"] = tentativas
    return resultado


def salvar_csv(
    resultados: list[dict],
    destino: Path,
) -> None:
    """Grava o resultado de todos os lançamentos."""

    destino.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with destino.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as arquivo:
        escritor = csv.DictWriter(
            arquivo,
            fieldnames=COLUNAS,
        )

        escritor.writeheader()
        escritor.writerows(resultados)


def executar_erp(config: Configuracao) -> bool:
    """Executa os lançamentos do Excel na API ERP."""

    if not config.ERP_TOKEN:
        logger.error(
            "ERP_TOKEN não configurado no .env."
        )
        return False

    caminho_excel = (
        config.PASTA_SAIDA / "relatorio_faturas.xlsx"
    )

    destino_csv = (
        config.PASTA_SAIDA / "lancamentos_erp.csv"
    )

    caminho_estado = (
        config.PASTA_ESTADO / "estado.json"
    )

    if not caminho_excel.exists():
        logger.error(
            "Relatório de faturas não encontrado."
        )
        return False

    try:
        faturas = ler_faturas(caminho_excel)
        estado = carregar_estado(caminho_estado)

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
    ) as erro:
        logger.error(
            "Erro ao preparar ERP: %s",
            erro,
        )
        return False

    resultados = {}
    fila = Queue()
    bloqueio = threading.Lock()

    lancamentos_salvos = estado.setdefault(
        "erp",
        {},
    )

    for fatura in faturas:
        numero = fatura["numero"]

        if numero in lancamentos_salvos:
            anterior = lancamentos_salvos[numero]

            resultados[numero] = {
                "numero": numero,
                "status": "JA_LANCADO",
                "id_erp": anterior.get("id_erp", ""),
                "tentativas": 0,
            }

            logger.info(
                "Fatura %s já confirmada no estado.",
                numero,
            )

        else:
            fila.put(fatura)

    def trabalhador() -> None:
        """Consome faturas da fila."""

        while True:
            fatura = fila.get()

            try:
                if fatura is None:
                    return

                resultado = enviar_fatura(
                    fatura,
                    config,
                )

                with bloqueio:
                    numero = resultado["numero"]
                    resultados[numero] = resultado

                    if resultado["status"] in {
                        "LANCADO",
                        "JA_LANCADO",
                    }:
                        lancamentos_salvos[numero] = {
                            "id_erp": resultado["id_erp"],
                            "status": resultado["status"],
                        }

                        salvar_estado(
                            caminho_estado,
                            estado,
                        )

            except Exception as erro:
                logger.error(
                    "Falha inesperada no processamento: %s",
                    type(erro).__name__,
                )

                if fatura is not None:
                    with bloqueio:
                        resultados[fatura["numero"]] = {
                            "numero": fatura["numero"],
                            "status": "FALHA",
                            "id_erp": "",
                            "tentativas": 0,
                        }

            finally:
                fila.task_done()

    with ThreadPoolExecutor(max_workers=2) as executor:
        trabalhadores = [
            executor.submit(trabalhador)
            for _ in range(2)
        ]

        for _ in trabalhadores:
            fila.put(None)

        fila.join()

        for trabalhador_futuro in trabalhadores:
            trabalhador_futuro.result()

    resultados_ordenados = [
        resultados[fatura["numero"]]
        for fatura in faturas
    ]

    try:
        salvar_csv(
            resultados_ordenados,
            destino_csv,
        )
    except OSError as erro:
        logger.error(
            "Erro ao salvar CSV do ERP: %s",
            erro,
        )
        return False

    print("\nERP FINALIZADO")
    print(f"Faturas: {len(resultados_ordenados)}")

    for status in (
        "LANCADO",
        "JA_LANCADO",
        "FALHA",
    ):
        quantidade = sum(
            item["status"] == status
            for item in resultados_ordenados
        )

        print(f"{status}: {quantidade}")

    print(f"Arquivo: {destino_csv}")

    return all(
        item["status"] != "FALHA"
        for item in resultados_ordenados
    )
