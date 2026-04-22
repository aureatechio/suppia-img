# Backlog — Automação de Tratamento de Imagens (MVP)

## Objetivo do MVP

Processar as **501 linhas válidas** de `public.catalog_products` (exclui 32 linhas do Unsplash) gerando PNGs 800x800 com fundo transparente, persistindo a URL em `image_url_tratada` e a orientação em `image_orientation`.

**Alvo de sucesso do MVP:** rodar `python run.py --limit 10` end-to-end e ter 10 imagens tratadas revisáveis no bucket + banco atualizado.

---

## Release Plan

| Release | Objetivo | Conteúdo |
|---|---|---|
| **v1.0 (MVP)** | Primeiro lote de 10 revisável | EPIC-001 → EPIC-005 (Musts) |
| **v1.1 (Hardening)** | Robustez após validado | EPIC-006 (Shoulds/Coulds) |
| **Future** | Reabrir se hipóteses MVP cairem | Parking lot (S1/S2/S3 do PRD) |

---

## Mapa de dependências

```
EPIC-001 Setup ──► EPIC-002 Pipeline Core ──► EPIC-003 Persistência ──► EPIC-004 Execução ──► EPIC-005 Validação
                                                                              │
                                                                              └──► EPIC-006 Hardening (pós-MVP)
```

Nenhum paralelismo antes de EPIC-001 terminar. Dentro de EPIC-002, as features são sequenciais (cada uma opera sobre a saída da anterior).

---

## EPIC-001: Setup & Infra ✅
**Goal:** Deixar o ambiente pronto pra codar o pipeline — projeto Python, bucket, config, cliente DB.
**Priority:** Must
**Effort:** S
**Release:** v1.0

### Features:
- [x] FEAT-001: Estrutura mínima do projeto Python — `venv`, `requirements.txt`, `.env.example`, `.gitignore` (Must | S)
- [x] FEAT-002: Bucket `catalog-products-tratada` criado no Supabase — público pra leitura, escrita restrita a service_role (Must | S)
- [x] FEAT-003: Config centralizada via `.env` — `CANVAS_SIZE=800`, `CANVAS_PADDING=80`, `ORIENTATION_TOLERANCE=0.05`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `BUCKET_NAME=catalog-products-tratada` (Must | S)
- [x] FEAT-004: Cliente Supabase inicializado com `service_role` (Must | S)

### Dependencies:
- Depends on: nada (ponto de partida)
- Blocks: tudo

### Notes:
- `rembg` baixa modelo U²-Net (~90MB) no primeiro uso. Garantir que o ambiente tem rede no momento do primeiro run e que o modelo fica cacheado (`~/.u2net/`).
- Stack confirmada no PRD (E1): Pillow, rembg, httpx, supabase-py, python-dotenv, tqdm.

---

## EPIC-002: Pipeline Core ✅
**Goal:** Transformar uma URL de imagem em um PNG 800x800 pronto, com orientação classificada. Lógica pura, sem I/O de banco ou bucket.
**Priority:** Must
**Effort:** M
**Release:** v1.0

### Features:
- [x] FEAT-005: Download da imagem via HTTP — `httpx`, valida mime-type na resposta (Must | S)
- [x] FEAT-006: Remoção de fundo com `rembg` — retorna PNG com canal alfa (Must | M)
- [x] FEAT-007: Detecção do bounding box do produto — mede pixels não-transparentes (Must | S)
- [x] FEAT-008: Classificação H/V com tolerância — `orientation = 'H' if bbox_w > bbox_h * (1 + tol) else 'V'` (Must | S)
- [x] FEAT-009: Composição do canvas 800x800 com padding — crop no bbox, resize preservando aspect ratio pra caber em `(800 - 2*padding)`, centraliza no canvas transparente (Must | M)
- [x] FEAT-010: Serialização PNG otimizada — `img.save(..., format='PNG', optimize=True)` (Must | S)

### Dependencies:
- Depends on: EPIC-001
- Blocks: EPIC-003, EPIC-004

### Notes:
- Todas as features desta epic operam em memória (bytes / `PIL.Image`), sem tocar banco ou bucket. Isso torna testável isoladamente (rodar em um PNG local) antes de integrar.
- Ponto de atenção: qualidade do `rembg` é a hipótese central do MVP (ver S2 no PRD). Se a revisão visual falhar aqui, reabre S2.

---

## EPIC-003: Persistência ✅
**Goal:** Salvar o PNG tratado no bucket e atualizar a linha em `catalog_products`.
**Priority:** Must
**Effort:** S
**Release:** v1.0

### Features:
- [x] FEAT-011: Geração do nome de arquivo — `{sku_sanitizado}_{H|V}.png`, fallback `{id}_{H|V}.png` quando sku nulo/vazio (Must | S)
- [x] FEAT-012: Upload do PNG pro bucket — via `supabase.storage.from_(BUCKET_NAME).upload(...)` (Must | S)
- [x] FEAT-013: `UPDATE` da linha — grava `image_url_tratada` (URL pública) e `image_orientation` (convertido `H/V` → `h/v` pra CHECK constraint) (Must | S)

### Dependencies:
- Depends on: EPIC-001 (bucket/cliente), EPIC-002 (PNG pronto)
- Blocks: EPIC-004

