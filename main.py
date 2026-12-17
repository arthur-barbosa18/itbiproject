import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from importar import BANCO, normalizar

app = FastAPI(title="ITBI Belo Horizonte")
router = APIRouter(prefix="/api/v1/transacoes", tags=["Transações"])
Texto = Annotated[str, Field(min_length=1, max_length=300, pattern=r"\S")]
Valor = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]
Area = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Id = Annotated[int, Field(gt=0, le=2**63-1)]


class Transacao(BaseModel):
    id: int
    endereco: str
    bairro: str
    ano_construcao: int | None
    area: float | None
    padrao: str
    tipo: str
    ocupacao: str
    valor_declarado: Decimal | None
    valor_base_calculo: Decimal | None
    zona: str
    data_quitacao: date


class Pagina(BaseModel):
    total: int
    page: int
    size: int
    items: list[Transacao]


class Paginacao(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    page: int = Field(1, ge=1, le=10**8)
    size: int = Field(20, ge=1, le=100)


class Filtros(Paginacao):
    bairro: Texto | None = None
    endereco: Texto | None = None
    tipo: Texto | None = None
    ocupacao: Texto | None = None
    padrao: Texto | None = None
    zona: Texto | None = None
    ano_construcao: int | None = Field(None, ge=1, le=9999)
    ano: int | None = Field(None, ge=1, le=9999)
    data_inicio: date | None = None
    data_fim: date | None = None
    area_min: Area | None = None
    area_max: Area | None = None
    valor_min: Valor | None = None
    valor_max: Valor | None = None

    @model_validator(mode="after")
    def intervalos(self):
        for a, b in (("area_min", "area_max"), ("valor_min", "valor_max"),
                     ("data_inicio", "data_fim")):
            inicio, fim = getattr(self, a), getattr(self, b)
            if inicio is not None and fim is not None and inicio > fim:
                raise ValueError(f"{a} deve ser menor ou igual a {b}")
        return self


class Historico(Paginacao):
    endereco: Texto


class Similares(Paginacao):
    id: Id
    tolerancia: int = Field(20, ge=0, le=100)


def conectar():
    if not BANCO.is_file():
        raise HTTPException(503, "Execute a importação do CSV")
    with closing(sqlite3.connect(BANCO.as_uri() + "?mode=ro", uri=True,
                                 check_same_thread=False)) as db:
        db.row_factory = sqlite3.Row
        yield db


Banco = Annotated[sqlite3.Connection, Depends(conectar)]


def resposta(row):
    def reais(campo):
        return Decimal(row[campo]).scaleb(-2) if row[campo] is not None else None

    return Transacao(**dict(row), valor_declarado=reais("declarado"),
                     valor_base_calculo=reais("base"), data_quitacao=row["data"])


def buscar(db, id):
    row = db.execute("SELECT * FROM transacoes WHERE id=?", (id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Transação não encontrada")
    return row


def pagina(db, p, condicoes, args):
    origem = " FROM transacoes"
    if condicoes:
        origem += " WHERE " + " AND ".join(condicoes)
    total = db.execute("SELECT count(*)" + origem, args).fetchone()[0]
    rows = db.execute("SELECT *" + origem + " ORDER BY data DESC,id DESC LIMIT ? OFFSET ?",
                      [*args, p.size, (p.page - 1) * p.size])
    return Pagina(total=total, page=p.page, size=p.size, items=[resposta(r) for r in rows])


@router.get("")
def listar(db: Banco, f: Annotated[Filtros, Query()]) -> Pagina:
    """Filtra por quitação, área construída adquirida (m²) e valor declarado (R$)."""
    condicoes, args = [], []

    def incluir(sql, valor):
        if valor is not None:
            condicoes.append(sql)
            args.append(normalizar(valor) if isinstance(valor, str) else valor)

    for campo in ("bairro", "tipo", "ocupacao", "padrao", "zona", "ano_construcao"):
        incluir(campo + "=?", getattr(f, campo))
    incluir("instr(chave,?)>0", f.endereco)
    incluir("area>=?", f.area_min)
    incluir("area<=?", f.area_max)
    if f.valor_min is not None:
        incluir("declarado>=?", int(f.valor_min * 100))
    if f.valor_max is not None:
        incluir("declarado<=?", int(f.valor_max * 100))
    if f.ano:
        incluir("data>=?", f"{f.ano:04}-01-01")
        incluir("data<=?", f"{f.ano:04}-12-31")
    if f.data_inicio:
        incluir("data>=?", f.data_inicio.isoformat())
    if f.data_fim:
        incluir("data<=?", f.data_fim.isoformat())
    return pagina(db, f, condicoes, args)


@router.get("/historico")
def historico(db: Banco, f: Annotated[Historico, Query()]) -> Pagina:
    """Busca pelo endereço completo, ignorando acentos, caixa e espaços extras."""
    return pagina(db, f, ["chave=?"], [normalizar(f.endereco)])


@router.get("/similares")
def similares(db: Banco, f: Annotated[Similares, Query()]) -> Pagina:
    """Mesmo bairro, tipo e ocupação, com tolerância percentual de área."""
    r = buscar(db, f.id)
    if not r["area"] or r["area"] <= 0:
        raise HTTPException(422, "Transação sem área positiva")
    margem = r["area"] * f.tolerancia / 100
    return pagina(db, f, ["bairro=?", "tipo=?", "ocupacao=?", "id<>?",
                          "area>0", "area BETWEEN ? AND ?"],
                  [r["bairro"], r["tipo"], r["ocupacao"], f.id,
                   r["area"] - margem, r["area"] + margem])


@router.get("/{id}")
def detalhar(db: Banco, id: Annotated[Id, Path()]) -> Transacao:
    return resposta(buscar(db, id))


app.include_router(router)
