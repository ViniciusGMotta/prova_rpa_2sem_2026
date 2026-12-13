
import csv
import logging
import math
import re
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from config.config import Configuracao


COLUNAS_SAIDA = [
    "lote",
    "id_pagamento",
    "cnpj",
    "valor",
    "vencimento",
    "status",
]

ARQUIVOS_LOTES = (
    "lote_01.csv",
    "lote_02.csv",
    "lote_03.csv",
)

logger = logging.getLogger(__name__)


# ============================================
# CONVERSÕES E VALIDAÇÕES
# ============================================

def converter_valor(valor: str) -> float:
    """Converte valores monetários para float."""

    texto = str(valor).strip()
    texto = texto.replace("R$", "").replace(" ", "")

    if not texto:
        raise ValueError("Valor vazio.")

    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")

    try:
        numero = float(texto)
    except ValueError as erro:
        raise ValueError("Valor não numérico.") from erro

    if not math.isfinite(numero):
        raise ValueError("Valor não finito.")

    return numero


def validar_cnpj(cnpj: str) -> bool:
    """Valida o CNPJ pelos dígitos verificadores."""

    texto = str(cnpj).strip()

    if not re.fullmatch(r"[0-9./\-\s]+", texto):
        return False

    numeros = re.sub(r"\D", "", texto)

    if len(numeros) != 14:
        return False

    if len(set(numeros)) == 1:
        return False

    def calcular_digito(parte: str, pesos: list[int]) -> int:
        soma = sum(
            int(numero) * peso
            for numero, peso in zip(parte, pesos)
        )

        resto = soma % 11
        return 0 if resto < 2 else 11 - resto

    primeiro = calcular_digito(
        numeros[:12],
        [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2],
    )

    segundo = calcular_digito(
        numeros[:12] + str(primeiro),
        [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2],
    )

    return numeros[-2:] == f"{primeiro}{segundo}"


def formatar_cnpj(cnpj: str) -> str:
    """Formata CNPJ válido e preserva CNPJ inválido."""

    texto = str(cnpj).strip()

    if not validar_cnpj(texto):
        return texto

    numeros = re.sub(r"\D", "", texto)

    return (
        f"{numeros[:2]}.{numeros[2:5]}.{numeros[5:8]}"
        f"/{numeros[8:12]}-{numeros[12:]}"
    )


def converter_data(data: str) -> str:
    """Converte datas para dd/mm/aaaa."""

    texto = str(data).strip()

    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            resultado = datetime.strptime(texto, formato)
            return resultado.strftime("%d/%m/%Y")
        except ValueError:
            continue

    raise ValueError(f"Data inválida: {data}")


# ============================================
# CADASTRO DE FORNECEDORES
# ============================================

def carregar_fornecedores(
    caminho_excel: Path,
) -> dict[str, str]:
    """Lê a planilha e relaciona CNPJ à categoria."""

    categorias = {}

    planilha = load_workbook(
        caminho_excel,
        read_only=True,
        data_only=True,
    )

    try:
        aba = planilha.active
        linhas = aba.iter_rows(values_only=True)

        cabecalho = next(linhas)

        nomes = [
            str(coluna).strip().lower()
            if coluna is not None else ""
            for coluna in cabecalho
        ]

        indice_documento = nomes.index("documento")
        indice_categoria = nomes.index("categoria")

        for linha in linhas:
            documento = linha[indice_documento]
            categoria = linha[indice_categoria]

            if documento is None:
                continue

            cnpj = re.sub(r"\D", "", str(documento))

            if len(cnpj) == 14:
                categorias[cnpj] = str(
                    categoria or ""
                ).strip()

    finally:
        planilha.close()

    return categorias


# ============================================
# REGRAS DE NEGÓCIO
# ============================================

def decidir_status(
    valor: float,
    cnpj: str,
    categoria: str,
    limite_alcada: float,
    limite_marketing: float,
) -> str:
    """Aplica as regras de aprovação na ordem correta."""

    if not math.isfinite(valor) or valor <= 0:
        return "ERRO_CRITICO"

    if not validar_cnpj(cnpj):
        return "REJEITADO_CADASTRO"

    if valor > limite_alcada:
        return "AUDITORIA"

    if (
        categoria.strip().casefold() == "marketing"
        and valor > limite_marketing
    ):
        return "AUDITORIA"

    return "APROVADO"


