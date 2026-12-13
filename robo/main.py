
import logging
import sys
from logging.handlers import RotatingFileHandler

from config.config import (
    ErroConfiguracao,
    carregar_configuracao,
    exibir_configuracao,
)
from modules.lote import executar_lotes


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


def mostrar_ajuda() -> None:
    print("\nRPA ContaFacil")
    print("=" * 40)
    print("Comandos disponíveis:")

    for comando in COMANDOS:
        print(f"  {comando}")

    print("\nExemplo: python main.py lote")


def configurar_logs(config) -> None:
    """Configura logs em arquivo e no terminal."""

    config.PASTA_LOGS.mkdir(
        parents=True,
        exist_ok=True,
    )

    logger = logging.getLogger()

    if logger.handlers:
        return

    logger.setLevel(logging.INFO)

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


def executar_comando(comando: str) -> int:
    """Executa o módulo solicitado."""

    if comando not in COMANDOS:
        print(f"Comando desconhecido: {comando}")
        mostrar_ajuda()
        return 1

    try:
        config = carregar_configuracao()

        if comando == "config":
            exibir_configuracao(config)
            return 0

        if comando == "lote":
            configurar_logs(config)

            sucesso = executar_lotes(config)

            return 0 if sucesso else 1

        print(
            f"O módulo '{comando}' ainda não foi implementado."
        )
        return 1

    except (ErroConfiguracao, OSError, ValueError) as erro:
        print(f"Erro durante a execução: {erro}")
        return 1


def menu_interativo() -> int:
    """Mostra o menu para escolha de comandos."""

    while True:
        mostrar_ajuda()
        print("Digite 'sair' para encerrar.")

        try:
            comando = input("\nComando: ").strip().lower()

        except (KeyboardInterrupt, EOFError):
            print("\nExecução encerrada.")
            return 0

        if comando in {"sair", "exit", "0"}:
            print("Robô encerrado.")
            return 0

        if comando:
            executar_comando(comando)


def main() -> int:
    argumentos = sys.argv[1:]

    if not argumentos:
        return menu_interativo()

    if argumentos[0] in {"-h", "--help", "ajuda"}:
        mostrar_ajuda()
        return 0

    if len(argumentos) > 1:
        print("Erro: argumentos adicionais não são aceitos.")
        return 1

    return executar_comando(argumentos[0].lower())


if __name__ == "__main__":
    sys.exit(main())
