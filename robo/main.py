
import argparse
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
from modules.portal import executar_portal
from modules.email import executar_email
from modules.desktop import executar_desktop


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

ORDEM_COMPLETA = (
    "lote",
    "catalogo",
    "faturas",
    "erp",
    "portal",
    "email",
)

logger = logging.getLogger(__name__)


# =====================================================
# LOGS
# =====================================================

def configurar_logs(config: Configuracao) -> None:
    """Configura logs em arquivo e no terminal."""

    config.PASTA_LOGS.mkdir(
        parents=True,
        exist_ok=True,
    )

    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)

    if raiz.handlers:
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

    raiz.addHandler(arquivo)
    raiz.addHandler(console)


# =====================================================
# LIMPEZA DO ESTADO
# =====================================================

def limpar_estado(config: Configuracao) -> bool:
    """
    Limpa o estado local da execução.

    Não apaga arquivos de saída nem registros
    dos sistemas externos.
    """

    caminho = (
        config.PASTA_ESTADO / "estado.json"
    )

    try:
        if caminho.is_file():
            caminho.unlink()
            print("Estado local apagado.")
        else:
            print("Nenhum estado local para apagar.")

        logger.info(
            "Limpeza do estado local solicitada."
        )

        return True

    except OSError as erro:
        logger.error(
            "Erro ao limpar estado: %s",
            erro,
        )
        return False


# =====================================================
# EXECUÇÃO DE UMA ETAPA
# =====================================================

def executar_etapa(
    comando: str,
    config: Configuracao,
) -> bool:
    """Executa o módulo correspondente."""

    etapas = {
        "lote": executar_lotes,
        "desktop": executar_desktop,
        "catalogo": coletar_catalogo,
        "faturas": executar_faturas,
        "erp": executar_erp,
        "portal": executar_portal,
        "email": executar_email,
    }

    funcao = etapas.get(comando)

    if funcao is None:
        raise ValueError(
            f"Módulo desconhecido: {comando}"
        )

    logger.info(
        "Iniciando módulo: %s",
        comando,
    )

    try:
        sucesso = funcao(config)

    except Exception:
        logger.exception(
            "Falha inesperada no módulo %s",
            comando,
        )
        return False

    if sucesso:
        logger.info(
            "Módulo %s concluído.",
            comando,
        )
    else:
        logger.error(
            "Módulo %s não foi concluído.",
            comando,
        )

    return sucesso


# =====================================================
# EXECUÇÃO COMPLETA
# =====================================================

def executar_tudo(config: Configuracao) -> bool:
    """
    Executa os módulos na sequência da prova.

    O Desktop não faz parte desta sequência.
    """

    print("\n" + "=" * 55)
    print("RPA CONTAFACIL - EXECUÇÃO COMPLETA")
    print("=" * 55)

    total = len(ORDEM_COMPLETA)
    concluidas = []

    for indice, comando in enumerate(
        ORDEM_COMPLETA,
        start=1,
    ):
        print()
        print("-" * 55)
        print(
            f"ETAPA {indice}/{total}: "
            f"{comando.upper()}"
        )
        print("-" * 55)

        sucesso = executar_etapa(
            comando,
            config,
        )

        if not sucesso:
            print()
            print("=" * 55)
            print("EXECUÇÃO INTERROMPIDA POR FALHA")
            print(f"Etapa com erro: {comando}")
            print(
                f"Etapas concluídas: {len(concluidas)}/{total}"
            )
            print("=" * 55)

            logger.error(
                "Execução completa interrompida em %s",
                comando,
            )

            return False

        concluidas.append(comando)

    print()
    print("=" * 55)
    print("EXECUÇÃO COMPLETA FINALIZADA")
    print("=" * 55)

    print(f"Etapas concluídas: {len(concluidas)}/{total}")

    for comando in concluidas:
        print(f"  OK - {comando}")

    print()
    print(
        f"Arquivos de saída: {config.PASTA_SAIDA}"
    )

    logger.info(
        "Execução completa finalizada com sucesso."
    )

    return True


# =====================================================
# PROCESSAMENTO DOS COMANDOS
# =====================================================

def executar_comando(
    comando: str,
    limpar: bool = False,
) -> int:
    """Interpreta e executa o comando solicitado."""

    comando = comando.strip().lower()

    if comando not in COMANDOS:
        print(
            f"Comando desconhecido: {comando}"
        )
        return 1

    if limpar and comando != "tudo":
        print(
            "--limpar-estado só pode ser usado "
            "com o comando tudo."
        )
        return 1

    try:
        config = carregar_configuracao()

        if comando == "config":
            exibir_configuracao(config)
            return 0

        configurar_logs(config)

        if limpar:
            if not limpar_estado(config):
                return 1

        if comando == "tudo":
            sucesso = executar_tudo(config)
        else:
            sucesso = executar_etapa(
                comando,
                config,
            )

        return 0 if sucesso else 1

    except (
        ErroConfiguracao,
        OSError,
        ValueError,
    ) as erro:
        logger.error(
            "Erro na execução: %s",
            erro,
        )
        print(f"Erro: {erro}")
        return 1


# =====================================================
# MENU INTERATIVO
# =====================================================

def mostrar_menu() -> None:
    print("\n" + "=" * 45)
    print("RPA CONTAFACIL - MENU")
    print("=" * 45)

    for comando in COMANDOS:
        print(f"  {comando}")

    print()
    print("  sair - Encerrar")
    print("=" * 45)


def menu_interativo() -> int:
    """Executa o menu de comandos."""

    while True:
        mostrar_menu()

        try:
            comando = input(
                "\nEscolha um comando: "
            ).strip().lower()

        except (KeyboardInterrupt, EOFError):
            print("\nExecução encerrada.")
            return 0

        if comando in {
            "sair",
            "exit",
            "0",
        }:
            print("Robô encerrado.")
            return 0

        if not comando:
            continue

        resultado = executar_comando(
            comando,
        )

        if resultado != 0:
            print(
                "\nO comando apresentou uma falha."
            )


# =====================================================
# ARGUMENTOS DO TERMINAL
# =====================================================

def main() -> int:
    """Ponto de entrada principal."""

    if len(sys.argv) == 1:
        return menu_interativo()

    parser = argparse.ArgumentParser(
        description="Automação RPA ContaFacil"
    )

    parser.add_argument(
        "comando",
        choices=COMANDOS,
        help="Módulo que será executado",
    )

    parser.add_argument(
        "--limpar-estado",
        action="store_true",
        help="Limpa o estado local antes de executar tudo",
    )

    argumentos = parser.parse_args()

    return executar_comando(
        comando=argumentos.comando,
        limpar=argumentos.limpar_estado,
    )


if __name__ == "__main__":
    sys.exit(main())
