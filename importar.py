import csv
import sqlite3
import sys
import unicodedata
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

BANCO = Path(__file__).with_name("itbi.sqlite")
CABECALHO = "Endereco;Bairro;Ano de Construcao Unidade;Area Terreno Total;Area Construida Adquirida;Area Adquirida (Unidades Somadas);Padrao Acabamento (Unidade);Fracao Ideal Adquirida;Tipo Construtivo Preponderante;Descrição Tipo Ocupacao (Unidade);Valor Declarado;Valor Base Calculo;Zona Uso;Data Quitacao;Ano de Construcao (Unidade);Zona Uso ITBI".split(";")


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.upper())
    return " ".join("".join(c for c in texto if not unicodedata.combining(c)).split())


def numero(s):
    if s.strip() in ("", "-"):
        return None
    return Decimal(s.replace(".", "").replace(",", "."))


def centavos(s):
    valor = numero(s)
    if valor is None:
        return None
    return int((valor * 100).to_integral_exact())


def converter(r):
    dia, mes, ano = map(int, r[13].split("/"))
    construcao = int(numero(r[2] or r[14]) or 0) or None
    return (r[0], normalizar(r[0]), normalizar(r[1]), construcao,
            str(numero(r[4])) if numero(r[4]) is not None else None,
            normalizar(r[6]), normalizar(r[8]), normalizar(r[9]),
            centavos(r[10]), centavos(r[11]), normalizar(r[12] or r[15]),
            date(ano, mes, dia).isoformat())


def importar(arquivo, destino=BANCO):
    with TemporaryDirectory(dir=destino.parent) as pasta:
        novo = Path(pasta) / "novo.sqlite"
        with closing(sqlite3.connect(novo)) as db, open(arquivo, encoding="utf-8-sig", newline="") as f:
            linhas = csv.reader(f, delimiter=";")
            if next(linhas) != CABECALHO:
                raise ValueError("Cabeçalho incompatível")
            db.execute("""CREATE TABLE transacoes(
                id INTEGER PRIMARY KEY, endereco TEXT, chave TEXT, bairro TEXT,
                ano_construcao INTEGER, area REAL, padrao TEXT, tipo TEXT,
                ocupacao TEXT, declarado INTEGER, base INTEGER, zona TEXT, data TEXT)""")
            try:
                db.executemany("INSERT INTO transacoes VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?)",
                               map(converter, linhas))
            except Exception as erro:
                raise ValueError(f"Linha {linhas.line_num}: {erro}") from erro
            if not db.total_changes:
                raise ValueError("CSV vazio")
            db.executescript("""
                CREATE INDEX periodo ON transacoes(data,id);
                CREATE INDEX local ON transacoes(bairro,data,id);
                CREATE INDEX endereco_idx ON transacoes(chave,data,id);
                CREATE INDEX similares ON transacoes(bairro,tipo,ocupacao,area);
            """)
            print(db.total_changes, "registros")
        novo.replace(destino)


if __name__ == "__main__":
    importar(sys.argv[1])
