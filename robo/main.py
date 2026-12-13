
import logging
import sys
from logging.handlers import RotatingFileHandler

from config.config import (
    Configuracao,
    ErroConfiguracao,
    carregar_configuracao,
    exibir_configuracao,
)

from modules.lote import executar_lotes
from modules.catalogo import coletar_catalogo
from modules.faturas import executar_faturas


COMANDOS = (
    "config",
    "lote",
    "desktop",
    "catalogo",
    "faturas",
    "erp",
    "portal",
    "email",
    "tudo",
)


# =====================================================
# MENU PRINCIPAL
# =====================================================

def mostrar_ajuda() -> None:
    """Mostra os comandos disponíveis."""

    print("\n" + "=" * 45)
    print("RPA CONTAFACIL - MENU PRINCIPAL")
    print("=" * 45)

    for comando in COMANDOS:
        print(f"  {comando}")

    print("\nExemplo: python main.py faturas")
    print("Digite 'sair' para encerrar.")
    print("=" * 45)


# =====================================================
# CONFIGURAÇÃO DOS LOGS
# =====================================================

def configurar_logs(config: Configuracao) -> None:
    """Configura logs no terminal e em arquivo."""

    config.PASTA_LOGS.mkdir(
        parents=True,
        exist_ok=True,
    )

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    if logger.handlers:
        return

    formato = logging.Formatter(
        "%(asctime)s | %(levelname)s | "
        "%(threadName)s | %(message)s"
    )

    arquivo = RotatingFileHandler(
        config.PASTA_LOGS / "robo.log",
        maxBytes=1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )

    arquivo.setFormatter(formato)

    console = logging.StreamHandler()
    console.setFormatter(formato)

    logger.addHandler(arquivo)
    logger.addHandler(console)


# =====================================================
# EXECUÇÃO DOS MÓDULOS
# =====================================================

def executar_comando(comando: str) -> int:
    """Executa o comando informado."""

    comando = comando.strip().lower()

    if comando not in COMANDOS:
        print(f"\nComando desconhecido: {comando}")
        mostrar_ajuda()
        return 1

    try:
        config = carregar_configuracao()

        # AULA 01 - CONFIGURAÇÕES
        if comando == "config":
            exibir_configuracao(config)
            return 0

        configurar_logs(config)

        # AULAS 02, 03 E 04 - LOTES
        if comando == "lote":
            print("\nProcessando lotes...")

            sucesso = executar_lotes(config)

            return 0 if sucesso else 1

        # AULA 10 - CATÁLOGO
        if comando == "catalogo":
            print("\nColetando catálogo...")

            sucesso = coletar_catalogo(config)

            return 0 if sucesso else 1

        # AULA 11 - FATURAS PDF E EXCEL
        if comando == "faturas":
            print("\nProcessando faturas PDF...")

            sucesso = executar_faturas(config)

            return 0 if sucesso else 1

        # MÓDULOS AINDA PENDENTES
        print(
            f"\nO módulo '{comando}' ainda não foi implementado."
        )
        return 1

    except (
        ErroConfiguracao,
        OSError,
        ValueError,
    ) as erro:
        logging.error(
            "Erro durante a execução: %s",
            erro,
        )

        print(f"\nErro: {erro}")
        return 1


# =====================================================
# MENU INTERATIVO
# =====================================================

def menu_interativo() -> int:
    """Permite escolher comandos pelo terminal."""

    while True:
        mostrar_ajuda()

        try:
            comando = input(
                "\nEscolha um comando: "
            ).strip().lower()

        except (KeyboardInterrupt, EOFError):
            print("\nExecução encerrada.")
            return 0

        if comando in {"sair", "exit", "0"}:
            print("\nRobô encerrado.")
            return 0

        if not comando:
            continue

        resultado = executar_comando(comando)

        if resultado != 0:
            print(
                "\nO comando não foi concluído com sucesso."
            )


# =====================================================
# INÍCIO DO PROGRAMA
# =====================================================

def main() -> int:
    """Ponto de entrada principal do robô."""

    argumentos = sys.argv[1:]

    if not argumentos:
        return menu_interativo()

    if argumentos[0] in {
        "-h",
        "--help",
        "ajuda",
    }:
        mostrar_ajuda()
        return 0

    if len(argumentos) > 1:
        print(
            "Erro: argumentos adicionais não são aceitos."
        )
        return 1

    return executar_comando(
        argumentos[0].lower()
    )


if __name__ == "__main__":
    sys.exit(main())
