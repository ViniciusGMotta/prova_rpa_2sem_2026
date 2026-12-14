
"""Lançamento de faturas na API do ERP, com fila, retry e retomada."""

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

COLUNAS = ["numero", "status", "id_erp", "tentativas"]
STATUS_CONFIRMADOS = {"LANCADO", "JA_LANCADO"}


def ler_faturas(caminho: Path) -> list[dict]:
    """Lê somente os campos exigidos pela API do ERP."""

    livro = load_workbook(
        caminho,
        read_only=True,
        data_only=True,
    )

    try:
        if "faturas" not in livro.sheetnames:
            raise ValueError(
                "Aba 'faturas' não encontrada no relatório."
            )

        linhas = livro["faturas"].iter_rows(
            values_only=True
        )

        cabecalho = next(linhas, None)

        if not cabecalho:
            raise ValueError(
                "Relatório de faturas sem cabeçalho."
            )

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
        numeros = set()

        for valores in linhas:
            registro = dict(zip(nomes, valores))

            if not registro.get("numero"):
                continue

            numero = str(
                registro["numero"]
            ).strip()

            if numero in numeros:
                raise ValueError(
                    f"Número duplicado no relatório: {numero}"
                )

            numeros.add(numero)

            campos = (
                "documento",
                "vencimento",
                "valor_brl",
            )

            if any(
                registro.get(campo) is None
                for campo in campos
            ):
                raise ValueError(
                    f"Fatura incompleta: {numero}"
                )

            faturas.append({
                "numero": numero,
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
    """Carrega os lançamentos confirmados anteriormente."""

    if not caminho.is_file():
        return {}

    with caminho.open(
        "r",
        encoding="utf-8",
    ) as arquivo:
        estado = json.load(arquivo)

    if not isinstance(estado, dict):
        raise ValueError(
            "estado.json deve conter um objeto JSON."
        )

    return estado


def salvar_estado(caminho: Path, estado: dict) -> None:
    """Grava o estado usando um arquivo temporário."""

    caminho.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporario = caminho.with_suffix(".tmp")

    try:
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

    finally:
        if temporario.exists():
            temporario.unlink()


def enviar_fatura(
    fatura: dict,
    config: Configuracao,
) -> dict:
    """Envia a fatura respeitando o limite de tentativas."""

    numero = fatura["numero"]

    resultado = {
        "numero": numero,
        "status": "FALHA",
        "id_erp": "",
        "tentativas": 0,
    }

    limite = int(config.MAX_RETRIES)

    if limite < 1:
        raise ValueError(
            "MAX_RETRIES deve ser pelo menos 1."
        )

    for tentativa in range(1, limite + 1):
        resultado["tentativas"] = tentativa
        transitorio = False

        try:
            resposta = requests.post(
                config.ERP_URL,
                json=fatura,
                headers={
                    "Authorization": (
                        f"Bearer {config.ERP_TOKEN}"
                    )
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
                    "Fatura %s lançada na tentativa %d.",
                    numero,
                    tentativa,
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
                    "HTTP %d definitivo para %s.",
                    resposta.status_code,
                    numero,
                )
                break

            if resposta.status_code == 503:
                transitorio = True

                logger.warning(
                    "HTTP 503 para %s (tentativa %d/%d).",
                    numero,
                    tentativa,
                    limite,
                )

            else:
                logger.error(
                    "HTTP %d para %s; sem retry.",
                    resposta.status_code,
                    numero,
                )
                break

        except (
            requests.Timeout,
            requests.ConnectionError,
        ) as erro:
            transitorio = True

            logger.warning(
                "Conexão com ERP falhou para %s: %s.",
                numero,
                type(erro).__name__,
            )

        except (
            requests.RequestException,
            ValueError,
        ) as erro:
            logger.error(
                "Falha definitiva em %s: %s.",
                numero,
                type(erro).__name__,
            )
            break

        if transitorio and tentativa < limite:
            atraso = min(
                2 ** (tentativa - 1),
                8,
            )

            time.sleep(atraso)

    return resultado


def salvar_csv(
    resultados: list[dict],
    destino: Path,
) -> None:
    """Salva os resultados em CSV."""

    destino.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with destino.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as arquivo:
        escritor = csv.DictWriter(
            arquivo,
            fieldnames=COLUNAS,
        )

        escritor.writeheader()
        escritor.writerows(resultados)


def executar_erp(config: Configuracao) -> bool:
    """Executa os lançamentos com dois workers."""

    if not config.ERP_TOKEN:
        logger.error(
            "ERP_TOKEN não configurado no .env."
        )
        return False

    if config.MAX_RETRIES < 1:
        logger.error(
            "MAX_RETRIES deve ser pelo menos 1."
        )
        return False

    excel = (
        config.PASTA_SAIDA / "relatorio_faturas.xlsx"
    )

    csv_saida = (
        config.PASTA_SAIDA / "lancamentos_erp.csv"
    )

    estado_path = (
        config.PASTA_ESTADO / "estado.json"
    )

    if not excel.is_file():
        logger.error(
            "Relatório de faturas não encontrado."
        )
        return False

    try:
        faturas = ler_faturas(excel)
        estado = carregar_estado(estado_path)

        lancamentos = estado.setdefault(
            "erp",
            {},
        )

        if not isinstance(lancamentos, dict):
            raise ValueError(
                "Controle ERP inválido no estado.json."
            )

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

    fila = Queue()
    bloqueio = threading.Lock()
    resultados = {}
    falha_interna = threading.Event()

    for fatura in faturas:
        numero = fatura["numero"]
        anterior = lancamentos.get(numero)

        if (
            isinstance(anterior, dict)
            and anterior.get("status")
            in STATUS_CONFIRMADOS
        ):
            resultados[numero] = {
                "numero": numero,
                "status": "JA_LANCADO",
                "id_erp": anterior.get(
                    "id_erp",
                    "",
                ),
                "tentativas": 0,
            }

            logger.info(
                "Fatura %s já confirmada no estado; sem POST.",
                numero,
            )

        else:
            fila.put(fatura)

    def trabalhador() -> None:
        """Processa os itens da fila."""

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

                    if (
                        resultado["status"]
                        in STATUS_CONFIRMADOS
                    ):
                        lancamentos[numero] = {
                            "id_erp": resultado["id_erp"],
                            "status": resultado["status"],
                        }

                        salvar_estado(
                            estado_path,
                            estado,
                        )

            except Exception:
                falha_interna.set()

                logger.exception(
                    "Falha interna na fatura %s.",
                    (
                        fatura.get("numero")
                        if fatura
                        else "?"
                    ),
                )

                if fatura is not None:
                    with bloqueio:
                        resultados.setdefault(
                            fatura["numero"],
                            {
                                "numero": fatura["numero"],
                                "status": "FALHA",
                                "id_erp": "",
                                "tentativas": 0,
                            },
                        )

            finally:
                fila.task_done()

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        trabalhadores = [
            executor.submit(trabalhador)
            for _ in range(2)
        ]

        for _ in trabalhadores:
            fila.put(None)

        fila.join()

        for futuro in trabalhadores:
            futuro.result()

    ordenados = [
        resultados[fatura["numero"]]
        for fatura in faturas
    ]

    try:
        salvar_csv(
            ordenados,
            csv_saida,
        )

    except OSError as erro:
        logger.error(
            "Erro ao salvar CSV do ERP: %s",
            erro,
        )
        return False

    print("\nERP FINALIZADO")
    print(f"Faturas: {len(ordenados)}")

    for status in (
        "LANCADO",
        "JA_LANCADO",
        "FALHA",
    ):
        quantidade = sum(
            linha["status"] == status
            for linha in ordenados
        )

        print(
            f"{status}: {quantidade}"
        )

    print(f"Arquivo: {csv_saida}")

    return (
        not falha_interna.is_set()
        and all(
            linha["status"] != "FALHA"
            for linha in ordenados
        )
    )
