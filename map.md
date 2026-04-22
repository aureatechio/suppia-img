# Mapeamento da tabela `catalog_products`

Relatório gerado via MCP Supabase em 2026-04-20, diretamente contra o banco do projeto `zmvgnrtatqjiwfduucbc`.

---

## 1. Divergências críticas em relação ao PRD

Três pontos do PRD precisam ser corrigidos **antes** de prosseguir:

| PRD diz | Realidade do banco | Impacto |
|---|---|---|
| Schema `publi.catalog_products` | Schema correto é `public.catalog_products` | Bloqueia qualquer SQL que referencie `publi.` |
| "mais de 4.000 imagens" | **533 linhas** no total | Estimativas de tempo e custo estavam ~8x superdimensionadas |
| Imagens "armazenadas na tabela" | Imagens são **URLs HTTP** para buckets externos; a tabela só guarda o link em `image_url` (text) | Pipeline precisa baixar, processar e re-upar — não é leitura/escrita de `bytea` |

---

## 2. Localização e identidade

- **Schema:** `public`
- **Tabela:** `catalog_products`
- **Projeto Supabase:** `zmvgnrtatqjiwfduucbc`
- **Primary key:** `id uuid DEFAULT gen_random_uuid()`
- **Unique:** `external_id uuid`
- **Foreign key:** `category_id → public.catalog_categories(id)`

---

## 3. Colunas (28 no total)

| # | Coluna | Tipo | Nullable | Default | Uso relevante à automação |
|---|---|---|---|---|---|
| 1 | `id` | uuid | NO | `gen_random_uuid()` | Chave primária — use para identificar a imagem processada |
| 2 | `category_id` | uuid | YES | — | FK para `catalog_categories` |
| 3 | `name` | text | NO | — | Nome do produto (ex: "OMO MULTIACAO") |
| 4 | **`image_url`** | text | YES | — | **URL da imagem original. É o campo central da automação.** |
| 5 | `price_text` | text | YES | — | |
| 6 | `description` | text | YES | — | |
| 7 | `display_order` | integer | NO | `0` | |
| 8 | `is_active` | boolean | NO | `true` | Usar como filtro: processar apenas ativos |
| 9 | `created_at` | timestamptz | NO | `now()` | |
| 10 | `external_id` | uuid | YES | — | |
| 11 | `sku` | text | YES | — | Candidato natural para nomear o arquivo final |
| 12 | `brand` | text | YES | — | |
| 13 | `packaging` | text | YES | — | |
| 14 | `audio_url` | text | YES | — | |
| 15 | `audio_price_url` | text | YES | — | |
| 16 | `audio_resume_url` | text | YES | — | |
| 17 | `pricing_label` | text | YES | `'POR APENAS'` | |
| 18 | `segment` | text | YES | `'Supermercado'` | |
| 19 | `subcategory` | text | YES | — | |
| 20 | `normalized_name` | text | YES | — | Alternativa a `sku` para nome de arquivo quando sku é nulo |
| 21 | `barcode` | text | YES | — | |
| 22 | `product_type` | text | YES | — | |
| 23 | `unit_size` | text | YES | — | |
| 24 | `main_product` | text | YES | — | |
| 25 | `resonanz_short` | text | YES | — | |
| 26 | `resonanz_long` | text | YES | — | |
| 27 | `is_featured` | boolean | NO | `false` | |
| 28 | **`image_orientation`** | text | YES | — | **Já existe! Destino da classificação H/V.** |

---

## 4. Constraint decisiva: `image_orientation`

```sql
CHECK (image_orientation = ANY (ARRAY['v'::text, 'h'::text]))
```

**Implicações para o PRD:**

- Os únicos valores aceitos são **`'v'`** ou **`'h'`** (letras minúsculas).
- Não há uma terceira categoria "quadrada" nesse modelo — a automação precisa classificar em H ou V sem exceção.
- Se o PRD mantiver o sufixo `_H` / `_V` no nome do arquivo (maiúsculas), o pipeline precisa converter para minúsculas ao gravar em `image_orientation`.
- Valores atualmente preenchidos: **2 linhas** (1 `h`, 1 `v`) — **531 linhas (99,6%) estão nulas** e precisam ser processadas.

---

## 5. Índices existentes

```
catalog_products_pkey                  UNIQUE (id)
catalog_products_external_id_unique    UNIQUE (external_id)
idx_catalog_products_category          (category_id, is_active)
idx_catalog_products_sku               (sku) WHERE sku IS NOT NULL
```

**Observação:** não há índice em `image_orientation` nem em `image_url`. Para consultas do tipo "quais faltam processar", um filtro `WHERE image_orientation IS NULL` vai sempre fazer seq scan. Em 533 linhas isso é irrelevante, mas documentar o dado.

