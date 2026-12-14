
import csv
import logging
from decimal import Decimal
from pathlib import Path
from urllib.parse import urljoin

from selenium import webdriver
from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.select import Select
from selenium.webdriver.support.ui import WebDriverWait

from config.config import Configuracao


logger = logging.getLogger(__name__)

COLUNAS_PENDENCIAS = [
    "numero", "fornecedor", "cnpj",
    "categoria", "valor", "vencimento",
]

COLUNAS_APROVACOES = [
    "numero", "centro_custo", "status", "protocolo",
]

CENTROS = {
    "Tecnologia": "CC-100",
    "Limpeza": "CC-200",
    "Logistica": "CC-300",
    "Escritorio": "CC-400",
    "Marketing": "CC-500",
}


def salvar_csv(
    caminho: Path,
    colunas: list[str],
    registros: list[dict],
) -> None:
    """Salva CSV no formato solicitado."""

    caminho.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with caminho.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as arquivo:
        escritor = csv.DictWriter(
            arquivo,
            fieldnames=colunas,
        )
        escritor.writeheader()
        escritor.writerows(registros)


def carregar_aprovacoes(caminho: Path) -> dict:
    """Recupera aprovações de uma execução anterior."""

    if not caminho.exists():
        return {}

    with caminho.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as arquivo:
        leitor = csv.DictReader(arquivo)

        return {
            linha["numero"]: linha
            for linha in leitor
            if (
                linha.get("numero")
                and linha.get("status") in {
                    "APROVADA",
                    "AGUARDANDO_HUMANO",
                }
            )
        }


def converter_valor(texto: str) -> Decimal:
    """Converte R$ 1.250,00 em 1250.00."""

    texto = (
        texto.strip()
        .replace("R$", "")
        .replace(" ", "")
        .replace(".", "")
        .replace(",", ".")
    )

    return Decimal(texto)


def entrar_portal(
    driver,
    espera: WebDriverWait,
    config: Configuracao,
) -> None:
    """Realiza login utilizando Selenium."""

    if not config.PORTAL_USUARIO or not config.PORTAL_SENHA:
        raise ValueError(
            "Configure PORTAL_USUARIO e PORTAL_SENHA no .env."
        )

    driver.get(config.PORTAL_URL)

    usuario = espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "#usuario")
        )
    )
    usuario.send_keys(config.PORTAL_USUARIO)

    senha = driver.find_element(
        By.CSS_SELECTOR, "#senha"
    )
    senha.send_keys(config.PORTAL_SENHA)

    driver.find_element(
        By.XPATH, "//button[@id='entrar']"
    ).click()

    espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "#tabela-faturas tbody")
        )
    )

    logger.info("Login no portal concluído.")


def extrair_pendencias(
    driver,
    espera: WebDriverWait,
) -> list[dict]:
    """Percorre todas as páginas da tabela."""

    pendencias = []
    visitadas = set()

    while True:
        espera.until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, "#conteudo")
            )
        )

        # Espera a tabela terminar de carregar.
        espera.until(
            EC.invisibility_of_element_located(
                (By.ID, "carregando")
            )
        )

        info = driver.find_element(
            By.ID, "info-pagina"
        ).text

        if info in visitadas:
            raise ValueError(
                "Página repetida durante a coleta."
            )

        visitadas.add(info)

        linhas = driver.find_elements(
            By.CSS_SELECTOR,
            "#tabela-faturas tbody tr",
        )

        for linha in linhas:
            def campo(classe):
                return linha.find_element(
                    By.CSS_SELECTOR,
                    f"td.{classe}",
                ).text.strip()

            pendencias.append({
                "numero": campo("numero"),
                "fornecedor": campo("fornecedor"),
                "cnpj": campo("cnpj"),
                "categoria": campo("categoria"),
                "valor": (
                    f"{converter_valor(campo('valor')):.2f}"
                ),
                "vencimento": campo("vencimento"),
            })

        logger.info(
            "%s: %s faturas.",
            info,
            len(linhas),
        )

        proxima = driver.find_element(
            By.CSS_SELECTOR, "#proxima"
        )

        if not proxima.is_enabled():
            break

        pagina_anterior = info

        proxima.click()

        espera.until(
            lambda navegador: (
                navegador.find_element(
                    By.ID, "info-pagina"
                ).text != pagina_anterior
                and navegador.find_element(
                    By.ID, "conteudo"
                ).is_displayed()
            )
        )

    return pendencias


