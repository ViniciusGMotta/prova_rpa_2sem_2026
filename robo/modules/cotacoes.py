
import asyncio
import logging
import time
from decimal import Decimal, InvalidOperation

import requests

from config.config import Configuracao


logger = logging.getLogger(__name__)


def consultar_cotacao(
    moeda: str,
    url: str,
    timeout: float,
) -> Decimal:
    """Consulta a cotação bid de uma moeda."""

    resposta = requests.get(
        url,
        timeout=timeout,
    )
    resposta.raise_for_status()

    dados = resposta.json()
    chave = f"{moeda}BRL"

    try:
        cotacao = Decimal(
            str(dados[chave]["bid"])
        )
    except (
        KeyError,
        TypeError,
        InvalidOperation,
    ) as erro:
        raise ValueError(
            f"Resposta inválida para {moeda}"
        ) from erro

    if not cotacao.is_finite() or cotacao <= 0:
        raise ValueError(
            f"Cotação inválida para {moeda}"
        )

    return cotacao


async def consultar_cotacoes_async(
    config: Configuracao,
) -> dict[str, Decimal]:
    """Consulta USD e EUR simultaneamente."""

    inicio = time.perf_counter()

    logger.info(
        "Iniciando consulta assíncrona de cotações."
    )

    tarefas = [
        asyncio.to_thread(
            consultar_cotacao,
            "USD",
            config.COTACAO_USD_URL,
            config.TIMEOUT_SEGUNDOS,
        ),
        asyncio.to_thread(
            consultar_cotacao,
            "EUR",
            config.COTACAO_EUR_URL,
            config.TIMEOUT_SEGUNDOS,
        ),
    ]

    respostas = await asyncio.gather(
        *tarefas,
        return_exceptions=True,
    )

    cotacoes = {
        "BRL": Decimal("1")
    }

    for moeda, resultado in zip(
        ("USD", "EUR"),
        respostas,
    ):
        if isinstance(resultado, BaseException):
            logger.error(
                "Falha ao consultar %s: %s",
                moeda,
                resultado,
            )
        else:
            cotacoes[moeda] = resultado
            logger.info(
                "Cotação %s: %s",
                moeda,
                resultado,
            )

    duracao = time.perf_counter() - inicio

    logger.info(
        "Consultas concluídas em %.3f segundos.",
        duracao,
    )

    return cotacoes


def obter_cotacoes(
    config: Configuracao,
) -> dict[str, Decimal]:
    """Executa a consulta assíncrona pelo código síncrono."""

    return asyncio.run(
        consultar_cotacoes_async(config)
    )
