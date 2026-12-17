# Como funciona o main.py do ITBI Belo Horizonte

Guia de leitura das 173 linhas de [main.py](../main.py). Os exemplos de imóveis, endereços e quantidades são fictícios. As referências de linha correspondem à versão documentada.

## 1. Visão geral

A API REST permite consultar transações de ITBI de Belo Horizonte por HTTP. O FastAPI recebe as requisições e entrega JSON, o Pydantic valida e converte dados, e o SQLite armazena os registros. As quatro rotas fazem apenas leitura.

```mermaid
flowchart TD
    A[CSV] --> B[importar.py] --> C[(itbi.sqlite)]
    D[Cliente] -->|HTTP| E[FastAPI]
    E --> F[Validação com Pydantic] --> G[Função da rota]
    G --> H[Funções de consulta] --> C
    C --> I[Linhas do banco] --> J[Modelo de resposta]
    J -->|JSON| D
```

| Arquivo | Responsabilidade |
|---|---|
| [importar.py](../importar.py) | Ler, limpar e importar o CSV |
| [main.py](../main.py) | Disponibilizar as consultas por HTTP |
| `itbi.sqlite` | Armazenar os registros processados |
| [test_api.py](../test_api.py) | Reunir os testes da API |
| [requirements.txt](../requirements.txt) | Declarar dependências Python |

| Método e caminho | Função | Resultado |
|---|---|---|
| GET /api/v1/transacoes | listar | Página de transações filtradas |
| GET /api/v1/transacoes/historico | historico | Página de transações de um endereço completo |
| GET /api/v1/transacoes/similares | similares | Página de transações com características semelhantes |
| GET /api/v1/transacoes/{id} | detalhar | Uma transação |