---

## 6. Onde as imagens realmente estão

Total de 533 URLs, distribuídas em **4 hosts distintos**:

| Host | Linhas | % | Observação |
|---|---:|---:|---|
| `zemglmsosdrdkenazqrw.supabase.co` | 484 | 90.8% | **Projeto Supabase externo** (bucket `imgprodutos`). Não é o projeto atual. |
| `images.unsplash.com` | 32 | 6.0% | Imagens de stock — não são fotos reais do produto |
| `storage.aureatech.io` | 14 | 2.6% | Storage próprio |
| `zmvgnrtatqjiwfduucbc.supabase.co` | 3 | 0.6% | Projeto atual, bucket `celebridades` |

Padrão comum das URLs do projeto externo:

```
https://zemglmsosdrdkenazqrw.supabase.co/storage/v1/object/public/imgprodutos/<sku>.png
```

**Formato:** 100% dos arquivos são `.png`. Nenhum `.jpg` / `.webp`.

### Pontos de atenção

1. **Não há acesso direto ao bucket de origem** — o projeto atual não contém o bucket `imgprodutos`. Buckets existentes neste projeto: `campaign-assets`, `celebridades`, `contract-templates`, `contratos-assinados`, `rendered-media`, `template-assets`.
2. **Fotos de stock (Unsplash) não devem passar pelo processamento** — não são produtos reais; devem ser excluídas ou tratadas como caso especial.
3. **Pipeline precisa baixar via HTTP** — não dá para ler do filesystem local nem do bucket interno na maioria dos casos.

---

## 7. Segurança (RLS)

- **RLS habilitado:** sim (`relrowsecurity = true`)
- **Force RLS:** não (superusuários / service role continuam bypassando)
- **Policies ativas:**

  ```sql
  CREATE POLICY catalog_products_select_authenticated
    ON public.catalog_products FOR SELECT TO authenticated
    USING (is_active = true);
  ```

**Implicações:**

- Existe apenas policy de `SELECT`. Não há policy de `UPDATE` para usuários autenticados.
- A automação **precisa rodar com `service_role`** (server-side key) para conseguir escrever `image_orientation` e `image_url` atualizados.
- **Nunca usar a `anon key` ou a chave pública** no script — as escritas seriam negadas silenciosamente.

---

## 8. Estado atual vs. estado-alvo

| Métrica | Valor atual | Alvo |
|---:|---:|---:|
| Total de linhas | 533 | 533 |
| Com `image_url` não-nula | 533 (100%) | 533 |
| Com `image_orientation` preenchida | 2 (0.4%) | 533 (100%) |
| `is_active = true` | 533 (100%) | — |
| Imagens em host "seguro" para processar | ~501 | 533 |
| Imagens Unsplash (pular ou tratar à parte) | 32 | 0 |

---

## 9. Impacto direto nas questões do PRD

Estas respostas agora podem ser preenchidas no `prd.md` com base em fatos:

- **A1 (onde as imagens estão):** URLs HTTP externas, majoritariamente em um projeto Supabase *distinto* do projeto principal.
- **A2 (coluna-referência):** `image_url` (text, nullable, sempre preenchida hoje).
- **A3 (formatos heterogêneos):** Homogêneo — 100% `.png`.
- **D5 (o que atualizar no banco):** `image_orientation` (`'h'` ou `'v'`) é obrigatório; `image_url` opcional se o pipeline mover a imagem para um bucket próprio.
- **Escopo real:** 533 linhas, não 4.000. Provável confusão com total de produtos em outra tabela/período, ou expectativa futura.
- **Subset especial:** 32 URLs Unsplash precisam de decisão explícita (pular, marcar como `invalid`, substituir?).

---

## 10. Consultas úteis para o pipeline

**Listar o que falta processar (excluindo Unsplash):**

```sql
SELECT id, sku, name, image_url
FROM public.catalog_products
WHERE image_orientation IS NULL
  AND image_url IS NOT NULL
  AND image_url NOT LIKE '%images.unsplash.com%'
  AND is_active = true
ORDER BY created_at;
```

**Atualizar após processamento:**

```sql
UPDATE public.catalog_products
SET image_orientation = $1,   -- 'h' ou 'v'
    image_url = $2            -- nova URL se reuploadou
WHERE id = $3;
```

**Contar progresso:**

```sql
SELECT
  COUNT(*) FILTER (WHERE image_orientation IS NOT NULL) AS processed,
  COUNT(*) FILTER (WHERE image_orientation IS NULL)      AS pending,
  COUNT(*)                                                AS total
FROM public.catalog_products
WHERE image_url NOT LIKE '%images.unsplash.com%';
```
