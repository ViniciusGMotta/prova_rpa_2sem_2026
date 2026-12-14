import csv
import logging
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode, urljoin

import requests
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.select import Select
from selenium.webdriver.support.ui import WebDriverWait

from config.config import Configuracao

logger = logging.getLogger(__name__)

COLUNAS_PENDENCIAS = ["numero", "fornecedor", "cnpj", "categoria", "valor", "vencimento"]
COLUNAS_APROVACOES = ["numero", "centro_custo", "status", "protocolo"]
CENTROS = {
    "Tecnologia": "CC-100",
    "Limpeza": "CC-200",
    "Logistica": "CC-300",
    "Escritorio": "CC-400",
    "Marketing": "CC-500",
}


def salvar_csv(caminho: Path, colunas: list[str], registros: list[dict]) -> None:
    """Salva de forma atomica, para evitar CSV incompleto em uma interrupcao."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(caminho.suffix + ".tmp")
    with temporario.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=colunas)
        escritor.writeheader()
        escritor.writerows(registros)
    os.replace(temporario, caminho)


def carregar_aprovacoes(caminho: Path) -> dict[str, dict]:
    if not caminho.is_file():
        return {}
    with caminho.open("r", encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        if not set(COLUNAS_APROVACOES).issubset(leitor.fieldnames or []):
            raise ValueError("CSV de aprovacoes com colunas invalidas")
        return {linha["numero"]: linha for linha in leitor if linha.get("numero")}


def converter_valor(texto: str) -> Decimal:
    valor = texto.strip().replace("R$", "").replace(" ", "")
    valor = valor.replace(".", "").replace(",", ".")
    try:
        numero = Decimal(valor)
    except InvalidOperation as erro:
        raise ValueError(f"Valor invalido no portal: {texto}") from erro
    if not numero.is_finite() or numero < 0:
        raise ValueError(f"Valor invalido no portal: {texto}")
    return numero


def verificar_protocolo(config: Configuracao, anterior: dict) -> bool:
    """Confere no servidor se uma aprovacao guardada no CSV ainda existe."""
    protocolo = anterior.get("protocolo", "").strip()
    if not protocolo:
        return False

    url = config.API_BASE_URL.rstrip("/") + "/api/portal/comprovante"
    resposta = requests.get(
        url, params={"protocolo": protocolo}, timeout=config.TIMEOUT_SEGUNDOS
    )
    if resposta.status_code == 404:
        return False
    resposta.raise_for_status()
    dados = resposta.json()
    if not isinstance(dados, dict):
        raise ValueError("Resposta invalida na consulta do comprovante")
    if any(
        str(dados.get(chave, "")) != anterior.get(chave, "")
        for chave in ("numero", "centro_custo", "protocolo")
    ):
        raise ValueError(
            f"Comprovante divergente para {anterior.get('numero', '')}"
        )
    return True


def entrar_portal(driver, espera: WebDriverWait, config: Configuracao) -> None:
    if not config.PORTAL_USUARIO or not config.PORTAL_SENHA:
        raise ValueError("Configure PORTAL_USUARIO e PORTAL_SENHA no .env")
    driver.get(config.PORTAL_URL)
    espera.until(EC.visibility_of_element_located((By.ID, "usuario"))).send_keys(
        config.PORTAL_USUARIO
    )
    driver.find_element(By.ID, "senha").send_keys(config.PORTAL_SENHA)
    driver.find_element(By.ID, "entrar").click()
    espera.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "#tabela-faturas tbody"))
    )


def extrair_pendencias(driver, espera: WebDriverWait) -> list[dict]:
    pendencias = []
    paginas = set()
    while True:
        espera.until(EC.visibility_of_element_located((By.ID, "conteudo")))
        espera.until(EC.invisibility_of_element_located((By.ID, "carregando")))
        pagina = driver.find_element(By.ID, "info-pagina").text.strip()
        if pagina in paginas:
            raise ValueError("Pagina repetida na coleta do portal")
        paginas.add(pagina)

        for linha in driver.find_elements(By.CSS_SELECTOR, "#tabela-faturas tbody tr"):
            def campo(classe: str) -> str:
                return linha.find_element(By.CSS_SELECTOR, f"td.{classe}").text.strip()
            pendencias.append({
                "numero": campo("numero"),
                "fornecedor": campo("fornecedor"),
                "cnpj": campo("cnpj"),
                "categoria": campo("categoria"),
                "valor": f"{converter_valor(campo('valor')):.2f}",
                "vencimento": campo("vencimento"),
            })

        proxima = driver.find_element(By.ID, "proxima")
        if not proxima.is_enabled():
            break
        proxima.click()
        espera.until(
            lambda navegador: navegador.find_element(By.ID, "info-pagina").text.strip() != pagina
        )
    return pendencias


def aprovar_fatura(driver, espera, url_aprovacao: str, fatura: dict, config: Configuracao) -> dict:
    numero = fatura["numero"]
    centro = CENTROS.get(fatura["categoria"])
    if not centro:
        raise ValueError(f"Categoria sem centro de custo: {fatura['categoria']}")

    driver.get(url_aprovacao + "?" + urlencode({"numero": numero}))
    seletor = espera.until(EC.element_to_be_clickable((By.ID, "centro-custo")))
    Select(seletor).select_by_value(centro)
    espera.until(EC.frame_to_be_available_and_switch_to_it((By.ID, "frame-observacao")))
    try:
        espera.until(EC.visibility_of_element_located((By.ID, "observacao"))).send_keys(
            f"Aprovado pelo robo - RA {config.RA}"
        )
    finally:
        driver.switch_to.default_content()

    espera.until(EC.element_to_be_clickable((By.ID, "aprovar"))).click()
    espera.until(EC.alert_is_present()).accept()
    link = espera.until(EC.element_to_be_clickable((By.ID, "link-comprovante")))
    aba_original = driver.current_window_handle
    abas_anteriores = set(driver.window_handles)
    link.click()
    espera.until(lambda navegador: len(navegador.window_handles) > len(abas_anteriores))
    nova_aba = next(aba for aba in driver.window_handles if aba not in abas_anteriores)
    try:
        driver.switch_to.window(nova_aba)
        protocolo = espera.until(
            EC.visibility_of_element_located((By.ID, "protocolo"))
        ).text.strip()
        numero_comprovante = driver.find_element(By.ID, "comp-numero").text.strip()
        if not protocolo or numero_comprovante != numero:
            raise ValueError(f"Comprovante invalido para {numero}")
    finally:
        driver.close()
        driver.switch_to.window(aba_original)

    return {
        "numero": numero,
        "centro_custo": centro,
        "status": "APROVADA",
        "protocolo": protocolo,
    }


def executar_portal(config: Configuracao) -> bool:
    driver = None
    pendencias_csv = config.PASTA_SAIDA / "portal_pendencias.csv"
    aprovacoes_csv = config.PASTA_SAIDA / "portal_aprovacoes.csv"
    try:
        # Ler antes de regravar o CSV, preservando o historico para verificacao.
        anteriores = carregar_aprovacoes(aprovacoes_csv)
        opcoes = webdriver.ChromeOptions()
        opcoes.add_argument("--start-maximized")
        driver = webdriver.Chrome(options=opcoes)
        espera = WebDriverWait(driver, config.TIMEOUT_SEGUNDOS)
        entrar_portal(driver, espera, config)
        pendencias = extrair_pendencias(driver, espera)
        salvar_csv(pendencias_csv, COLUNAS_PENDENCIAS, pendencias)

        url_aprovacao = urljoin(config.PORTAL_URL, "aprovar.html")
        resultados = {}
        falhas = 0
        sem_confirmacao = set()

        for fatura in pendencias:
            numero = fatura["numero"]
            valor = Decimal(fatura["valor"])
            anterior = anteriores.get(numero)

            if valor > Decimal(str(config.LIMITE_ALCADA)):
                resultados[numero] = {
                    "numero": numero, "centro_custo": "",
                    "status": "AGUARDANDO_HUMANO", "protocolo": "",
                }
                logger.warning("Fatura %s acima da alcada", numero)
            else:
                try:
                    if anterior and anterior.get("status") == "APROVADA":
                        if verificar_protocolo(config, anterior):
                            resultados[numero] = anterior
                            logger.info("Fatura %s confirmada no servidor; ignorada", numero)
                            continue
                        logger.info("Protocolo antigo de %s nao existe mais", numero)

                    resultados[numero] = aprovar_fatura(
                        driver, espera, url_aprovacao, fatura, config
                    )
                    logger.info("Fatura %s aprovada: %s", numero, resultados[numero]["protocolo"])
                except (requests.RequestException, TimeoutException, WebDriverException, ValueError) as erro:
                    falhas += 1
                    logger.error("Falha na fatura %s: %s", numero, erro)
                    # Mantem o protocolo anterior para consulta em uma proxima execucao,
                    # mas NAO conta como aprovacao confirmada neste teste.
                    if anterior and anterior.get("status") == "APROVADA":
                        resultados[numero] = anterior
                        sem_confirmacao.add(numero)

            salvar_csv(
                aprovacoes_csv,
                COLUNAS_APROVACOES,
                [resultados[item["numero"]] for item in pendencias if item["numero"] in resultados],
            )

        aprovadas = sum(
            item["status"] == "APROVADA" and numero not in sem_confirmacao
            for numero, item in resultados.items()
        )
        humanas = sum(item["status"] == "AGUARDANDO_HUMANO" for item in resultados.values())
        print("\nPORTAL FINALIZADO")
        print(f"Faturas encontradas: {len(pendencias)}")
        print(f"Aprovadas confirmadas: {aprovadas}")
        print(f"Aguardando humano: {humanas}")
        print(f"Falhas: {falhas}")
        print(f"Pendencias: {pendencias_csv}")
        print(f"Aprovacoes: {aprovacoes_csv}")
        return falhas == 0

    except (OSError, ValueError, requests.RequestException, TimeoutException, WebDriverException) as erro:
        logger.error("Falha geral no portal: %s", erro)
        return False
    finally:
        if driver is not None:
            driver.quit()