def aprovar_fatura(
    driver,
    espera: WebDriverWait,
    url_aprovacao: str,
    fatura: dict,
    config: Configuracao,
) -> dict:
    """Aprova a fatura e lê o protocolo do comprovante."""

    numero = fatura["numero"]
    categoria = fatura["categoria"]

    centro = CENTROS.get(categoria)

    if not centro:
        raise ValueError(
            f"Categoria sem centro de custo: {categoria}"
        )

    driver.get(
        f"{url_aprovacao}?numero={numero}"
    )

    seletor = espera.until(
        EC.element_to_be_clickable(
            (By.CSS_SELECTOR, "#centro-custo")
        )
    )

    Select(seletor).select_by_value(centro)

    espera.until(
        EC.frame_to_be_available_and_switch_to_it(
            (By.CSS_SELECTOR, "#frame-observacao")
        )
    )

    observacao = espera.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, "#observacao")
        )
    )

    observacao.send_keys(
        f"Aprovado pelo robo - RA {config.RA}"
    )

    driver.switch_to.default_content()

    driver.find_element(
        By.XPATH, "//button[@id='aprovar']"
    ).click()

    confirmacao = espera.until(
        EC.alert_is_present()
    )
    confirmacao.accept()

    link = espera.until(
        EC.element_to_be_clickable(
            (By.CSS_SELECTOR, "#link-comprovante")
        )
    )

    aba_original = driver.current_window_handle
    abas_anteriores = set(driver.window_handles)

    link.click()

    espera.until(
        lambda navegador: (
            len(navegador.window_handles)
            > len(abas_anteriores)
        )
    )

    nova_aba = next(
        aba
        for aba in driver.window_handles
        if aba not in abas_anteriores
    )

    try:
        driver.switch_to.window(nova_aba)

        protocolo = espera.until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, "#protocolo")
            )
        ).text.strip()

        numero_comprovante = driver.find_element(
            By.CSS_SELECTOR,
            "#comp-numero",
        ).text.strip()

        if numero_comprovante != numero:
            raise ValueError(
                "Número do comprovante não corresponde à fatura."
            )

        if not protocolo:
            raise ValueError(
                "Comprovante sem protocolo."
            )

    finally:
        driver.close()
        driver.switch_to.window(aba_original)

    logger.info(
        "Fatura %s aprovada. Protocolo: %s",
        numero,
        protocolo,
    )

    return {
        "numero": numero,
        "centro_custo": centro,
        "status": "APROVADA",
        "protocolo": protocolo,
    }


def executar_portal(config: Configuracao) -> bool:
    """Executa coleta e aprovação das faturas do portal."""

    driver = None

    destino_pendencias = (
        config.PASTA_SAIDA / "portal_pendencias.csv"
    )
    destino_aprovacoes = (
        config.PASTA_SAIDA / "portal_aprovacoes.csv"
    )

    try:
        opcoes = webdriver.ChromeOptions()
        opcoes.add_argument("--start-maximized")

        driver = webdriver.Chrome(options=opcoes)

        espera = WebDriverWait(
            driver,
            config.TIMEOUT_SEGUNDOS,
        )

        entrar_portal(driver, espera, config)

        url_aprovacao = urljoin(
            config.PORTAL_URL,
            "aprovar.html",
        )

        pendencias = extrair_pendencias(
            driver,
            espera,
        )

        salvar_csv(
            destino_pendencias,
            COLUNAS_PENDENCIAS,
            pendencias,
        )

        logger.info(
            "Total de faturas no portal: %s",
            len(pendencias),
        )

        anteriores = carregar_aprovacoes(
            destino_aprovacoes
        )

        resultados = {}
        falhas = 0

        for fatura in pendencias:
            numero = fatura["numero"]
            valor = Decimal(fatura["valor"])

            # Não repete operações já confirmadas.
            anterior = anteriores.get(numero)

            if anterior:
                if anterior["status"] == "APROVADA":
                    resultados[numero] = anterior
                    logger.info(
                        "Fatura %s já aprovada anteriormente.",
                        numero,
                    )
                    continue

                # Uma fatura aguardando humano deve ser
                # reavaliada caso o limite mude.

            if valor > Decimal(str(config.LIMITE_ALCADA)):
                resultados[numero] = {
                    "numero": numero,
                    "centro_custo": "",
                    "status": "AGUARDANDO_HUMANO",
                    "protocolo": "",
                }

                logger.warning(
                    "Fatura %s acima da alçada.",
                    numero,
                )

            else:
                try:
                    resultados[numero] = aprovar_fatura(
                        driver,
                        espera,
                        url_aprovacao,
                        fatura,
                        config,
                    )

                except (
                    TimeoutException,
                    WebDriverException,
                    ValueError,
                ) as erro:
                    falhas += 1

                    logger.error(
                        "Falha na fatura %s: %s",
                        numero,
                        erro,
                    )

                    # Não registra como aprovada uma
                    # operação sem protocolo confirmado.
                    continue

            # Salva cada operação concluída para
            # permitir retomada após interrupção.
            salvar_csv(
                destino_aprovacoes,
                COLUNAS_APROVACOES,
                [
                    resultados[item["numero"]]
                    for item in pendencias
                    if item["numero"] in resultados
                ],
            )

        # Inclui aprovações recuperadas do CSV anterior.
        salvar_csv(
            destino_aprovacoes,
            COLUNAS_APROVACOES,
            [
                resultados[item["numero"]]
                for item in pendencias
                if item["numero"] in resultados
            ],
        )

        aprovadas = sum(
            item["status"] == "APROVADA"
            for item in resultados.values()
        )

        humanas = sum(
            item["status"] == "AGUARDANDO_HUMANO"
            for item in resultados.values()
        )

        print("\nPORTAL FINALIZADO")
        print(f"Faturas encontradas: {len(pendencias)}")
        print(f"Aprovadas: {aprovadas}")
        print(f"Aguardando humano: {humanas}")
        print(f"Falhas: {falhas}")
        print(f"Pendências: {destino_pendencias}")
        print(f"Aprovações: {destino_aprovacoes}")

        return falhas == 0

    except (
        OSError,
        ValueError,
        TimeoutException,
        WebDriverException,
    ) as erro:
        logger.error(
            "Falha geral no portal: %s",
            erro,
        )
        return False

    finally:
        if driver is not None:
            driver.quit()
