
import logging
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import fitz
import requests
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from config.config import Configuracao


logger = logging.getLogger(__name__)

COLUNAS_FATURAS = [
    "arquivo", "numero", "documento", "razao_social",
    "categoria", "emissao", "vencimento", "moeda",
    "valor_original", "cotacao", "valor_brl",
    "email_contato",
]

COLUNAS_PENDENCIAS = ["arquivo", "motivo"]

COLUNAS_RESUMO = [
    "razao_social", "qtd_faturas", "total_brl",
]

COLUNAS_ANOMALIAS = [
    "arquivo", "tipo", "detalhe",
]

CENTAVOS = Decimal("0.01")


# =====================================================
# FUNÇÕES AUXILIARES
# =====================================================

def encontrar(padrao: str, texto: str) -> str:
    """Busca o primeiro grupo ou a expressão completa."""

    resultado = re.search(
        padrao,
        texto,
        flags=re.IGNORECASE,
    )

    if resultado is None:
        return ""

    for grupo in resultado.groups():
        if grupo is not None:
            return grupo.strip()

    return resultado.group(0).strip()


def formatar_data(texto: str) -> str:
    """Padroniza datas para dd/mm/aaaa."""

    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            data = datetime.strptime(
                texto.strip(), formato
            )
            return data.strftime("%d/%m/%Y")

        except ValueError:
            continue

    raise ValueError("Data inválida")


def converter_dinheiro(texto: str) -> Decimal:
    """Converte dinheiro brasileiro ou internacional."""

    valor = re.sub(r"[^\d,.\-]", "", texto)

    if not valor:
        raise ValueError("Valor vazio")

    if "," in valor and "." in valor:
        if valor.rfind(",") > valor.rfind("."):
            valor = valor.replace(".", "")
            valor = valor.replace(",", ".")
        else:
            valor = valor.replace(",", "")

    elif "," in valor:
        valor = valor.replace(",", ".")

    try:
        resultado = Decimal(valor)

    except InvalidOperation as erro:
        raise ValueError(
            "Valor monetário inválido"
        ) from erro

    if not resultado.is_finite() or resultado <= 0:
        raise ValueError("Valor monetário inválido")

    return resultado


def normalizar_documento(documento: str) -> str:
    """Mantém somente os números do documento."""

    return re.sub(r"\D", "", documento)


def mascarar_documento(documento: str) -> str:
    """Formata CNPJ e preserva NIF."""

    numeros = normalizar_documento(documento)

    if len(numeros) == 14:
        return (
            f"{numeros[:2]}.{numeros[2:5]}.{numeros[5:8]}"
            f"/{numeros[8:12]}-{numeros[12:]}"
        )

    return numeros


# =====================================================
# FORNECEDORES
# =====================================================

def carregar_cadastro(caminho: Path) -> dict:
    """Carrega o cadastro de fornecedores do Excel."""

    cadastro = {}

    livro = load_workbook(
        caminho,
        read_only=True,
        data_only=True,
    )

    try:
        aba = livro.active
        linhas = aba.iter_rows(values_only=True)

        cabecalho = [
            str(item).strip().lower()
            for item in next(linhas)
        ]

        for valores in linhas:
            fornecedor = dict(
                zip(cabecalho, valores)
            )

            documento = normalizar_documento(
                str(
                    fornecedor.get("documento") or ""
                )
            )

            if documento:
                cadastro[documento] = fornecedor

    finally:
        livro.close()

    return cadastro


# =====================================================
# LEITURA DOS PDFS
# =====================================================

def ler_pdf(caminho: Path) -> str:
    """Extrai o texto de todas as páginas do PDF."""

    documento = fitz.open(caminho)

    try:
        return "\n".join(
            pagina.get_text("text")
            for pagina in documento
        ).strip()

    finally:
        documento.close()


def extrair_campos(texto: str) -> dict:
    """Extrai informações dos diferentes layouts."""

    numero = encontrar(
        r"NF-\d{4}-\d{4,}",
        texto,
    ).upper()

    documento = encontrar(
        r"(?:CNPJ|Supplier ID|Tax ID|NIF)"
        r"\s*:?\s*([0-9./-]+)",
        texto,
    )

    emissao = encontrar(
        r"(?:Emiss[aã]o|Issue date|(?<!Due )Date)"
        r"\s*:?\s*"
        r"(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})",
        texto,
    )

    vencimento = encontrar(
        r"(?:Vencimento|Due date|Due)"
        r"\s*:?\s*"
        r"(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})",
        texto,
    )

    email = encontrar(
        r"([\w.+-]+@[\w.-]+\.[A-Za-z]{2,})",
        texto,
    )

    valor = encontrar(
        r"(?:VALOR TOTAL|TOTAL|Total Amount)"
        r"\s*:?\s*"
        r"((?:R\$\s*|USD\s*|EUR\s*)?"
        r"[\d.,]+)",
        texto,
    )

    moeda = ""

    if valor:
        if re.search(r"\bUSD\b", valor, re.I):
            moeda = "USD"

        elif re.search(r"\bEUR\b", valor, re.I):
            moeda = "EUR"

        else:
            moeda = "BRL"

    return {
        "numero": numero,
        "documento": documento,
        "emissao": emissao,
        "vencimento": vencimento,
        "email_contato": email,
        "valor_texto": valor,
        "moeda": moeda,
    }


