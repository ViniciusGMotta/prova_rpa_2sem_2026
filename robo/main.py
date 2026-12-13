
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
# MENU E AJUDA
# =====================================================

def mostrar_ajuda() -> None:
    """Mostra os comandos disponíveis."""

    print("\n" + "=" * 45)
    print("RPA CONTAFACIL - MENU PRINCIPAL")
    print("=" * 45)

    for comando in COMANDOS:
        print(f"  {comando}")

    print("\nDigite 'sair' para encerrar.")
    print("Exemplo: python main.py catalogo")
    print("=" * 45)


# =====================================================
# CONFIGURAÇÃO DE LOGS
# =====================================================

def configurar_logs(config: Configuracao) -> None:
    """Registra eventos no terminal e em arquivo."""

    config.PASTA_LOGS.mkdir(
        parents=True,
        exist_ok=True,
    )

    logger_principal = logging.getLogger()
    logger_principal.setLevel(logging.INFO)

    # Evita criar os mesmos handlers várias vezes.
    if logger_principal.handlers:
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

    logger_principal.addHandler(arquivo)
    logger_principal.addHandler(console)


# =====================================================
# EXECUÇÃO DOS COMANDOS
# =====================================================

def executar_comando(comando: str) -> int:
    """Executa o módulo solicitado pelo usuário."""

    comando = comando.strip().lower()

    if comando not in COMANDOS:
        print(f"\nComando desconhecido: {comando}")
        mostrar_ajuda()
        return 1

    try:
        config = carregar_configuracao()

        # Aula 01 - Configuração
        if comando == "config":
            exibir_configuracao(config)
            return 0

        configurar_logs(config)

        # Aulas 02, 03 e 04 - Lotes
        if comando == "lote":
            print("\nIniciando processamento dos lotes...")

            sucesso = executar_lotes(config)

            return 0 if sucesso else 1

        # Aula 10 - Catálogo
        if comando == "catalogo":
            print("\nIniciando coleta do catálogo...")

            sucesso = coletar_catalogo(config)

            return 0 if sucesso else 1

        # Módulos ainda não implementados
        print(
            f"\nO módulo '{comando}' ainda não foi implementado."
        )
        return 1

    except (
        ErroConfiguracao,
        OSError,
        ValueError,
    ) as erro:
        logging.getLogger(__name__).error(
            "Erro durante execução: %s",
            erro,
        )
        print(f"\nErro durante a execução: {erro}")
        return 1


# =====================================================
# MENU INTERATIVO
# =====================================================

def menu_interativo() -> int:
    """Permite executar o robô pelo menu."""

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
# FUNÇÃO PRINCIPAL
# =====================================================

def main() -> int:
    """Ponto de entrada do programa."""

    argumentos = sys.argv[1:]

    # Sem argumentos, abre o menu.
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
        argumentos[0]
    )


if __name__ == "__main__":
    sys.exit(main())
