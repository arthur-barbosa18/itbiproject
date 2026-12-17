# Como o FastAPI funciona na API de ITBI

[Voltar ao README e iniciar o servidor](../README.md)

O FastAPI é o framework Python que associa uma requisição HTTP a uma função, valida os dados recebidos e transforma o retorno em uma resposta HTTP. Neste projeto, as regras de consulta ficam em [main.py](../main.py). Vamos acompanhar uma busca desde a URL até o JSON.

## 1. O que acontece ao iniciar o projeto

```bash
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

| Trecho | O que faz |
|---|---|
| `.venv/bin/python -m uvicorn` | Executa o servidor Uvicorn com as dependências do projeto. |
| `main:app` | Importa o módulo `main.py` e procura o objeto `app`. Equivale a localizar `from main import app`. |
| `--host 127.0.0.1 --port 8000` | Escuta conexões locais na porta 8000. |
| `--reload` | Reinicia a aplicação quando arquivos Python mudam durante o desenvolvimento. |

O Uvicorn recebe HTTP e se comunica com a aplicação por uma interface Python chamada ASGI. O FastAPI decide qual função executar. O SQLite guarda os dados em arquivo e dispensa outro servidor. A carga do CSV é executada separadamente por [importar.py](../importar.py).

## 2. Como uma URL chega à função certa

Experimente esta consulta com o servidor ativo:

```http
GET /api/v1/transacoes?bairro=BURITIS&ano=2025&size=1
```

O método é `GET`, o caminho é `/api/v1/transacoes` e os pares depois de `?` são parâmetros de consulta. O caractere `&` separa os pares. Aqui a busca inclui todos os tipos e ocupações do bairro.

Em `main.py`, a configuração pode ser lida assim, com o corpo da função omitido:

```python
app = FastAPI(title="ITBI Belo Horizonte")
router = APIRouter(prefix="/api/v1/transacoes", tags=["Transações"])

@router.get("")
def listar(db: Banco, f: Annotated[Filtros, Query()]) -> Pagina:
    ...

app.include_router(router)
```

O decorador `@router.get("")` registra a função `listar` no próprio prefixo. O método `include_router` incorpora as rotas à aplicação. A tag agrupa as operações no Swagger.

Compare as duas formas de receber um ID:

| URL | Origem do ID | Função |
|---|---|---|
| `/api/v1/transacoes/1` | Parte variável do caminho `/{id}`, indicada por `Path()` | `detalhar` |
| `/api/v1/transacoes/similares?id=1` | Parâmetro de consulta do modelo `Similares` | `similares` |

A ordem importa. O projeto registra `/historico` e `/similares` antes de `/{id}`. Assim, o roteador encontra os caminhos fixos antes de tentar interpretar a última parte como um ID.

## 3. Como os filtros viram dados Python

Em `Annotated[Filtros, Query()]`, o tipo `Filtros` define os campos esperados e `Query()` informa ao FastAPI onde obtê-los. O Pydantic converte os textos da URL para os tipos declarados e aplica as regras do modelo.

Na consulta acima, `f.ano` vira o inteiro `2025`, `f.size` vira `1` e `f.page` recebe o padrão `1`. Os filtros opcionais omitidos ficam com `None`.

```python
class Paginacao(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    page: int = Field(1, ge=1, le=10**8)
    size: int = Field(20, ge=1, le=100)
```

- `ge` define o mínimo inclusivo e `le` define o máximo inclusivo.
- `extra="forbid"` rejeita parâmetros desconhecidos. Por exemplo, `bairo` em vez de `bairro` gera um erro.
- `Filtros` herda a paginação. Seu método `intervalos`, marcado com `@model_validator(mode="after")`, compara os campos após a conversão. Isso permite detectar `area_min=90&area_max=60`.

Uma entrada inválida gera HTTP 422 antes da execução de `listar`. Para observar o erro, abra [uma consulta com size=101](http://127.0.0.1:8000/api/v1/transacoes?size=101) e procure `loc` e `msg` em `detail`.

## 4. De onde vem a conexão com o banco

O parâmetro `db` é uma dependência. O cliente não precisa enviá-lo.

```python
Banco = Annotated[sqlite3.Connection, Depends(conectar)]
```

O FastAPI chama `conectar`, que verifica se o arquivo existe e abre uma conexão em modo de leitura. O comando `yield db` entrega essa conexão para a rota. Quando a execução da dependência termina, o bloco `with closing(...)` fecha a conexão. Se o arquivo estiver ausente, a dependência lança `HTTPException` com código 503.

As funções das rotas usam `def` porque o driver `sqlite3` faz operações síncronas. O FastAPI executa essas funções em threads de trabalho. Trocar a assinatura para `async def` por si só deixaria as chamadas bloqueantes do SQLite dentro do loop de eventos.

## 5. Como a busca é executada

A função `listar` constrói uma lista de condições e outra de valores. A função `pagina` executa duas consultas. Para o exemplo inicial, o SQL equivale a:

```sql
SELECT count(*) FROM transacoes
WHERE bairro = ? AND data >= ? AND data <= ?;

SELECT * FROM transacoes
WHERE bairro = ? AND data >= ? AND data <= ?
ORDER BY data DESC, id DESC LIMIT ? OFFSET ?;
```

O driver recebe os valores separadamente. Na segunda consulta são `BURITIS`, `2025-01-01`, `2025-12-31`, `1` e `0`. Os marcadores `?` mantêm os valores do usuário separados das instruções SQL.

O primeiro resultado alimenta `total`. O segundo contém somente os itens da página. O deslocamento é `(page - 1) * size`. Com 20 itens por página, a segunda página pula os primeiros 20 registros.

## 6. Como os resultados viram JSON

A função `resposta` converte cada linha em um objeto `Transacao`. Por exemplo, o inteiro `123456` armazenado em centavos vira o decimal `1234.56` em reais e é enviado como a string JSON `"1234.56"`. Campos internos como `chave` ficam fora do modelo público.

A anotação de retorno `-> Pagina` informa ao FastAPI o formato esperado. O modelo inclui `total`, `page`, `size` e `items`. O detalhe usa `-> Transacao` e devolve apenas um objeto. Uma lista sem correspondências retorna 200 com lista vazia. Na busca por ID, a função `buscar` lança HTTP 404 se o registro estiver ausente.

## 7. Como explorar e testar

O FastAPI usa os modelos, as assinaturas das funções e os decoradores para gerar o contrato [OpenAPI](http://127.0.0.1:8000/openapi.json). O [Swagger UI](http://127.0.0.1:8000/docs) lê esse contrato e permite executar consultas reais.

Para reproduzir o resultado do README, acrescente `tipo=AP` e `ocupacao=RESIDENCIAL` à busca inicial. Observe como `total` muda. Em seguida, altere apenas `size` de 1 para 5. O total deve permanecer em 917 na base de referência, enquanto a quantidade de objetos em `items` passa para cinco.

Em [test_api.py](../test_api.py), o HTTPX usa `ASGITransport(app=app)` para enviar requisições diretamente à aplicação em memória. Assim os testes exercitam roteamento, validação, consultas SQLite e serialização sem ocupar uma porta. Para executá-los na raiz do repositório:

```bash
.venv/bin/python -m unittest -v
```
