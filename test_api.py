import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from importar import CABECALHO, importar
from main import app

BASE = "/api/v1/transacoes"


class TestAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        arquivo = Path(tmp.name) / "dados.csv"
        banco = arquivo.with_suffix(".sqlite")
        with arquivo.open("w") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(CABECALHO)
            for dia, area in enumerate(["50", "60", "61", "-"], 1):
                writer.writerow(["Rua São João", "Sé", "", "", area, "", "P3", "",
                                 "AP", "RESIDENCIAL", "1.234,56", "2000", "",
                                 f"0{dia}/01/2025", "2001", "ZAP"])
        importar(arquivo, banco)
        p = patch("main.BANCO", banco)
        p.start()
        self.addCleanup(p.stop)
        self.c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.c.aclose)

    async def test_lista(self):
        r = await self.c.get(BASE, params=dict(bairro="se", ano=2025, area_min=50,
                                             valor_max="1234.56", size=1, page=2))
        self.assertEqual(r.json()["total"], 3)
        self.assertEqual(r.json()["items"][0]["id"], 2)
        self.assertEqual((await self.c.get(BASE + "?ano=2024")).json()["total"], 0)

    async def test_detalhe(self):
        item = (await self.c.get(BASE + "/1")).json()
        self.assertEqual(item["valor_declarado"], "1234.56")
        self.assertEqual(item["ano_construcao"], 2001)
        self.assertEqual((await self.c.get(BASE + "/99")).status_code, 404)

    async def test_historico_e_similares(self):
        r = await self.c.get(BASE + "/historico", params={"endereco": "rua sao joao"})
        self.assertEqual(r.json()["total"], 4)
        r = await self.c.get(BASE + "/similares?id=1")
        self.assertEqual([i["id"] for i in r.json()["items"]], [2])

    async def test_invalidos(self):
        for q in ["?size=101", "?area_min=10&area_max=1", "/similares?id=4", "/historico"]:
            self.assertEqual((await self.c.get(BASE + q)).status_code, 422)
