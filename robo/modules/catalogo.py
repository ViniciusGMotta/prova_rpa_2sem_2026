
import csv
import logging
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from config.config import Configuracao


logger = logging.getLogger(__name__)

COLUNAS = [
    "sku",
    "nome",
    "fornecedor",
    "preco",
    "em_promocao",
]


def converter_preco(texto: str) -> Decimal:
    """Converte um preço em reais para Decimal."""

    valor = (
        texto.replace("R$", "")
        .replace(" ", "")
        .replace(".", "")
        .replace(",", ".")
        .strip()
    )

    try:
        preco = Decimal(valor)
    except InvalidOperation as erro:
        raise ValueError(
            f"Preço inválido: {texto}"
        ) from erro

    if not preco.is_finite() or preco < 0:
        raise ValueError("Preço inválido.")

    return preco


def obter_texto(elemento, seletor: str) -> str:
    """Extrai um texto obrigatório do HTML."""

    encontrado = elemento.select_one(seletor)

    if encontrado is None:
        raise ValueError(
            f"Elemento não encontrado: {seletor}"
        )

    return encontrado.get_text(
        " ", strip=True
    )


def extrair_produtos(html: str) -> list[dict[str, str]]:
    """Extrai os produtos de uma página do catálogo."""

    pagina = BeautifulSoup(html, "html.parser")
    produtos = []

    for card in pagina.select("article.produto-card"):
        sku = card.get("data-sku", "").strip()

        if not sku:
            sku = obter_texto(card, ".sku")

        nome = obter_texto(card, ".produto-nome")
        fornecedor = obter_texto(card, ".fornecedor")

        promocional = card.select_one(
            ".preco--promocional"
        )

        if promocional is not None:
            preco_texto = promocional.get_text(
                " ", strip=True
            )
            em_promocao = "sim"
        else:
            preco_texto = obter_texto(
                card, ".preco--regular"
            )
            em_promocao = "nao"

        preco = converter_preco(preco_texto)

        produtos.append({
            "sku": sku,
            "nome": nome,
            "fornecedor": fornecedor,
            "preco": f"{preco:.2f}",
            "em_promocao": em_promocao,
        })

    return produtos


def encontrar_proxima_pagina(
    html: str,
    url_atual: str,
) -> str | None:
    """Localiza o link Próxima do catálogo."""

    pagina = BeautifulSoup(html, "html.parser")
    link = pagina.select_one(
        "nav.paginacao a.proxima"
    )

    if link is None:
        return None

    href = link.get("href")

    if not href:
        return None

    return urljoin(url_atual, href)


def carregar_robots(
    sessao: requests.Session,
    url_catalogo: str,
    timeout: float,
) -> RobotFileParser:
    """Consulta o robots.txt antes do catálogo."""

    partes = urlsplit(url_catalogo)

    url_robots = (
        f"{partes.scheme}://{partes.netloc}/robots.txt"
    )

    resposta = sessao.get(
        url_robots,
        timeout=timeout,
    )
    resposta.raise_for_status()

    regras = RobotFileParser()
    regras.set_url(url_robots)
    regras.parse(resposta.text.splitlines())

    return regras


def salvar_catalogo(
    produtos: list[dict[str, str]],
    destino: Path,
) -> None:
    """Salva o catálogo em CSV UTF-8."""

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
            delimiter=",",
        )

        escritor.writeheader()
        escritor.writerows(produtos)


def coletar_catalogo(config: Configuracao) -> bool:
    """Percorre o catálogo respeitando o robots.txt."""

    usuario = f"ContaFacilBot/1.0 (RA {config.RA})"
    url_inicial = config.CATALOGO_URL
    origem = urlsplit(url_inicial)

    produtos_por_sku = {}
    paginas_visitadas = set()

    try:
        with requests.Session() as sessao:
            sessao.headers.update({
                "User-Agent": usuario
            })

            regras = carregar_robots(
                sessao,
                url_inicial,
                config.TIMEOUT_SEGUNDOS,
            )

            atraso = regras.crawl_delay(usuario)

            if atraso is None:
                atraso = regras.crawl_delay("*")

            atraso = max(float(atraso or 0), 0)

            url_atual = url_inicial
            ultima_requisicao = None

            while url_atual is not None:
                partes = urlsplit(url_atual)

                # Impede sair do catálogo ou entrar
                # em uma área interna por engano.
                if (
                    partes.scheme != origem.scheme
                    or partes.netloc != origem.netloc
                    or not partes.path.startswith("/catalogo/")
                ):
                    raise ValueError(
                        "Link fora do catálogo permitido."
                    )

                if url_atual in paginas_visitadas:
                    raise ValueError(
                        "Paginação circular detectada."
                    )

                if not regras.can_fetch(
                    usuario, url_atual
                ):
                    raise ValueError(
                        "Acesso bloqueado pelo robots.txt."
                    )

                paginas_visitadas.add(url_atual)

                if ultima_requisicao is not None:
                    tempo_passado = (
                        time.monotonic() - ultima_requisicao
                    )
                    restante = atraso - tempo_passado

                    if restante > 0:
                        time.sleep(restante)

                logger.info(
                    "Consultando catálogo: %s",
                    url_atual,
                )

                resposta = sessao.get(
                    url_atual,
                    timeout=config.TIMEOUT_SEGUNDOS,
                )
                ultima_requisicao = time.monotonic()
                resposta.raise_for_status()

                produtos = extrair_produtos(
                    resposta.text
                )

                for produto in produtos:
                    sku = produto["sku"]

                    if sku in produtos_por_sku:
                        logger.warning(
                            "SKU repetido: %s", sku
                        )

                    produtos_por_sku[sku] = produto

                logger.info(
                    "Produtos encontrados na página: %s",
                    len(produtos),
                )

                url_atual = encontrar_proxima_pagina(
                    resposta.text,
                    resposta.url,
                )

        produtos_ordenados = [
            produtos_por_sku[sku]
            for sku in sorted(produtos_por_sku)
        ]

        destino = (
            config.PASTA_SAIDA / "catalogo.csv"
        )

        salvar_catalogo(
            produtos_ordenados,
            destino,
        )

        print("\nCATÁLOGO FINALIZADO")
        print(f"Páginas: {len(paginas_visitadas)}")
        print(f"Produtos: {len(produtos_ordenados)}")
        print(f"Arquivo: {destino}")

        return True

    except (
        requests.RequestException,
        OSError,
        ValueError,
    ) as erro:
        logger.error(
            "Erro ao coletar catálogo: %s",
            erro,
        )
        return False