Para acompanhar uma requisição do começo ao fim, vá à [seção 19](#exemplo). Para entender o código na ordem do arquivo, continue abaixo.

## 2. Importações · linhas 1–10

```python
import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from importar import BANCO, normalizar
```

### Biblioteca padrão do Python

| Nome | Uso |
|---|---|
| `sqlite3` | Conectar ao SQLite e executar SQL |
| `closing` | Garantir o fechamento da conexão ao sair do bloco |
| `date` | Representar uma data de calendário |
| `Decimal` | Fazer contas decimais com valores monetários |
| `Annotated` | Associar metadados a um tipo |

O tipo `float` representa números em binário. Algumas frações decimais precisam de aproximações. Compare os resultados em Python.

```python
0.1 + 0.2                         # 0.30000000000000004
Decimal("0.1") + Decimal("0.2")   # Decimal('0.3')
```

O segundo exemplo cria os decimais a partir de texto para preservar os valores de entrada. O banco guarda dinheiro em centavos inteiros.

### FastAPI e Pydantic

| Nome | Para que serve |
|---|---|
| FastAPI | Criar a aplicação |
| APIRouter | Agrupar rotas |
| Depends | Declarar uma dependência que o FastAPI fornece |
| HTTPException | Interromper a requisição com um erro HTTP |
| Path | Identificar parâmetros no caminho da URL |
| Query | Ler parâmetros na parte da URL depois de `?` |
| BaseModel | Criar modelos de dados com validação |
| ConfigDict | Configurar o comportamento do modelo |
| Field | Definir restrições e valores padrão |
| model_validator | Validar o conjunto de campos de um modelo |

### Importações do próprio projeto

Em [importar.py](../importar.py), `BANCO = Path(__file__).with_name("itbi.sqlite")` aponta para o banco ao lado do módulo. Ali, `Path` vem de `pathlib`. Em `main.py`, o nome `Path` vem do FastAPI e indica um parâmetro da URL.

```python
def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.upper())
    return " ".join("".join(c for c in texto if not unicodedata.combining(c)).split())
```

A função converte o texto em maiúsculas, separa letras e sinais diacríticos com NFD, remove os sinais combinantes e reúne as palavras com um espaço. Assim, `normalizar("  São   José ")` devolve `"SAO JOSE"`. A pontuação continua relevante.

## 3. Aplicação e roteador · linhas 12–13

```python
app = FastAPI(title="ITBI Belo Horizonte")
router = APIRouter(prefix="/api/v1/transacoes", tags=["Transações"])
```

Com as dependências instaladas no ambiente virtual do projeto, execute na raiz o comando do [README](../README.md).

```bash
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

O Uvicorn é o servidor ASGI. Em `main:app`, ele importa o módulo `main.py` e procura o objeto `app`. A opção `--reload` reinicia a aplicação quando o código muda durante o desenvolvimento.

O título aparece na documentação automática. Com o servidor ativo, abra o [Swagger UI](http://127.0.0.1:8000/docs) para experimentar as rotas ou o [ReDoc](http://127.0.0.1:8000/redoc) para consultar os contratos.

O roteador adiciona o prefixo a cada caminho. Por exemplo, `@router.get("/historico")` registra `GET /api/v1/transacoes/historico`. O segmento `v1` permite manter essa versão disponível se surgir uma `v2`. A tag agrupa as operações em “Transações” na documentação.

## 4. Tipos reutilizáveis · linhas 14–17

```python
Texto = Annotated[str, Field(min_length=1, max_length=300, pattern=r"\S")]
Valor = Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=2)]
Area = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Id = Annotated[int, Field(gt=0, le=2**63-1)]
```

Em `nome: str`, a anotação indica o tipo esperado. Em `Annotated[str, Field(min_length=1)]`, o segundo argumento fornece uma regra que o Pydantic interpreta ao validar o modelo. Os quatro nomes acima permitem reutilizar essas regras.

| Tipo | Restrições | Exemplos |
|---|---|---|
| Texto | 1 a 300 caracteres, com pelo menos um caractere que não seja espaço em branco, conforme a expressão regular `\S` | Aceita “Savassi”. Rejeita texto vazio, só espaços ou 301 caracteres |
| Valor | Decimal não negativo, até 15 dígitos no total e até 2 casas decimais, com até 13 dígitos inteiros | Aceita 0 e 2500.50. Rejeita -100 e 150.123 |
| Area | Número finito maior ou igual a zero | Aceita 85.5. Rejeita negativos, infinito e NaN |
| Id | Inteiro de 1 a 9.223.372.036.854.775.807 | O limite superior é o máximo de um inteiro de 64 bits com sinal no SQLite |

Leia `gt` como maior que, `ge` como maior ou igual, `lt` como menor que e `le` como menor ou igual. Em Python, `**` entre números significa potência. Por isso, `2**63-1` representa 2 elevado a 63 menos 1.

## 5. Uma transação na resposta · linhas 20–32

```python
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
```

Ao herdar de `BaseModel`, a classe ganha validação, conversão de tipos, serialização e geração de esquema JSON. Serializar é transformar o objeto em uma representação que o cliente consegue receber.

| Campo | Significado |
|---|---|
| id | Identificador da transação |
| endereco | Endereço do imóvel |
| bairro | Bairro |
| ano_construcao | Ano de construção da unidade |
| area | Área construída adquirida em m² |
| padrao | Padrão de acabamento |
| tipo | Tipo construtivo predominante |
| ocupacao | Classificação de ocupação |
| valor_declarado | Valor declarado na transação |
| valor_base_calculo | Base de cálculo do imposto |
| zona | Informação de zoneamento |
| data_quitacao | Data de quitação do ITBI |

**Aceitar um valor nulo e permitir a omissão do campo são decisões separadas.** Em `area: float | None`, a chave é obrigatória e aceita um número ou `None`. Em `area: float | None = None`, a chave também pode ser omitida porque existe um valor padrão. Em JSON, `None` vira `null`.

Exemplo de resposta de uma consulta por ID. O Pydantic serializa os valores de tipo `Decimal` como strings por padrão.

```json
{
  "id": 123,
  "endereco": "RUA EXEMPLO, 100",
  "bairro": "SAVASSI",
  "ano_construcao": 2015,
  "area": 85.5,
  "padrao": "ALTO",
  "tipo": "APARTAMENTO",
  "ocupacao": "RESIDENCIAL",
  "valor_declarado": "750000.00",
  "valor_base_calculo": "780000.00",
  "zona": "Z1",
  "data_quitacao": "2025-03-15"
}
```

Os valores documentam uma transação histórica. Eles não determinam o preço atual de mercado.

## 6. Página de resultados · linhas 35–39

```python
class Pagina(BaseModel):
    total: int
    page: int
    size: int
    items: list[Transacao]
