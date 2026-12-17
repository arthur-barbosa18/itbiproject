# API local de ITBI de Belo Horizonte

Consulte transações do ITBI por bairro, endereço, período, área e valor declarado. O FastAPI lê um banco SQLite criado a partir do CSV consolidado. A importação é uma etapa separada e só precisa ser repetida quando a base mudar.

[Como o FastAPI funciona neste projeto](docs/fastapi.md) · [Instalação do zero](#instalação-do-zero) · [Consultas](#consultas) · [Testes](#testes)

## Início rápido no computador do Arthur

O ambiente `.venv` e o arquivo `itbi.sqlite` já estão preparados neste diretório. No terminal, execute:

```bash
cd /home/arthur/Documentos/projeto_itbi/itbiproject
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

1. Deixe o terminal aberto e acesse [Swagger UI](http://127.0.0.1:8000/docs).
2. Expanda **GET /api/v1/transacoes** e clique em **Try it out**.
3. Preencha `bairro` com `BURITIS`, `tipo` com `AP`, `ocupacao` com `RESIDENCIAL`, `ano` com `2025` e `size` com `1`.
4. Clique em **Execute**. Na base atual, o código esperado é **200** e o campo `total` vale **917**.
5. Para parar, pressione **Ctrl+C** no terminal do servidor. Para iniciar novamente, repita os dois comandos acima.

Também é possível [abrir essa consulta no navegador](http://127.0.0.1:8000/api/v1/transacoes?bairro=BURITIS&tipo=AP&ocupacao=RESIDENCIAL&ano=2025&size=1). A raiz `/` retorna 404. A documentação está em [ReDoc](http://127.0.0.1:8000/redoc) e o contrato em [OpenAPI JSON](http://127.0.0.1:8000/openapi.json).

**Uso local** — A API é somente leitura, sem autenticação, e retorna endereços completos. Mantenha o servidor em `127.0.0.1`. URLs de histórico podem ficar registradas no navegador e nos logs.

## Instalação do zero

Para um novo clone, use Python 3.10 ou superior com `venv` e `pip`. Execute na raiz do repositório. Os exemplos usam Linux e Bash ou Zsh.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

O caminho explícito para o Python do ambiente dispensa ativação. Neste computador, o ambiente existente foi preparado sem pip. Para iniciar a API, basta usar o início rápido.

### Importar ou atualizar o banco

O CSV, o SQLite e o ambiente virtual estão no `.gitignore`. Em outro computador, forneça o caminho do seu CSV. Com o servidor parado, rode:

```bash
CSV="/home/arthur/Documentos/itbi_v2/resultado_final_consolidado_2026-10-07_20-12-31.csv"
.venv/bin/python importar.py "$CSV"
```

O arquivo de referência gerou **514.440 registros**. Após a importação, execute o comando do Uvicorn do início rápido.

- O importador espera UTF-8 com ou sem BOM, delimitador `;` e as 16 colunas na ordem exata de `CABECALHO` em [importar.py](importar.py).
- Cada linha gera uma transação. O importador cria um banco temporário com índices e substitui `itbi.sqlite` após concluir. A carga é integral, sem deduplicação ou acréscimo ao banco anterior.
- O ID segue a ordem de importação. Se a ordem mudar, consulte os IDs novamente. Uma transação identifica um registro da base e não representa um identificador permanente de imóvel.
- Datas de quitação passam de `DD/MM/AAAA` para `AAAA-MM-DD`. Valores monetários ficam em centavos no banco. O importador usa a segunda coluna de ano de construção ou zona quando a primeira está vazia. Ano zero vira `null`.

## Consultas

Abra outro terminal com o servidor em execução. Defina a variável uma vez por terminal.

```bash
API='http://127.0.0.1:8000/api/v1/transacoes'

# Listagem com filtros
curl -sS "$API?bairro=BURITIS&tipo=AP&ocupacao=RESIDENCIAL&ano=2025&size=1"

# Detalhe de uma transação
curl -sS "$API/1"

# Mesmo bairro, tipo e ocupação, com área até 20% acima ou abaixo
curl -sS "$API/similares?id=1&tolerancia=20"

# Histórico pelo endereço completo retornado pelo detalhe
curl -sS -G "$API/historico" --data-urlencode 'endereco=AVE AFONSO PENA 3924 - GARAGE 60 - CRUZEIRO - 30130-009 - BELO HORIZONTE - MG'
```

Todas as rotas usam GET. Listagem, similares e histórico aceitam `page` (1 a 100.000.000, padrão 1) e `size` (1 a 100, padrão 20). A ordenação é por quitação mais recente e depois por ID decrescente. Uma página sem resultados retorna 200 com `items: []`.

### Filtros de GET /api/v1/transacoes

Todos opcionais e combinados por **E**. Os limites são inclusivos. Textos aceitam de 1 a 300 caracteres e a busca ignora maiúsculas, acentos e espaços repetidos.

| Parâmetro | Critério | Exemplo |
|---|---|---|
| `bairro` | Nome exato | `BURITIS` |
| `endereco` | Trecho do endereço | `AFONSO PENA` |
| `tipo` | Tipo construtivo preponderante | `AP` |
| `ocupacao` | Descrição da ocupação | `NAO RESIDENCIAL` |
| `padrao` | Padrão de acabamento | `P3` |
| `zona` | Zona de uso | `ZAP` |
| `ano_construcao` | Ano da construção | `1999` |
| `ano` | Ano da quitação | `2025` |
| `data_inicio`, `data_fim` | Período de quitação | `2025-01-01` a `2025-12-31` |
| `area_min`, `area_max` | Área construída adquirida em m², a partir de zero | `60` a `90.5` |
| `valor_min`, `valor_max` | Valor declarado em reais, a partir de zero, até duas casas decimais | `250000` a `500000.50` |

### Regras das demais rotas

- **GET /api/v1/transacoes/{id}** recebe um ID inteiro positivo no caminho e retorna um objeto individual.
- **GET /api/v1/transacoes/historico** exige `endereco` completo, incluindo complemento. Variações de abreviação ou pontuação podem separar registros do mesmo imóvel.
- **GET /api/v1/transacoes/similares** exige `id` na consulta. A `tolerancia` é um percentual inteiro de 0 a 100, padrão 20. Para 50 m², o padrão inclui de 40 a 60 m². Exclui a própria transação e áreas ausentes ou não positivas. Não restringe o período nem estima preço.

### Resposta da listagem

O campo `total` conta todos os registros filtrados antes da paginação. Exemplo da consulta de Buritis com endereço abreviado para a documentação:

```json
{
  "total": 917,
  "page": 1,
  "size": 1,
  "items": [
    {
      "id": 495045,
      "endereco": "RUA PROFESSORA BARTIRA MOURAO ...",
      "bairro": "BURITIS",
      "ano_construcao": 1999,
      "area": 57.61,
      "padrao": "P3",
      "tipo": "AP",
      "ocupacao": "RESIDENCIAL",
      "valor_declarado": "350000.00",
      "valor_base_calculo": "350000.00",
      "zona": "ZAP",
      "data_quitacao": "2025-12-30"
    }
  ]
}
```

Os valores monetários são strings decimais em reais. A base de cálculo é um campo distinto do valor declarado. Ano de construção, área e valores monetários podem ser `null`.

## Testes

```bash
.venv/bin/python -m unittest -v
```

[test_api.py](test_api.py) cria um CSV e um SQLite temporários e faz requisições à aplicação com HTTPX. Os quatro testes cobrem filtros, paginação, detalhe, histórico, similares e erros. Eles dispensam servidor ativo e banco real.

## Solução de problemas

| Sintoma | Ação |
|---|---|
| `ensurepip is not available` ao criar o ambiente | No Ubuntu, instale `sudo apt install python3-venv` ou o pacote correspondente à versão, como `python3.10-venv`, e repita a instalação do zero. |
| `No module named uvicorn` | Confira se está na raiz do projeto e usando `.venv/bin/python`. Em ambiente novo, instale as dependências. |
| `Address already in use` | Verifique se a API já está em execução ou use `--port 8001` e ajuste as URLs. |
| `Cabeçalho incompatível` | Compare a primeira linha do CSV com `CABECALHO` em `importar.py`. |
| HTTP 503 | Importe o CSV para criar o banco ao lado de `main.py`. |
| HTTP 404 | Verifique a rota e se o ID existe na carga atual. |
| HTTP 422 | Leia `detail` no JSON. Confira parâmetros desconhecidos, campos obrigatórios, intervalos e área positiva da referência em similares. |