# =====================================================
# API DE COTAÇÃO
# =====================================================

def buscar_cotacao(
    moeda: str,
    config: Configuracao,
) -> Decimal:
    """Obtém a cotação de venda bid na API local."""

    if moeda == "BRL":
        return Decimal("1")

    urls = {
        "USD": config.COTACAO_USD_URL,
        "EUR": config.COTACAO_EUR_URL,
    }

    if moeda not in urls:
        raise ValueError(
            "Moeda não suportada"
        )

    resposta = requests.get(
        urls[moeda],
        timeout=config.TIMEOUT_SEGUNDOS,
    )

    resposta.raise_for_status()
    dados = resposta.json()

    chave = f"{moeda}BRL"

    taxa = Decimal(
        str(dados[chave]["bid"])
    )

    if not taxa.is_finite() or taxa <= 0:
        raise ValueError(
            "Cotação inválida"
        )

    return taxa


# =====================================================
# GERAÇÃO DO EXCEL
# =====================================================

def salvar_planilha(
    faturas: list[dict],
    pendencias: list[dict],
    anomalias: list[dict],
    destino: Path,
) -> None:
    """Gera o relatório Excel com quatro abas."""

    livro = Workbook()
    livro.remove(livro.active)

    def adicionar_aba(
        nome: str,
        colunas: list[str],
        registros: list[dict],
    ) -> None:

        aba = livro.create_sheet(nome)
        aba.append(colunas)

        for registro in registros:
            aba.append([
                registro.get(coluna, "")
                for coluna in colunas
            ])

        aba.freeze_panes = "A2"
        aba.auto_filter.ref = aba.dimensions

        for celula in aba[1]:
            celula.font = Font(bold=True)

        for coluna in aba.columns:
            letra = coluna[0].column_letter

            largura = max(
                len(str(celula.value or ""))
                for celula in coluna
            )

            aba.column_dimensions[letra].width = min(
                max(largura + 2, 14),
                45,
            )

    adicionar_aba(
        "faturas",
        COLUNAS_FATURAS,
        faturas,
    )

    adicionar_aba(
        "pendencias",
        COLUNAS_PENDENCIAS,
        pendencias,
    )

    resumo = {}

    for fatura in faturas:
        nome = fatura["razao_social"]

        if nome not in resumo:
            resumo[nome] = {
                "razao_social": nome,
                "qtd_faturas": 0,
                "total_brl": 0.0,
            }

        resumo[nome]["qtd_faturas"] += 1
        resumo[nome]["total_brl"] += (
            fatura["valor_brl"]
        )

    resumo_ordenado = sorted(
        resumo.values(),
        key=lambda item: -item["total_brl"],
    )

    adicionar_aba(
        "resumo_fornecedor",
        COLUNAS_RESUMO,
        resumo_ordenado,
    )

    adicionar_aba(
        "anomalias",
        COLUNAS_ANOMALIAS,
        anomalias,
    )

    destino.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    try:
        livro.save(destino)
    finally:
        livro.close()


# =====================================================
# PROCESSAMENTO PRINCIPAL
# =====================================================

