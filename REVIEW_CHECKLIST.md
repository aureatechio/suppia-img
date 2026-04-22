# Revisão Visual — Primeiro Lote MVP (FEAT-020)

**Comando:** `python run.py --limit 10`
**Bucket:** `catalog-products-tratada` (Supabase Studio → Storage)
**Critério de aceite MVP:** ≥ 8/10 aprovadas.

## Query pra listar o lote

```sql
SELECT id, sku, image_orientation, image_url_tratada
FROM catalog_products
WHERE image_url_tratada IS NOT NULL
ORDER BY updated_at DESC
LIMIT 10;
```

## Checklist por imagem

Para cada uma das 10 imagens, verificar:

- [ ] Fundo 100% transparente (sem halo branco/cinza ao redor do produto)
- [ ] Produto centralizado no canvas
- [ ] Orientação `h`/`v` confere com a proporção real do produto
- [ ] Padding ≥ 80px em todas as bordas (produto não encosta nas laterais)
- [ ] Dimensão 800×800
- [ ] Sem artefatos / recorte cortando parte do produto

## Tabela de revisão

| # | product_id | sku | orient | aprovada? | observação |
|---|------------|-----|--------|-----------|------------|
| 1 |            |     |        |           |            |
| 2 |            |     |        |           |            |
| 3 |            |     |        |           |            |
| 4 |            |     |        |           |            |
| 5 |            |     |        |           |            |
| 6 |            |     |        |           |            |
| 7 |            |     |        |           |            |
| 8 |            |     |        |           |            |
| 9 |            |     |        |           |            |
|10 |            |     |        |           |            |

## Resultado

- **Aprovadas:** __ / 10
- **Decisão:**
  - [ ] ≥ 8/10 → MVP v1.0 validado. Seguir pra EPIC-006 (Hardening).
  - [ ] < 8/10 → reabrir S2 (análise de fundo) ou ajustar `CANVAS_PADDING` / `ORIENTATION_TOLERANCE` no `.env`.
- **Notas:**
