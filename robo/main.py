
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
from modules.erp import executar_erp
from modules.email import executar_email
from modules.desktop import executar_desktop
from modules.portal import executar_portal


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
    print("\n" + "=" * 45)
    print("RPA CONTAFACIL - MENU PRINCIPAL")
    print("=" * 45)

    for comando in COMANDOS:
        print(f"  {comando}")

    print("\nExemplo: python main.py portal")
    print("Digite 'sair' para encerrar.")
    print("=" * 45)


def configurar_logs(config: Configuracao) -> None:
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


def executar_comando(comando: str) -> int:
    comando = comando.strip().lower()

    if comando not in COMANDOS:
        print(f"Comando desconhecido: {comando}")
        mostrar_ajuda()
        return 1

    try:
        config = carregar_configuracao()

        if comando == "config":
            exibir_configuracao(config)
            return 0

        configurar_logs(config)

        if comando == "lote":
            print("\nProcessando lotes...")
            return 0 if executar_lotes(config) else 1

        if comando == "desktop":
            print("\nExecutando ERP Desktop...")
            return 0 if executar_desktop(config) else 1

        if comando == "catalogo":
            print("\nColetando catálogo...")
            return 0 if coletar_catalogo(config) else 1

        if comando == "faturas":
            print("\nProcessando faturas PDF...")
            return 0 if executar_faturas(config) else 1

        if comando == "erp":
            print("\nEnviando faturas ao ERP...")
            return 0 if executar_erp(config) else 1

        if comando == "portal":
            print("\nProcessando portal de fornecedores...")
            return 0 if executar_portal(config) else 1

        if comando == "email":
            print("\nEnviando resumo por e-mail...")
            return 0 if executar_email(config) else 1

        print(
            f"O módulo '{comando}' ainda não foi implementado."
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
        print(f"Erro: {erro}")
        return 1


def menu_interativo() -> int:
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
            print("Robô encerrado.")
            return 0

        if comando:
            resultado = executar_comando(comando)

            if resultado != 0:
                print(
                    "\nO comando não foi concluído com sucesso."
                )


def main() -> int:
    argumentos = sys.argv[1:]

    if not argumentos:
        return menu_interativo()

    if argumentos[0] in {
        "-h", "--help", "ajuda",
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
