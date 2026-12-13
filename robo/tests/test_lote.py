
import unittest

from modules.lote import (
    converter_valor,
    converter_data,
    validar_cnpj,
    decidir_status,
    processar_linhas,
)


class TestesLote(unittest.TestCase):

    def test_valor_brasileiro(self):
        self.assertEqual(
            converter_valor("R$ 1.250,00"), 1250.0
        )

    def test_valor_decimal(self):
        self.assertEqual(
            converter_valor("830.40"), 830.40
        )

    def test_valor_invalido(self):
        with self.assertRaises(ValueError):
            converter_valor("abc")

    def test_data_brasileira(self):
        self.assertEqual(
            converter_data("10/12/2026"),
            "10/12/2026",
        )

    def test_data_iso(self):
        self.assertEqual(
            converter_data("2026-12-10"),
            "10/12/2026",
        )

    def test_data_invalida(self):
        with self.assertRaises(ValueError):
            converter_data("35/12/2026")

    def test_cnpj_valido(self):
        self.assertTrue(
            validar_cnpj("11.222.333/0001-81")
        )

    def test_cnpj_invalido(self):
        self.assertFalse(
            validar_cnpj("11.222.333/0001-00")
        )

    def test_aprovado(self):
        self.assertEqual(
            decidir_status(
                1000, "11222333000181",
                "Tecnologia", 10000, 5000
            ),
            "APROVADO",
        )

    def test_auditoria_alcada(self):
        self.assertEqual(
            decidir_status(
                12000, "11222333000181",
                "Tecnologia", 10000, 5000
            ),
            "AUDITORIA",
        )

    def test_auditoria_marketing(self):
        self.assertEqual(
            decidir_status(
                6000, "11222333000181",
                "Marketing", 10000, 5000
            ),
            "AUDITORIA",
        )

    def test_rejeitado(self):
        self.assertEqual(
            decidir_status(
                1000, "11222333000100",
                "Tecnologia", 10000, 5000
            ),
            "REJEITADO_CADASTRO",
        )

    def test_erro_critico(self):
        self.assertEqual(
            decidir_status(
                -100, "11222333000181",
                "Tecnologia", 10000, 5000
            ),
            "ERRO_CRITICO",
        )

    def test_interrupcao_do_lote(self):
        linhas = [
            {
                "id_pagamento": "001",
                "cnpj_fornecedor": "11222333000181",
                "valor": "100,00",
                "vencimento": "10/12/2026",
            },
            {
                "id_pagamento": "002",
                "cnpj_fornecedor": "11222333000181",
                "valor": "-50,00",
                "vencimento": "11/12/2026",
            },
            {
                "id_pagamento": "003",
                "cnpj_fornecedor": "11222333000181",
                "valor": "200,00",
                "vencimento": "12/12/2026",
            },
        ]

        resultados = processar_linhas(
            linhas,
            "teste",
            {"11222333000181": "Tecnologia"},
            10000,
            5000,
        )

        self.assertEqual(
            [r["status"] for r in resultados],
            [
                "APROVADO",
                "ERRO_CRITICO",
                "NAO_PROCESSADO",
            ],
        )


if __name__ == "__main__":
    unittest.main()