```

Enviar 500 mil registros de uma vez consumiria memória e banda. A paginação divide o resultado em grupos menores.

- `total` conta todos os registros que satisfazem os filtros.
- `page` indica a página atual, começando em 1.
- `size` indica o máximo solicitado por página.
- `items` contém os registros desta página.

O tipo `list[Transacao]` exige que cada item siga o modelo da seção 5. Um modelo que contém outros modelos é um exemplo de composição. Com 23 resultados e tamanho 20, a segunda página terá 3 itens, embora `size` continue valendo 20.

## 7. Paginação na entrada · linhas 42–45

```python
class Paginacao(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    page: int = Field(1, ge=1, le=10**8)
    size: int = Field(20, ge=1, le=100)
```

O cliente envia parâmetros de `Paginacao` e recebe uma `Pagina`. O primeiro argumento de cada `Field` é o valor padrão.

| Parâmetro | Padrão | Mínimo | Máximo |
|---|---:|---:|---:|
| page | 1 | 1 | 100.000.000 |
| size | 20 | 1 | 100 |

`extra="forbid"` rejeita campos desconhecidos. Um erro de digitação como `?bairrro=Centro` gera HTTP 422. Já `str_strip_whitespace=True` retira espaços nas extremidades dos textos. Os modelos derivados herdam as duas opções.

Experimente `?page=3&size=50`. Já `?page=0` e `?size=1000` excedem os limites permitidos.

## 8. Filtros e validação de intervalos · linhas 48–71

```python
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
```

A classe `Filtros(Paginacao)` herda `page`, `size` e as configurações. Todos os campos adicionais têm padrão `None`, então você pode consultar sem preencher nenhum deles.

```mermaid
classDiagram
    BaseModel <|-- Paginacao
    Paginacao <|-- Filtros
    Paginacao <|-- Historico
    Paginacao <|-- Similares
    class Paginacao {
        int page
        int size
    }
    class Filtros {
        str bairro
        str endereco
        int ano
        float area_min
        Decimal valor_max
    }
    class Historico {
        str endereco
    }
    class Similares {
        int id
        int tolerancia
    }
```

| Parâmetros | O que filtram |
|---|---|
| bairro, tipo, ocupacao, padrao, zona | Igualdade nos respectivos campos após normalização |
| endereco | Trecho do endereço |
| ano_construcao | Ano de construção |
| ano | Ano de quitação do ITBI |
| data_inicio, data_fim | Limites de data de quitação |
| area_min, area_max | Limites de área em m² |
| valor_min, valor_max | Limites do valor declarado em reais |

Um imóvel construído em 1990 pode ter quitação em 2025. Para selecionar essa combinação, use `?ano_construcao=1990&ano=2025`.

### Como funciona intervalos()

Em `?area_min=200&area_max=100`, cada número é válido isoladamente. O par é incoerente. O decorador `@model_validator(mode="after")` executa a verificação depois da conversão dos campos.

1. O laço desempacota cada par de nomes nas variáveis `a` e `b`. Ele verifica área, valor e datas, nessa ordem.
2. `getattr(self, "area_min")` equivale a `self.area_min`. Com o nome em uma variável, o mesmo código atende aos três pares.
3. As verificações `is not None` permitem intervalos com apenas uma ponta e preservam o zero como limite válido.
4. Se o início ultrapassar o fim, a f-string monta a mensagem de `ValueError` com os nomes dos campos. O FastAPI devolve HTTP 422. Limites iguais são permitidos.
5. `return self` devolve o próprio modelo validado.

## 9. Parâmetros de histórico e similares · linhas 74–80

```python
class Historico(Paginacao):
    endereco: Texto


class Similares(Paginacao):
    id: Id
    tolerancia: int = Field(20, ge=0, le=100)
```

Ambos herdam a paginação. Em `Historico`, o endereço é obrigatório. Na URL, `%20` representa um espaço.

```http
GET /api/v1/transacoes/historico?endereco=Rua%20Exemplo%20100
GET /api/v1/transacoes/similares?id=123&tolerancia=20
```

Em `Similares`, o ID é obrigatório. A tolerância aceita inteiros de 0 a 100 e tem padrão de 20%. Para uma referência de 100 m², o intervalo padrão vai de 80 a 120 m².

## 10. Conexão e injeção de dependência · linhas 83–92

```python
def conectar():
    if not BANCO.is_file():
        raise HTTPException(503, "Execute a importação do CSV")
    with closing(sqlite3.connect(BANCO.as_uri() + "?mode=ro", uri=True,
                                 check_same_thread=False)) as db:
        db.row_factory = sqlite3.Row
        yield db


Banco = Annotated[sqlite3.Connection, Depends(conectar)]
```

`BANCO.is_file()` verifica a presença do arquivo. Se faltar, a exceção gera HTTP 503 com o corpo abaixo.

```json
{"detail": "Execute a importação do CSV"}
```

### Abertura e fechamento

- `BANCO.as_uri()` converte o caminho em algo como `file:///home/arthur/projeto/itbi.sqlite`.
- `uri=True` manda o SQLite interpretar os parâmetros da URI. A opção `?mode=ro` abre o arquivo em modo de leitura e impede alterações nele por essa conexão.
- `check_same_thread=False` permite usar a conexão em uma thread diferente daquela que a abriu. O FastAPI pode executar funções síncronas em threads de trabalho distintas. Essa opção por si só não coordena acessos simultâneos.
- `db.row_factory = sqlite3.Row` permite ler tanto `row[0]` quanto `row["id"]`. O acesso por nome facilita entender o significado das colunas.

O bloco `with closing(...)` garante o fechamento mesmo se ocorrer uma exceção. A ideia equivale a esta estrutura simplificada.

```python
db = sqlite3.connect(...)
try:
    yield db
finally:
    db.close()
```

### Por que yield?

A presença de `yield` transforma a função em um gerador. Ela fornece a conexão e suspende a execução. O FastAPI administra a retomada para a limpeza ao encerrar o uso da dependência.

```mermaid
sequenceDiagram
    participant F as FastAPI
    participant D as conectar()
    participant E as Rota
    participant S as SQLite
    F->>D: Resolver dependência
    D->>S: Abrir conexão
    D-->>F: yield db
    F->>E: Fornecer db e parâmetros
    E->>S: Executar SQL
    S-->>E: Linhas
    E-->>F: Modelo de resposta
    F->>D: Finalizar dependência
    D->>S: Fechar conexão
```

Em `Banco = Annotated[sqlite3.Connection, Depends(conectar)]`, o tipo indica o objeto esperado e `Depends` informa ao FastAPI como obtê-lo. Cada rota declara `db: Banco` e recebe a conexão pronta. Isso é **injeção de dependência**.

## 11. Da linha do banco ao JSON · linhas 95–100

```python
def resposta(row):
    def reais(campo):
        return Decimal(row[campo]).scaleb(-2) if row[campo] is not None else None

    return Transacao(**dict(row), valor_declarado=reais("declarado"),
                     valor_base_calculo=reais("base"), data_quitacao=row["data"])
```

A função `resposta` adapta os nomes e tipos do banco ao contrato público.

| SQLite | API |
|---|---|
| declarado, inteiro em centavos | valor_declarado, Decimal em reais |
| base, inteiro em centavos | valor_base_calculo, Decimal em reais |
| data, texto em formato ISO | data_quitacao, objeto date |
| chave | Campo interno de pesquisa |

A função interna `reais` consegue usar `row` do escopo externo. Esse acesso é um exemplo de *closure*. Se o campo estiver vazio no banco, ela preserva `None`. Caso contrário, `.scaleb(-2)` multiplica por 10 elevado a -2.

```python
Decimal(100).scaleb(-2)       # Decimal('1.00')
Decimal(15050).scaleb(-2)     # Decimal('150.50')
Decimal(50000000).scaleb(-2)  # Decimal('500000.00')
```

### O que significa **dict(row)?

`dict(row)` transforma a linha em um dicionário. Os dois asteriscos na chamada desempacotam as chaves como argumentos nomeados. Por exemplo, `funcao(**{"id": 123, "bairro": "SAVASSI"})` equivale a `funcao(id=123, bairro="SAVASSI")`.

O código fornece explicitamente os dois valores convertidos e a data. O Pydantic interpreta a data e, pela configuração padrão de `Transacao`, ignora colunas extras como `chave`, `declarado`, `base` e `data`. A opção de rejeitar extras foi definida em outra classe, `Paginacao`.

## 12. Busca por ID · linhas 103–107

```python
def buscar(db, id):
    row = db.execute("SELECT * FROM transacoes WHERE id=?", (id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Transação não encontrada")
    return row
```

`SELECT *` pede todas as colunas. A condição `WHERE id=?` seleciona o registro. O SQLite recebe o valor em separado, por meio de `(id,)`. A vírgula cria uma tupla de um elemento. Sem ela, `(id)` seria apenas o próprio valor entre parênteses.

Essa consulta parametrizada mantém o valor separado da instrução SQL e protege contra injeção por esse parâmetro. `fetchone()` devolve uma linha ou `None`. Se não houver registro, a exceção interrompe a execução com HTTP 404 e a mensagem “Transação não encontrada”.

A função devolve a linha original. Assim, `similares` pode acessar a área e `detalhar` pode converter a linha inteira em resposta.

## 13. Paginação compartilhada · linhas 110–117

```python
def pagina(db, p, condicoes, args):
    origem = " FROM transacoes"
    if condicoes:
        origem += " WHERE " + " AND ".join(condicoes)
    total = db.execute("SELECT count(*)" + origem, args).fetchone()[0]
    rows = db.execute("SELECT *" + origem + " ORDER BY data DESC,id DESC LIMIT ? OFFSET ?",
                      [*args, p.size, (p.page - 1) * p.size])
    return Pagina(total=total, page=p.page, size=p.size, items=[resposta(r) for r in rows])
```

Três rotas usam essa função. `db` é a conexão, `p` traz página e tamanho, `condicoes` contém expressões SQL e `args` guarda os valores na mesma ordem dos marcadores.

```python
condicoes = ["bairro=?", "area>=?", "declarado<=?"]
args = ["SAVASSI", 80, 90000000]
```

### Construção e contagem

O trecho inicial é ` FROM transacoes`. Se a lista tiver elementos, `" AND ".join(condicoes)` une as expressões com `AND`. Uma lista vazia dispensa o `WHERE`. A primeira consulta usa esse trecho para contar todos os registros correspondentes.

```sql
SELECT count(*) FROM transacoes
WHERE bairro=? AND area>=? AND declarado<=?
```

Se a primeira linha contiver o número 127, `fetchone()[0]` extrai 127 da primeira coluna.

### Ordenação e recorte

A segunda consulta reutiliza os mesmos filtros.

```sql
SELECT * FROM transacoes
WHERE bairro=? AND area>=? AND declarado<=?
ORDER BY data DESC, id DESC LIMIT ? OFFSET ?
```

A quitação mais recente vem primeiro. Quando as datas coincidem, o maior ID vem primeiro para dar uma ordem previsível. `LIMIT` controla a quantidade máxima. `OFFSET` pula os primeiros registros segundo a fórmula `(page - 1) * size`.

| Página | LIMIT | OFFSET | Posições se houver registros suficientes |
|---:|---:|---:|---|
| 1 | 20 | 0 | 1–20 |
| 2 | 20 | 20 | 21–40 |
| 3 | 20 | 40 | 41–60 |
| 4 | 20 | 60 | 61–80 |

Em `[*args, p.size, (p.page - 1) * p.size]`, o asterisco expande a lista. Se `args = ["SAVASSI", 80]`, então `[*args, 20, 40]` produz `["SAVASSI", 80, 20, 40]`. A ordem precisa acompanhar cada `?`.

A expressão `[resposta(r) for r in rows]` é uma compreensão de lista. Ela faz o mesmo que o laço abaixo antes de montar `Pagina`.

```python
items = []
for r in rows:
    items.append(resposta(r))
```

## 14. Busca com filtros · linhas 120–146

```python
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
```

### Como ler a assinatura

- O decorador `@router.get("")` registra uma operação GET no próprio prefixo.
- `db: Banco` pede a conexão ao FastAPI.
- `f: Annotated[Filtros, Query()]` instrui o FastAPI a construir um objeto `Filtros` com os parâmetros da URL.
- `-> Pagina` declara o modelo que o FastAPI usa para validar, serializar e documentar a resposta.
- O texto entre aspas triplas é a *docstring* da função e aparece na documentação da operação.

### Como os filtros viram SQL

`condicoes, args = [], []` cria duas listas independentes. A função interna `incluir` usa essas listas do escopo externo. Ela ignora valores ausentes, adiciona a condição SQL e usa `isinstance(valor, str)` para decidir se deve normalizar o argumento.

```python
incluir("bairro=?", "Savassi")
incluir("area>=?", None)
# condicoes fica ["bairro=?"]
# args fica ["SAVASSI"]
```

O laço sobre os nomes de colunas equivale às seis chamadas abaixo.

```python
incluir("bairro=?", f.bairro)
incluir("tipo=?", f.tipo)
incluir("ocupacao=?", f.ocupacao)
incluir("padrao=?", f.padrao)
incluir("zona=?", f.zona)
incluir("ano_construcao=?", f.ano_construcao)
```

Os nomes usados para montar o SQL vêm de uma lista fixa no código. Os valores recebidos do cliente entram pelos marcadores `?`.

### Endereço, área e dinheiro

No SQLite, `instr('RUA DA BAHIA 100', 'BAHIA')` devolve a posição inicial do trecho, contando a partir de 1. Se o trecho estiver ausente, devolve 0. Por isso, `instr(chave,?)>0` procura uma parte do endereço normalizado.

As condições `area>=?` e `area<=?` incluem os limites. Com `?area_min=80&area_max=120`, imóveis de exatamente 80 ou 120 m² entram no resultado.

Os filtros monetários usam a coluna `declarado`. O código multiplica o valor em reais por 100 e o converte em inteiro. Assim, `?valor_min=500000` produz o parâmetro 50000000 em centavos. Na saída, `resposta()` faz a conversão inversa.

### Ano e datas

Com `?ano=2025`, o código cria os limites `2025-01-01` e `2025-12-31`. A especificação `:04` preenche o ano com zeros à esquerda até quatro dígitos. Por exemplo, `f"{25:04}"` resulta em `"0025"`.

`date(2025, 3, 15).isoformat()` produz `"2025-03-15"`. No formato fixo AAAA-MM-DD, a ordem alfabética das datas coincide com a cronológica. Isso permite comparar as datas armazenadas como texto.

Como todas as condições se unem por `AND`, combinar ano e datas usa a interseção dos períodos. Com `?ano=2025&data_inicio=2025-07-01`, a busca cobre julho a dezembro de 2025. Com início em 2026, a interseção fica vazia. Ao final, `pagina()` executa a busca.

## 15. Histórico por endereço · linhas 149–152

```python
@router.get("/historico")
def historico(db: Banco, f: Annotated[Historico, Query()]) -> Pagina:
    """Busca pelo endereço completo, ignorando acentos, caixa e espaços extras."""
    return pagina(db, f, ["chave=?"], [normalizar(f.endereco)])
```

Aqui a comparação é `chave=?`. O endereço completo precisa coincidir após a normalização. Para visualizar a diferença, considere a busca por “Rua Exemplo 100”.

| Endereço armazenado | listar | historico |
|---|---|---|
| RUA EXEMPLO 100 | Sim | Sim |
| RUA EXEMPLO 1000 | Sim | Não |
| RUA EXEMPLO 100 AP 201 | Sim | Não |

A consulta equivalente para a primeira página com tamanho padrão usa o endereço normalizado como primeiro parâmetro.

```sql
SELECT * FROM transacoes WHERE chave=?
ORDER BY data DESC, id DESC LIMIT 20 OFFSET 0
```

Uma igualdade de endereço pode reunir unidades diferentes se a base não identificar apartamentos separadamente. Por isso, interprete o resultado como histórico do endereço registrado.

## 16. Transações semelhantes · linhas 155–165

```python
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
```

1. `buscar(db, f.id)` recupera a referência. Um ID inexistente gera 404.
2. A condição com `not r["area"]` captura valor ausente ou zero. A segunda comparação também rejeita negativos. A resposta nesse caso é HTTP 422.
3. A margem é a área multiplicada pela tolerância e dividida por 100.
4. A consulta usa as características da referência e exclui o próprio ID.

Imagine a transação 123 de um apartamento residencial na Savassi com 100 m². Com 20% de tolerância, a margem é de 20 m².

```text
   80 m²             100 m²             120 m²
     |------------------|------------------|
  mínimo            referência           máximo
```

| Condição | Finalidade |
|---|---|
| bairro=? | Mesmo bairro |
| tipo=? | Mesmo tipo construtivo |
| ocupacao=? | Mesma ocupação |
| id<>? | Excluir a transação de referência |
| area>0 | Exigir uma área positiva |
| area BETWEEN ? AND ? | Incluir as áreas entre os limites, inclusive |

Nesse exemplo, os parâmetros anteriores à paginação seriam `["SAVASSI", "APARTAMENTO", "RESIDENCIAL", 123, 80.0, 120.0]`. Com tolerância zero, a área precisa ser igual à da referência.

A semelhança segue regras fixas. A consulta não leva em conta preço, ano de construção, padrão de acabamento, distância geográfica ou período de quitação. A ordenação vem de `pagina()`, portanto os resultados mais recentes aparecem primeiro. Não há pontuação de semelhança. Outra transação do mesmo imóvel pode aparecer porque a exclusão usa o ID da transação.

## 17. Detalhes por ID · linhas 168–170

```python
@router.get("/{id}")
def detalhar(db: Banco, id: Annotated[Id, Path()]) -> Transacao:
    return resposta(buscar(db, id))
```

Em `GET /api/v1/transacoes/123`, o trecho `{id}` captura 123. O FastAPI interpreta `Path()` como parâmetro de caminho e aplica as restrições de `Id`. Compare com `GET /api/v1/transacoes?bairro=Savassi`, em que o bairro é um parâmetro de consulta.

A chamada interna é avaliada primeiro. A expressão de retorno equivale a estas duas etapas.

```python
row = buscar(db, id)
transacao = resposta(row)
return transacao
```

A ordem das rotas importa. Se `/{id}` viesse primeiro, poderia capturar os textos `historico` e `similares` e gerar erro na validação do inteiro. O arquivo registra os caminhos fixos antes do caminho dinâmico.

## 18. Registro final · linha 173

```python
app.include_router(router)
```

Essa chamada incorpora as operações do roteador à aplicação que o Uvicorn carrega. A estrutura final fica assim.

```text
app
└── /api/v1/transacoes
    ├── GET ""           → listar
    ├── GET /historico   → historico
    ├── GET /similares   → similares
    └── GET /{id}        → detalhar
```

A mesma aplicação poderia futuramente incorporar outros roteadores com `app.include_router(estatisticas_router)` ou `app.include_router(chat_router)`, após defini-los.

<a id="exemplo"></a>

## 19. Uma requisição completa

Imagine que o cliente quer a segunda página de transações da Savassi quitadas em 2025, com área a partir de 80 m², valor declarado até R$ 900.000 e dez registros por página.

```http
GET /api/v1/transacoes?bairro=Savassi&ano=2025&area_min=80&valor_max=900000&page=2&size=10
```

[Experimentar a consulta com o servidor local ativo](http://127.0.0.1:8000/api/v1/transacoes?bairro=Savassi&ano=2025&area_min=80&valor_max=900000&page=2&size=10)

### 1. Identificação da rota e preparação dos argumentos

O FastAPI encontra `listar`, resolve a dependência `Banco` e valida os parâmetros. Para entender a entrada da função, imagine o modelo abaixo. Os outros filtros recebem `None`.

```python
Filtros(
    bairro="Savassi",
    ano=2025,
    area_min=80.0,
    valor_max=Decimal("900000"),
    page=2,
    size=10
)
```

### 2. Construção das condições

```python
condicoes = [
    "bairro=?",
    "area>=?",
    "declarado<=?",
    "data>=?",
    "data<=?"
]
args = ["SAVASSI", 80.0, 90000000, "2025-01-01", "2025-12-31"]
```

### 3. Contagem e seleção da página

```sql
SELECT count(*) FROM transacoes
WHERE bairro=? AND area>=? AND declarado<=? AND data>=? AND data<=?
```

A segunda consulta recebe também os valores 10 e 10. O primeiro limita o tamanho e o segundo pula os dez resultados da primeira página.

```sql
SELECT * FROM transacoes
WHERE bairro=? AND area>=? AND declarado<=? AND data>=? AND data<=?
ORDER BY data DESC, id DESC LIMIT ? OFFSET ?
```

### 4. Conversão e resposta

Cada linha passa por `resposta()`. O FastAPI serializa a página. Se houvesse 127 correspondências, a página 2 conteria os registros 11 a 20. O exemplo abreviado mostra apenas o primeiro item dessa página.

```json
{
  "total": 127,
  "page": 2,
  "size": 10,
  "items": [
    {
      "id": 345,
      "endereco": "RUA EXEMPLO, 100",
      "bairro": "SAVASSI",
      "ano_construcao": 2010,
      "area": 95.0,
      "padrao": "ALTO",
      "tipo": "APARTAMENTO",
      "ocupacao": "RESIDENCIAL",
      "valor_declarado": "850000.00",
      "valor_base_calculo": "870000.00",
      "zona": "Z1",
      "data_quitacao": "2025-11-10"
    }
  ]
}
```

Ao finalizar o uso da dependência, o FastAPI retoma o gerador e o bloco `closing` fecha a conexão.

## 20. Códigos HTTP

| Código | Significado | Exemplo |
|---|---|---|
| 200 | Sucesso | Consulta válida, inclusive sem correspondências |
| 404 | Recurso não encontrado | ID válido, mas inexistente |
| 422 | Erro de validação | Intervalo invertido, ID inválido ou referência sem área positiva |
| 503 | Serviço indisponível | Arquivo do banco ausente |
| 500 | Erro interno | Exceção inesperada sem tratamento específico |

Uma pesquisa válida que encontra zero registros responde com HTTP 200 e uma página vazia.

```json
{"total": 0, "page": 1, "size": 20, "items": []}
```

Ao buscar um ID específico inexistente, o cliente recebe HTTP 404.

```json
{"detail": "Transação não encontrada"}
```

## 21. Conceitos de Python e engenharia de software

| Conceito | Onde observar |
|---|---|
| API REST e versionamento | Rotas GET sob /api/v1 |
| Anotação de tipo | `id: int` |
| Apelidos de tipo e metadados | `Texto`, `Valor`, `Area`, `Id` e `Annotated` |
| Herança | `Filtros(Paginacao)` |
| Composição | `list[Transacao]` |
| Injeção de dependência | `Depends(conectar)` |
| Gerenciador de contexto | `with closing(...)` |
| Gerador | `yield db` |
| Função interna com acesso ao escopo externo | `reais` e `incluir` |
| Decoradores | `@router.get` e `@model_validator` |
| Validação individual e entre campos | `Field` e `intervalos` |
| SQL parametrizado | Marcadores `?` e argumentos separados |
| Paginação | `LIMIT` e `OFFSET` |
| Serialização | Modelos de resposta do Pydantic |
| Exceções | `raise HTTPException(...)` |
| Desempacotamento | `**dict(row)` e `[*args, ...]` |
| Compreensão de lista | `[resposta(r) for r in rows]` |
| Acesso dinâmico a atributos | `getattr(f, campo)` |
| Reutilização de lógica, princípio DRY | `buscar`, `pagina` e `resposta` |

## 22. Avaliação da arquitetura

Para um protótipo local, o arquivo mantém próximas as partes que você precisa acompanhar durante uma consulta. Vale preservar o dinheiro em centavos, as conexões de leitura com fechamento automático, as consultas parametrizadas e a separação entre importação e consulta. Os tipos reutilizáveis, a validação de intervalos e a paginação compartilhada mantêm as respostas consistentes.

### Possíveis melhorias conforme o projeto crescer

| Ideia | Motivo |
|---|---|
| Separar acesso ao banco e modelos | Facilitar manutenção e reutilização |
| Anotar tipos nas funções auxiliares | Melhorar a leitura e o suporte da IDE |
| Examinar índices e planos de execução | Localizar gargalos com dados reais |
| Avaliar paginação por cursor | Evitar pular muitos registros em páginas profundas |
| Investigar a busca parcial de endereço | A função instr pode exigir a leitura de muitas linhas |
| Criar uma classificação de semelhança | Priorizar transações mais próximas dos critérios desejados |
| Adicionar agregações | Consultar médias, contagens e preço por m² |

Uma organização futura possível seria a seguinte. Essas pastas e módulos são sugestões. O arquivo atual ainda é pequeno o suficiente para manter a API reunida.

```text
itbiproject/
├── main.py
├── importar.py
├── database.py
├── schemas.py
├── routers/
│   ├── transacoes.py
│   ├── estatisticas.py
│   └── chat.py
├── services/
│   ├── transacoes.py
│   └── similares.py
├── tests/
│   └── test_api.py
├── itbi.sqlite
└── requirements.txt
```

## 23. Mapa para revisar o arquivo

```mermaid
flowchart TD
    A[Aplicação e roteador] --> E[Rotas]
    E --> B[Modelos de entrada e saída]
    E --> C[Conexão com o banco]
    E --> D[Funções compartilhadas]
    C --> F[(SQLite)]
    D --> F
```

| Linhas | Responsabilidade |
|---|---|
| 1–17 | Importações, aplicação, roteador e tipos reutilizáveis |
| 20–80 | Modelos de entrada e saída e suas validações |
| 83–92 | Ciclo de vida da conexão |
| 95–117 | Conversão, busca e paginação |
| 120–170 | Rotas HTTP e regras de consulta |
| 173 | Inclusão do roteador na aplicação |

Para revisar, acompanhe três funções. **conectar()** explica como a rota recebe o banco. **listar()** mostra como os parâmetros da URL viram filtros. **pagina()** transforma esses filtros em duas consultas e entrega o resultado. Depois, compare como `historico()` e `similares()` reaproveitam a mesma paginação com condições diferentes.
