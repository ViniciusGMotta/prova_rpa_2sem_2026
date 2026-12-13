
import os
from dataclasses import dataclass, fields
from pathlib import Path

from dotenv import load_dotenv


# Localização das pastas
PASTA_ROBO = Path(__file__).resolve().parent.parent
PASTA_PROJETO = PASTA_ROBO.parent

# Carrega o arquivo .env
load_dotenv(PASTA_ROBO / ".env")


class ErroConfiguracao(Exception):
    """Representa um erro nas configurações do robô."""


def obter_texto(nome: str, padrao: str = "") -> str:
    valor = os.getenv(nome)

    if valor is None:
        return padrao

    return valor.strip()


def obter_int(nome: str, padrao: int) -> int:
    valor = obter_texto(nome)

    if not valor:
        return padrao

    try:
        return int(valor)
    except ValueError as erro:
        raise ErroConfiguracao(
            f"{nome} precisa ser um número inteiro."
        ) from erro


def obter_float(nome: str, padrao: float) -> float:
    valor = obter_texto(nome)

    if not valor:
        return padrao

    try:
        return float(valor.replace(",", "."))
    except ValueError as erro:
        raise ErroConfiguracao(
            f"{nome} precisa ser um número decimal."
        ) from erro


def obter_bool(nome: str, padrao: bool) -> bool:
    valor = obter_texto(nome).lower()

    if not valor:
        return padrao

    if valor in {"true", "1", "sim", "yes"}:
        return True

    if valor in {"false", "0", "nao", "não", "no"}:
        return False

    raise ErroConfiguracao(
        f"{nome} precisa ser true ou false."
    )


@dataclass(frozen=True)
class Configuracao:
    # Identificação
    BOT_NAME: str
    RA: str

    # Execução
    MAX_RETRIES: int
    TIMEOUT_SEGUNDOS: float
    MODO_PRODUCAO: bool

    # Regras financeiras
    LIMITE_ALCADA: float
    LIMITE_MARKETING: float

    # Portal
    PORTAL_URL: str
    PORTAL_USUARIO: str
    PORTAL_SENHA: str

    # Catálogo
    CATALOGO_URL: str

    # API
    API_BASE_URL: str
    COTACAO_USD_URL: str
    COTACAO_EUR_URL: str
    ERP_URL: str
    ERP_TOKEN: str

    # E-mail
    SMTP_HOST: str
    SMTP_PORTA: int
    SMTP_TLS: bool
    SMTP_USUARIO: str
    SMTP_SENHA: str
    EMAIL_REMETENTE: str
    EMAIL_DESTINATARIO: str

    # Diretórios
    PASTA_DADOS: Path
    PASTA_SAIDA: Path
    PASTA_ESTADO: Path
    PASTA_LOGS: Path
    PASTA_EVIDENCIAS: Path


def carregar_configuracao() -> Configuracao:
    """Carrega e valida as configurações do robô."""

    api_base = obter_texto(
        "API_BASE_URL",
        "http://localhost:8000"
    ).rstrip("/")

    config = Configuracao(
        BOT_NAME=obter_texto("BOT_NAME", "ContaFacilBot"),
        RA=obter_texto("RA", "6326146"),

        MAX_RETRIES=obter_int("MAX_RETRIES", 3),
        TIMEOUT_SEGUNDOS=obter_float("TIMEOUT_SEGUNDOS", 10.0),
        MODO_PRODUCAO=obter_bool("MODO_PRODUCAO", False),

        LIMITE_ALCADA=obter_float("LIMITE_ALCADA", 10000.0),
        LIMITE_MARKETING=obter_float("LIMITE_MARKETING", 5000.0),

        PORTAL_URL=obter_texto(
            "PORTAL_URL",
            "http://localhost:8000/portal/login.html"
        ),
        PORTAL_USUARIO=obter_texto("PORTAL_USUARIO"),
        PORTAL_SENHA=obter_texto("PORTAL_SENHA"),

        CATALOGO_URL=obter_texto(
            "CATALOGO_URL",
            "http://localhost:8000/catalogo/"
        ),

        API_BASE_URL=api_base,
        COTACAO_USD_URL=obter_texto(
            "COTACAO_USD_URL",
            f"{api_base}/api/cotacao/USD-BRL"
        ),
        COTACAO_EUR_URL=obter_texto(
            "COTACAO_EUR_URL",
            f"{api_base}/api/cotacao/EUR-BRL"
        ),
        ERP_URL=obter_texto(
            "ERP_URL",
            f"{api_base}/api/erp/lancamentos"
        ),
        ERP_TOKEN=obter_texto("ERP_TOKEN"),

        SMTP_HOST=obter_texto("SMTP_HOST", "localhost"),
        SMTP_PORTA=obter_int("SMTP_PORTA", 1025),
        SMTP_TLS=obter_bool("SMTP_TLS", False),
        SMTP_USUARIO=obter_texto("SMTP_USUARIO"),
        SMTP_SENHA=obter_texto("SMTP_SENHA"),

        EMAIL_REMETENTE=obter_texto("EMAIL_REMETENTE"),
        EMAIL_DESTINATARIO=obter_texto("EMAIL_DESTINATARIO"),

        PASTA_DADOS=PASTA_PROJETO / "dados",
        PASTA_SAIDA=PASTA_ROBO / "saida",
        PASTA_ESTADO=PASTA_ROBO / "estado",
        PASTA_LOGS=PASTA_ROBO / "saida" / "logs",
        PASTA_EVIDENCIAS=PASTA_ROBO / "saida" / "evidencias",
    )

    if config.MAX_RETRIES < 0:
        raise ErroConfiguracao(
            "MAX_RETRIES não pode ser negativo."
        )

    if config.TIMEOUT_SEGUNDOS <= 0:
        raise ErroConfiguracao(
            "TIMEOUT_SEGUNDOS precisa ser maior que zero."
        )

    if config.LIMITE_ALCADA < 0 or config.LIMITE_MARKETING < 0:
        raise ErroConfiguracao(
            "Os limites financeiros não podem ser negativos."
        )

    if not 1 <= config.SMTP_PORTA <= 65535:
        raise ErroConfiguracao(
            "SMTP_PORTA deve estar entre 1 e 65535."
        )

    return config


def exibir_configuracao(config: Configuracao) -> None:
    """Mostra as configurações sem revelar senhas e tokens."""

    segredos = {
        "PORTAL_SENHA",
        "ERP_TOKEN",
        "SMTP_SENHA"
    }

    print("\n" + "=" * 55)
    print(f"CONFIGURAÇÕES - {config.BOT_NAME}")
    print("=" * 55)

    for campo in fields(config):
        nome = campo.name
        valor = getattr(config, nome)
        tipo = type(valor).__name__

        if nome in segredos:
            valor_visivel = "********" if valor else "(não configurado)"
        else:
            valor_visivel = valor

        print(f"{nome:<22} = {valor_visivel} | {tipo}")

    print("=" * 55)