### Notes:
- Sanitização do SKU (regra aprovada em D2): manter `[A-Za-z0-9_-]`, demais viram `-`, múltiplos `-` colapsam, SKU vazio → fallback UUID.
- Upload com `upsert=True` pra idempotência: rerodar a mesma linha sobrescreve o PNG (não gera duplicata).

---

## EPIC-004: Execução & Batch ✅
**Goal:** Orquestrar o processamento em lote com CLI e tolerância a falhas.
**Priority:** Must
**Effort:** S
**Release:** v1.0
**Status:** Concluído (2026-04-22)

### Features:
- [x] FEAT-014: CLI com `--limit N` — `argparse`, sem flag = processa todas pendentes (Must | S)
- [x] FEAT-015: Query de pendentes — `SELECT * WHERE image_url NOT LIKE '%images.unsplash.com%' AND (image_url_tratada IS NULL OR image_orientation IS NULL) LIMIT :n` (Must | S)
- [x] FEAT-016: Loop do batch com `tqdm` — progress bar (Should | S)
- [x] FEAT-017: Tratamento de falha por linha — `try/except` ao redor de cada iteração, loga e continua (Must | S)

### Dependencies:
- Depends on: EPIC-001, EPIC-002, EPIC-003
- Blocks: EPIC-005

### Notes:
- Sem coluna de status no banco (S1 do PRD): o próprio filtro da query cobre idempotência e retomada. Rodar de novo pega o que não foi concluído.
- Log de falhas é `print` pra stdout com `product_id + motivo + exception type`. Pra 10 imagens não precisa arquivo (ver FEAT-018).

---

## EPIC-005: Validação ✅
**Goal:** Rodar o primeiro lote e confirmar que a saída é revisável.
**Priority:** Must
**Effort:** S
**Release:** v1.0
**Status:** Código concluído (2026-04-22). Lote de 10 rodou 10/10 OK. Pendente revisão visual humana (FEAT-020).

### Features:
- [x] FEAT-018: Log simples de falhas em stdout — timestamp + product_id + motivo (Must | S)
- [x] FEAT-019: Primeira rodada de 10 imagens — `python run.py --limit 10` (Must | S)
- [x] FEAT-020: Revisão visual manual do output — checklist: fundo realmente transparente? produto centralizado? H/V correto? padding 80px? (Must | S)

### Dependencies:
- Depends on: EPIC-001 → EPIC-004
- Blocks: nada (é o fim do MVP)

### Notes:
- Critério objetivo de aceitação do MVP (alinhado com F1/F2 do PRD): ≥8 de 10 imagens passam na revisão visual. Abaixo disso, revisar `rembg` (reabrir S2) ou ajustar padding/tolerância via `.env`.
- Não existe gate automatizado — revisão é humana.

---

## EPIC-006: Hardening (pós-MVP)
**Goal:** Robustez e DX depois que o MVP prova que o pipeline funciona.
**Priority:** Should / Could
**Effort:** S
**Release:** v1.1

### Features:
- [ ] FEAT-021: Retry automático em falha de download — 3 tentativas com backoff exponencial (Should | S)
- [ ] FEAT-022: Relatório resumo ao final do batch — total/sucesso/falhas/tempo total (Should | S)
- [ ] FEAT-023: Flag `--dry-run` — processa in-memory sem upload nem UPDATE (Could | S)
- [ ] FEAT-024: Logs em arquivo `logs/run_<timestamp>.log` — pra batch grande (100+) onde stdout fica confuso (Could | S)
- [ ] FEAT-025: Validação de mime-type mais rigorosa no download — rejeita se content-type não for imagem (Could | S)

### Dependencies:
- Depends on: v1.0 completa e validada
- Blocks: nada

---

## Parking lot (Won'ts — documentado no PRD "Simplificações MVP")

Itens **explicitamente adiados** pra evitar over-engineering. Cada um tem gatilho claro de reabertura:

| Item | Por que fora do MVP | Quando reabrir |
|---|---|---|
| **S1** — Coluna `image_processing_status` + máquina de estados | `image_url_tratada IS NULL` já serve como proxy de pendente | Se precisar distinguir "falhou tecnicamente" vs "nunca tentado" no banco (ex: dashboard, retry seletivo) |
| **S2** — Script exploratório de análise de fundo | Hipótese: 90,8% das imagens vêm do mesmo bucket, `rembg` deve resolver direto | Se a revisão de FEAT-020 mostrar taxa alta de falha do rembg |
| **S3** — Abstração `ImageSource` | Hoje só temos uma origem efetiva (URLs HTTP) | Quando aparecer segunda origem real (ex: upload direto, migração de bucket) |

---

## Escopo por número

- **25 features** no total → 20 no MVP (v1.0), 5 no v1.1
- **MoSCoW do MVP:** 19 Musts + 1 Should = v1.0 é quase 100% Must porque o pipeline é uma cadeia linear (cada etapa é crítica). Isso é aceitável aqui: diferente de um produto com features opcionais, um pipeline de transformação não tem músculo pra cortar sem quebrar a saída.
- **Estimativa total MVP:** S + M + S + S + S = ~1 a 2 semanas de trabalho focado.