def processar_linhas(
    linhas: list[dict[str, str]],
    nome_lote: str,
    categorias: dict[str, str],
    limite_alcada: float,
    limite_marketing: float,
) -> list[dict[str, str]]:
    """Processa cada lote, interrompendo em erro crítico."""

    resultados = []

    for indice, linha in enumerate(linhas):
        identificador = str(
            linha.get("id_pagamento") or ""
        ).strip()

        cnpj = str(
            linha.get("cnpj_fornecedor") or ""
        ).strip()

        valor_texto = str(
            linha.get("valor") or ""
        ).strip()

        vencimento_texto = str(
            linha.get("vencimento") or ""
        ).strip()

        resultado = {
            "lote": nome_lote,
            "id_pagamento": identificador,
            "cnpj": "",
            "valor": "",
            "vencimento": "",
            "status": "",
        }

        try:
            valor = converter_valor(valor_texto)
        except ValueError:
            valor = 0.0

        if valor <= 0:
            resultado["status"] = "ERRO_CRITICO"
            resultados.append(resultado)

            logger.error(
                "Valor crítico no lote %s, registro %s",
                nome_lote,
                identificador,
            )

            for restante in linhas[indice + 1:]:
                resultados.append({
                    "lote": nome_lote,
                    "id_pagamento": str(
                        restante.get("id_pagamento") or ""
                    ).strip(),
                    "cnpj": "",
                    "valor": "",
                    "vencimento": "",
                    "status": "NAO_PROCESSADO",
                })

            break

        cnpj_numeros = re.sub(r"\D", "", cnpj)
        categoria = categorias.get(cnpj_numeros, "")

        status = decidir_status(
            valor,
            cnpj,
            categoria,
            limite_alcada,
            limite_marketing,
        )

        resultado["cnpj"] = formatar_cnpj(cnpj)
        resultado["valor"] = f"{valor:.2f}"
        resultado["status"] = status

        try:
            resultado["vencimento"] = converter_data(
                vencimento_texto
            )
        except ValueError:
            resultado["status"] = "ERRO_CRITICO"

            logger.error(
                "Data inválida no lote %s, registro %s",
                nome_lote,
                identificador,
            )

        resultados.append(resultado)

        logger.info(
            "Lote %s, registro %s: %s",
            nome_lote,
            identificador,
            resultado["status"],
        )

        if resultado["status"] in {
            "AUDITORIA",
            "REJEITADO_CADASTRO",
        }:
            logger.warning(
                "Registro %s requer atenção: %s",
                identificador,
                resultado["status"],
            )

    return resultados


# ============================================
# LEITURA E GRAVAÇÃO DOS ARQUIVOS
# ============================================

def ler_lote(caminho: Path) -> list[dict[str, str]]:
    """Lê CSV utilizando ponto e vírgula."""

    with caminho.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as arquivo:
        leitor = csv.DictReader(
            arquivo,
            delimiter=";",
        )

        colunas_necessarias = {
            "id_pagamento",
            "cnpj_fornecedor",
            "valor",
            "vencimento",
        }

        if not colunas_necessarias.issubset(
            set(leitor.fieldnames or [])
        ):
            raise ValueError(
                f"Colunas inválidas: {caminho.name}"
            )

        return list(leitor)


def salvar_resultados(
    resultados: list[dict[str, str]],
    caminho: Path,
) -> None:
    """Salva resultados no arquivo CSV."""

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
            fieldnames=COLUNAS_SAIDA,
            delimiter=",",
        )

        escritor.writeheader()
        escritor.writerows(resultados)


# ============================================
# EXECUÇÃO PRINCIPAL
# ============================================

def executar_lotes(config: Configuracao) -> bool:
    """Executa o processamento dos três lotes."""

    try:
        categorias = carregar_fornecedores(
            config.PASTA_DADOS / "fornecedores.xlsx"
        )
    except (OSError, ValueError, KeyError, IndexError) as erro:
        logger.error(
            "Erro ao carregar fornecedores: %s",
            erro,
        )
        return False

    resultados = []
    houve_erro_arquivo = False

    for nome_arquivo in ARQUIVOS_LOTES:
        caminho = (
            config.PASTA_DADOS
            / "lotes"
            / nome_arquivo
        )

        logger.info(
            "Iniciando lote %s",
            nome_arquivo,
        )

        try:
            linhas = ler_lote(caminho)

            resultado_lote = processar_linhas(
                linhas=linhas,
                nome_lote=caminho.stem,
                categorias=categorias,
                limite_alcada=config.LIMITE_ALCADA,
                limite_marketing=config.LIMITE_MARKETING,
            )

            resultados.extend(resultado_lote)

        except (
            OSError,
            UnicodeError,
            ValueError,
            csv.Error,
        ) as erro:
            houve_erro_arquivo = True

            logger.error(
                "Falha no lote %s: %s",
                nome_arquivo,
                erro,
            )

        finally:
            logger.info(
                "Finalizada tentativa do lote %s",
                nome_arquivo,
            )

    destino = config.PASTA_SAIDA / "lote_resultado.csv"

    try:
        salvar_resultados(resultados, destino)
    except OSError as erro:
        logger.error(
            "Erro ao salvar resultados: %s",
            erro,
        )
        return False

    print(f"\nArquivo gerado: {destino}")
    print(f"Total de registros: {len(resultados)}")

    for status in (
        "APROVADO",
        "AUDITORIA",
        "REJEITADO_CADASTRO",
        "ERRO_CRITICO",
        "NAO_PROCESSADO",
    ):
        quantidade = sum(
            1
            for item in resultados
            if item["status"] == status
        )

        print(f"{status}: {quantidade}")

    return not houve_erro_arquivo
