# automaca-imagens-supia

Pipeline em Python para tratamento em lote das imagens de catálogo referenciadas em `public.catalog_products` (Supabase). Para cada produto pendente o pipeline baixa a imagem original, remove o fundo, classifica orientação (horizontal/vertical), compõe um canvas quadrado centralizado com fundo transparente, faz upload para o Supabase Storage e atualiza a linha com a URL tratada.

## Como funciona

```
image_url ─▶ download ─▶ remove_background (rembg/U²-Net) ─▶ bbox
        ─▶ classify_orientation (H|V) ─▶ compose_canvas (800x800, transparente)
        ─▶ upload ao bucket ─▶ UPDATE catalog_products (image_url_tratada, image_orientation)
```

Parâmetros configuráveis por `.env.local`: tamanho do canvas, padding interno e tolerância da classificação H/V.

## Requisitos

- Python 3.10+
- Credenciais de um projeto Supabase com a tabela `catalog_products` e um bucket público de destino
- ~90 MB de espaço em `~/.u2net/` para o modelo do rembg (baixado automaticamente na primeira execução)

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env.local
# edite .env.local com SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, BUCKET_NAME
```

Variáveis disponíveis:

| Variável | Obrigatória | Default | Descrição |
|---|---|---|---|
| `SUPABASE_URL` | sim | — | URL do projeto Supabase |
| `SUPABASE_SERVICE_ROLE_KEY` | sim | — | Service role key (bypassa RLS) |
| `BUCKET_NAME` | sim | — | Bucket de destino para os PNGs tratados |
| `CANVAS_SIZE` | não | `800` | Lado do canvas final em px |
| `CANVAS_PADDING` | não | `80` | Padding interno em px |
| `ORIENTATION_TOLERANCE` | não | `0.05` | Viés para classificar como `V` em proporções próximas de 1:1 |

> [!WARNING]
> `SUPABASE_SERVICE_ROLE_KEY` ignora Row Level Security. Use exclusivamente em ambiente de backend — nunca em cliente.

## Uso

```bash
# processa todas as linhas pendentes
python run.py

# limita a N linhas (útil para validação do primeiro lote)
python run.py --limit 10
```

Uma linha é considerada *pendente* quando `image_url` **não** é um placeholder do Unsplash **e** `image_url_tratada` **ou** `image_orientation` está nulo. Reexecuções são idempotentes — linhas já processadas caem fora do filtro.

### Smoke-tests por módulo

Cada módulo tem um `__main__` para validação isolada:

```bash
python config.py                                       # imprime config carregada
python supabase_client.py                              # valida conectividade com o bucket
python pipeline.py <image_url> [out.png]               # roda só a transformação, salva local
python persistence.py <image_url> <product_id> [sku]   # transforma + upload + update
```

## Estrutura

| Arquivo | Responsabilidade |
|---|---|
| [`run.py`](run.py) | Orquestrador: busca pendentes, itera, imprime falhas |
| [`config.py`](config.py) | Carrega `.env.local` e valida invariantes em uma `Config` imutável |
| [`supabase_client.py`](supabase_client.py) | Singleton (`lru_cache`) do cliente Supabase |
| [`pipeline.py`](pipeline.py) | Transformação pura: download → rembg → bbox → classify → canvas → PNG |
| [`persistence.py`](persistence.py) | Nomeia, faz upload (`upsert=true`) e atualiza a linha |

O nome do arquivo no storage segue o padrão `{sku|product_id}_{H|V}.png`, sanitizado para `[A-Za-z0-9_-]`.

## Validação visual

Não há suíte de testes automatizados. O critério de aceite do MVP é revisão visual do primeiro lote com `--limit 10` — ver [`REVIEW_CHECKLIST.md`](REVIEW_CHECKLIST.md) para o checklist e a query de inspeção no Supabase Studio.

## Tratamento de erros

Falhas são isoladas por linha: o loop não aborta. Cada falha é impressa no formato:

```
[FAIL] 2026-04-22T10:15:03 product_id=<uuid> reason=<msg> type=<ExceptionClass>
```

Não há retry automático nem dead-letter — rode novamente e as linhas que falharam continuam pendentes.
