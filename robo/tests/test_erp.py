
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from modules.erp import enviar_fatura


class TestesERP(unittest.TestCase):

    def setUp(self):
        self.fatura = {
            "numero": "NF-TESTE-001",
            "documento": "123456789",
            "vencimento": "20/12/2026",
            "valor_brl": 100.0,
        }

        self.config = SimpleNamespace(
            ERP_URL="http://localhost:8000/api/erp/lancamentos",
            ERP_TOKEN="token-teste",
            TIMEOUT_SEGUNDOS=1,
            MAX_RETRIES=3,
        )

    def resposta(self, codigo):
        resposta = Mock()
        resposta.status_code = codigo
        resposta.json.return_value = {
            "id_erp": "ERP-TESTE"
        }
        return resposta

    @patch("modules.erp.time.sleep")
    @patch("modules.erp.requests.post")
    def test_503_depois_sucesso(self, post, sleep):
        post.side_effect = [
            self.resposta(503),
            self.resposta(503),
            self.resposta(201),
        ]

        resultado = enviar_fatura(
            self.fatura,
            self.config,
        )

        self.assertEqual(resultado["status"], "LANCADO")
        self.assertEqual(resultado["tentativas"], 3)
        self.assertEqual(post.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("modules.erp.time.sleep")
    @patch("modules.erp.requests.post")
    def test_503_todas_falham(self, post, sleep):
        post.return_value = self.resposta(503)

        resultado = enviar_fatura(
            self.fatura,
            self.config,
        )

        self.assertEqual(resultado["status"], "FALHA")
        self.assertEqual(resultado["tentativas"], 3)
        self.assertEqual(post.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("modules.erp.requests.post")
    def test_400_sem_retry(self, post):
        post.return_value = self.resposta(400)

        resultado = enviar_fatura(
            self.fatura,
            self.config,
        )

        self.assertEqual(resultado["status"], "FALHA")
        self.assertEqual(resultado["tentativas"], 1)
        self.assertEqual(post.call_count, 1)

    @patch("modules.erp.requests.post")
    def test_401_sem_retry(self, post):
        post.return_value = self.resposta(401)

        resultado = enviar_fatura(
            self.fatura,
            self.config,
        )

        self.assertEqual(resultado["status"], "FALHA")
        self.assertEqual(resultado["tentativas"], 1)
        self.assertEqual(post.call_count, 1)

    @patch("modules.erp.requests.post")
    def test_409_ja_lancado(self, post):
        post.return_value = self.resposta(409)

        resultado = enviar_fatura(
            self.fatura,
            self.config,
        )

        self.assertEqual(resultado["status"], "JA_LANCADO")
        self.assertEqual(resultado["tentativas"], 1)
        self.assertEqual(post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