def executar_faturas(config: Configuracao) -> bool:
    """Lê os PDFs, valida fornecedores e gera Excel."""

    try:
        cadastro = carregar_cadastro(
            config.PASTA_DADOS / "fornecedores.xlsx"
        )

    except (OSError, ValueError, KeyError) as erro:
        logger.error(
            "Erro ao carregar fornecedores: %s",
            erro,
        )
        return False

    pasta = config.PASTA_DADOS / "faturas"
    arquivos = sorted(
        pasta.glob("*.pdf")
    )

    if not arquivos:
        logger.error(
            "Nenhum PDF encontrado."
        )
        return False

    faturas = []
    pendencias = []
    anomalias = []

    cotacoes = {
        "BRL": Decimal("1")
    }

    for arquivo in arquivos:
        logger.info(
            "Lendo fatura: %s",
            arquivo.name,
        )

        try:
            texto = ler_pdf(arquivo)

        except (OSError, RuntimeError, ValueError) as erro:
            logger.warning(
                "PDF ilegível %s: %s",
                arquivo.name,
                erro,
            )

            pendencias.append({
                "arquivo": arquivo.name,
                "motivo": "ARQUIVO_ILEGIVEL",
            })
            continue

        if not texto:
            pendencias.append({
                "arquivo": arquivo.name,
                "motivo": "ARQUIVO_ILEGIVEL",
            })
            continue

        campos = extrair_campos(texto)

        obrigatorios = (
            "numero",
            "documento",
            "emissao",
            "vencimento",
            "valor_texto",
            "email_contato",
        )

        ausentes = [
            campo
            for campo in obrigatorios
            if not campos.get(campo)
        ]

        if ausentes:
            for campo in ausentes:
                pendencias.append({
                    "arquivo": arquivo.name,
                    "motivo": (
                        f"CAMPO_AUSENTE:{campo}"
                    ),
                })
            continue

        documento = normalizar_documento(
            campos["documento"]
        )

        fornecedor = cadastro.get(
            documento
        )

        if fornecedor is None:
            pendencias.append({
                "arquivo": arquivo.name,
                "motivo": "FORNECEDOR_NAO_CADASTRADO",
            })
            continue

        try:
            emissao = formatar_data(
                campos["emissao"]
            )

            vencimento = formatar_data(
                campos["vencimento"]
            )

            valor = converter_dinheiro(
                campos["valor_texto"]
            )

            moeda = campos["moeda"]

            moeda_cadastro = str(
                fornecedor.get("moeda") or ""
            ).upper().strip()

            if moeda != moeda_cadastro:
                raise ValueError(
                    "Moeda divergente"
                )

            if moeda not in cotacoes:
                cotacoes[moeda] = buscar_cotacao(
                    moeda,
                    config,
                )

            cotacao = cotacoes[moeda]

            valor_brl = (
                valor * cotacao
            ).quantize(
                CENTAVOS,
                rounding=ROUND_HALF_UP,
            )

        except (
            ValueError,
            KeyError,
            InvalidOperation,
            requests.RequestException,
        ) as erro:

            logger.warning(
                "Fatura %s: %s",
                arquivo.name,
                erro,
            )

            pendencias.append({
                "arquivo": arquivo.name,
                "motivo": "DADOS_INVALIDOS",
            })
            continue

        registro = {
            "arquivo": arquivo.name,
            "numero": campos["numero"],
            "documento": mascarar_documento(
                campos["documento"]
            ),
            "razao_social": str(
                fornecedor["razao_social"]
            ),
            "categoria": str(
                fornecedor["categoria"]
            ),
            "emissao": emissao,
            "vencimento": vencimento,
            "moeda": moeda,
            "valor_original": float(valor),
            "cotacao": float(cotacao),
            "valor_brl": float(valor_brl),
            "email_contato": campos["email_contato"],
        }

        faturas.append(registro)

        if datetime.strptime(
            vencimento,
            "%d/%m/%Y",
        ) < datetime.strptime(
            emissao,
            "%d/%m/%Y",
        ):
            anomalias.append({
                "arquivo": arquivo.name,
                "tipo": "VENCIMENTO_ANTERIOR_EMISSAO",
                "detalhe": campos["numero"],
            })

        if valor_brl > Decimal(
            str(config.LIMITE_ALCADA)
        ):
            anomalias.append({
                "arquivo": arquivo.name,
                "tipo": "ACIMA_LIMITE_ALCADA",
                "detalhe": campos["numero"],
            })

    quantidades = Counter(
        fatura["numero"]
        for fatura in faturas
    )

    for fatura in faturas:
        if quantidades[fatura["numero"]] > 1:
            anomalias.append({
                "arquivo": fatura["arquivo"],
                "tipo": "NUMERO_DUPLICADO",
                "detalhe": fatura["numero"],
            })

    faturas.sort(
        key=lambda item: item["numero"]
    )

    pendencias.sort(
        key=lambda item: (
            item["arquivo"],
            item["motivo"],
        )
    )

    anomalias.sort(
        key=lambda item: (
            item["arquivo"],
            item["tipo"],
        )
    )

    destino = (
        config.PASTA_SAIDA
        / "relatorio_faturas.xlsx"
    )

    try:
        salvar_planilha(
            faturas,
            pendencias,
            anomalias,
            destino,
        )

    except OSError as erro:
        logger.error(
            "Erro ao salvar Excel: %s",
            erro,
        )
        return False

    print("\nFATURAS FINALIZADAS")
    print(f"Faturas válidas: {len(faturas)}")
    print(f"Pendências: {len(pendencias)}")
    print(f"Anomalias: {len(anomalias)}")
    print(f"Relatório: {destino}")

    return True
