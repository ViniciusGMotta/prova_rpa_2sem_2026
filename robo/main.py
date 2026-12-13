
import sys

from config.config import (
    ErroConfiguracao,
    carregar_configuracao,
    exibir_configuracao,
)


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
    print("Uso: python main.py <comando>\n")
    print("Comandos disponíveis:")

    for comando in COMANDOS:
        print(f"  {comando}")

    print("\nExemplo: python main.py config")


def executar_comando(comando: str) -> int:
    """Executa um comando do robô."""

    if comando not in COMANDOS:
        print(f"Erro: comando desconhecido: {comando}")
        mostrar_ajuda()
        return 1

    try:
        config = carregar_configuracao()

        if comando == "config":
            exibir_configuracao(config)
            return 0

        print(f"O módulo '{comando}' ainda não foi implementado.")
        return 1

    except ErroConfiguracao as erro:
        print(f"Erro de configuração: {erro}")
        return 1

    except (OSError, ValueError) as erro:
        print(f"Erro ao executar o robô: {erro}")
        return 1


def menu_interativo() -> int:
    """Permite selecionar comandos usando o terminal."""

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

        if not comando:
            continue

        executar_comando(comando)


def main() -> int:
    """Ponto de entrada principal do programa."""

    argumentos = sys.argv[1:]

    if not argumentos:
        return menu_interativo()

    if argumentos[0] in {"-h", "--help", "ajuda"}:
        mostrar_ajuda()
        return 0

    comando = argumentos[0].lower()

    if len(argumentos) > 1:
        print("Erro: argumentos adicionais ainda não são aceitos.")
        return 1

    return executar_comando(comando)


if __name__ == "__main__":
    sys.exit(main())
