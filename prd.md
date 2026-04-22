# AUTOMAÇÃO PARA TRATAMENTO DE IMAGENS

Precisamos tratar as imagens de catálogo de supermercado referenciadas na tabela `public.catalog_products` (533 linhas ativas no momento do mapeamento, ver `mapeamento-catalog-products.md`) da seguinte forma:

1) Definir o tamanho padrão da imagem final que será como padrão 800x800px porém esse valor deve ser configurável via .env;
2) São imagens de produtos de mercado então muitas vezes um determinado produto pode ser vertical (Como uma garrafa de refrigerante em pé por exemplo) e outros produtos horizontal (Um pacote de macarrão espaguetti por exemplo), a automação deve reconhecer esse padrão e adicionar no final do nome do arquivo underline H ou underline V para horizontal ou vertical;
3) Essa imagem do produto deve ser centralizada e redimensionada dentro do formato padrão de 800x800px ou aquele configurado em .env;
4)

---

## Questões em aberto (a decidir antes da implementação)

Abaixo as decisões pendentes, agrupadas por tema. Cada questão terá uma resposta definida antes de fechar o PRD.

### A. Entrada e origem das imagens

**A1. Onde as imagens estão fisicamente armazenadas?**
Opções: coluna `bytea` no Postgres / URL apontando para bucket (S3, Supabase Storage, GCS) / path de filesystem / base64 em coluna texto.
- Resposta: **URLs HTTP públicas** espalhadas em 4 hosts distintos:
  - `zemglmsosdrdkenazqrw.supabase.co` (bucket `imgprodutos`, projeto Supabase externo) — 484 linhas (90,8%)
  - `images.unsplash.com` (stock, não produto real) — 32 linhas (6,0%)
  - `storage.aureatech.io` — 14 linhas (2,6%)
  - `zmvgnrtatqjiwfduucbc.supabase.co` (projeto atual, bucket `celebridades`) — 3 linhas (0,6%)
- **Decisão:** a tabela de origem é um cenário de teste. A camada de **busca/leitura das imagens será um componente desacoplado** (interface tipo `ImageSource`) para permitir trocar a origem depois sem reescrever o pipeline. Para os testes agora, a implementação inicial usa as URLs disponíveis hoje no banco: baixa via HTTP e entrega o bytes ao pipeline.

**A2. Qual o nome exato da(s) coluna(s) em `public.catalog_products` que referencia(m) a imagem?**
- Resposta: **`image_url`** (`text`, nullable — porém 100% das 533 linhas estão preenchidas hoje). É a única coluna que referencia a imagem. A coluna `image_orientation` (`text`, CHECK `IN ('h','v')`) também já existe e será o destino da classificação H/V.

**A3. As imagens originais têm formatos heterogêneos (JPG, PNG, WebP misturados)?**
- Resposta: **Homogêneo — 100% `.png`** nas URLs atuais. Nenhum `.jpg`, `.jpeg` ou `.webp` detectado. O pipeline pode assumir PNG na entrada, mas deve validar mime-type no download para cobrir futuros inserts.

**A4. Como tratar as 32 linhas com imagem do Unsplash (stock, não é foto real do produto)?**
Essas URLs apontam para `images.unsplash.com` e não representam o produto verdadeiro. Opções: pular no batch inicial, marcar em campo próprio como "imagem inválida", substituir manualmente antes de rodar.
- Resposta: **Ignorar.** O pipeline filtra no SELECT (`image_url NOT LIKE '%images.unsplash.com%'`) e nem chega a baixar essas linhas.

### B. Tratamento de fundo

**B1. O fundo das imagens originais é padrão (ex: branco puro) ou varia entre produtos?**
Define se basta um threshold simples ou se precisa de remoção via ML (ex: `rembg`).
- Resposta: **Ainda não sabemos.** Será criado um **script de análise exploratória** desacoplado do pipeline de produção. Esse script baixa uma amostra das 501 imagens válidas (exclui Unsplash), inspeciona cor dominante nas bordas / uniformidade de fundo / presença de alfa, e gera um relatório. Com base nele decidimos se basta threshold (fundo branco/limpo) ou se o pipeline precisa de ML (`rembg`).

**B2. O resultado final deve ter fundo branco, fundo transparente (PNG), ou preservar o original?**
- Resposta: **PNG com fundo transparente** (canal alfa). Isso casa com D1 (PNG sem perda) e dá liberdade para a camada de apresentação colocar o fundo que quiser.

### C. Detecção de orientação (H/V)

**C1. A orientação deve ser inferida pelas dimensões da imagem original, pelo bounding box do produto (após remoção de fundo), ou por razão de aspecto com threshold?**

Detalhamento das opções:

| | Bounding box após remover fundo | Razão de aspecto com threshold |
|---|---|---|
| **Como funciona** | 1. Remove o fundo (rembg/threshold). 2. Mede o retângulo mais justo que envolve os pixels visíveis do produto. 3. Compara `bbox_width` vs `bbox_height`. | 1. Lê `width` e `height` da imagem original (PNG), sem processar pixels. 2. Se `width/height > 1 + threshold` → H; se `height/width > 1 + threshold` → V; senão, zona ambígua. |
| **Mede** | O **produto real** dentro da imagem. | A **imagem inteira**, incluindo fundo/espaço em branco. |
| **Custo** | Já estamos removendo fundo por causa de B2 — o bbox sai **grátis** no mesmo passo. | Quase zero (só lê metadados do PNG). |
| **Precisão** | Alta: reflete o formato do produto mesmo em foto com muito espaço branco. | Baixa/média: se a foto é quadrada com produto vertical ao centro (comum em catálogos), classifica errado. |
| **Pontos fracos** | Depende da remoção de fundo não falhar (ex: cortar a tampa de uma garrafa). | Falha em qualquer foto que tenha padding/fundo não-ajustado ao produto. |

**Recomendação:** **Opção 1 — bounding box após remover o fundo.**

Justificativa:
- A remoção de fundo já é parte obrigatória do pipeline (B2 = PNG transparente), então o bbox é subproduto — zero custo adicional.
- A razão de aspecto da imagem original não é confiável neste dataset: vimos URLs como `0016.png` (hambúrguer em caixa) e `OMO-MULTIACAO.png` que provavelmente têm fotos em moldura padronizada, não recortadas no produto.
- Em 99,6% das linhas `image_orientation` está nulo, então qualquer erro de classificação vai contra um baseline vazio — melhor medir o objeto real de uma vez.
- Mesmo com bbox, é útil aplicar uma **margem de tolerância** para quadrado → fallback em V (ver C2).
- Resposta: **Opção 1 (bounding box).**

**C2. Imagens aproximadamente quadradas (ratio perto de 1) são classificadas como H, V, ou categoria separada?**
- Resposta: **V** (vertical). Implementação: `orientation = 'h' if bbox_width > bbox_height * (1 + tolerancia) else 'v'`. O `tolerancia` fica configurável via `.env` (ex: `ORIENTATION_TOLERANCE=0.05`). Como a CHECK constraint da coluna aceita só `'h'`/`'v'`, não há terceira categoria no banco.

### D. Saída e persistência

**D1. Qual o formato final de saída e a qualidade/compressão desejada?**
Ex: JPEG 85%, PNG sem perda, WebP 80%.
- Resposta: **PNG sem perda** (lossless), canal alfa preservado (por causa de B2). Em Python/Pillow: `img.save(path, format='PNG', optimize=True)` — `optimize=True` só reduz tamanho sem perder qualidade.

**D2. Qual a convenção completa do nome do arquivo final?**
Ex: `{sku}_H.jpg`, `{product_id}_{slug}_V.webp`.
- Resposta: **Aprovado (não é prioridade de refinamento agora).**
  - Regra principal: `{sku}_{H|V}.png`, com `H`/`V` maiúsculos (padrão visível ao humano; ao gravar em `image_orientation` convertemos para minúsculo por causa da CHECK constraint).
  - Fallback quando `sku` é nulo ou vazio: `{id}_{H|V}.png` (UUID do produto) para garantir unicidade.
  - Sanitização do SKU: manter apenas `[A-Za-z0-9_-]`; demais caracteres viram `-`; múltiplos `-` seguidos colapsam em um. Se após sanitização o SKU ficar vazio, cai no fallback de UUID.

**D3. A imagem processada sobrescreve a original ou é salva em novo caminho/bucket?** Existe backup da original?
- Resposta: **Não sobrescreve nada.** A imagem original fica intacta (inclusive em seu bucket de origem). A imagem tratada é salva numa **nova URL** registrada em nova coluna da tabela. A coluna **`image_url_tratada text`** já foi criada via migration `add_image_url_tratada_to_catalog_products` no banco do projeto atual. **Bucket de destino: `catalog-products-tratada` (novo, a ser criado no projeto atual).** Público para leitura, escrita restrita a `service_role`.

**D4. Quanto de padding (margem) o produto deve ter dentro do canvas 800x800?**
Ex: 5% de margem em cada lado, ou produto ocupa 90% do maior lado do canvas.
- Resposta: **80px em cada lado** (≈10% do canvas 800x800). Fica configurável via `.env` (`CANVAS_PADDING=80`). Com padding 80, o produto ocupa até 640x640 dentro do canvas.

**D5. O que é atualizado na tabela `public.catalog_products` após o processamento?**
Novo caminho/URL? Flag de processado? Timestamp? Orientação detectada?
- Resposta:
  - **`image_orientation`** — obrigatório. Valores permitidos pela CHECK constraint: exatamente `'h'` ou `'v'` (minúsculas). Se o nome do arquivo usar sufixo `_H` / `_V` (maiúsculas), converter ao persistir.
  - **`image_url`** — atualizar se o pipeline mover a imagem para um novo bucket/host (ver D3). Se sobrescrever no mesmo caminho, pode ficar inalterado.
  - **Flag de processado / timestamp:** a tabela atual **não possui** colunas específicas para isso. Opções:
    1. Usar `image_orientation IS NOT NULL` como proxy de "processado" (simples, zero DDL).
    2. Adicionar `image_processed_at timestamptz` via migration (mais explícito, suporta reprocessamento).
    A decisão fica em E3 (idempotência).

### E. Execução, performance e robustez

**E1. Stack tecnológica preferida?**
Python (Pillow + rembg), Node.js (sharp), ou serviço gerenciado (Cloudinary, Photoroom, ImageKit).
- Resposta: **Python.** Stack provável: `Pillow` (redimensionamento/canvas), `rembg` (remoção de fundo com U²-Net), `httpx` ou `requests` (download das URLs), `supabase-py` (banco + Storage), `python-dotenv` (config), `tqdm` (progresso no terminal).

**E2. Isso é um batch único (rodar 1x nas 533 imagens) ou um pipeline contínuo que processa novos produtos conforme chegam?**
- Resposta: **Batch único por enquanto**, mas com **tamanho de lote parametrizável** para viabilizar testes incrementais. O script aceita flag `--limit N` (ou `--batch-size N`) para processar apenas N imagens e permitir revisão manual antes de rodar tudo. Exemplos: `python run.py --limit 10`, `python run.py --limit 50`, `python run.py` (processa o restante pendente).

**E3. Como garantir idempotência e retomada em caso de falha?**
Coluna de status no banco? Tabela de log de processamento?
- Resposta: **Coluna de status no banco.** Proposta: adicionar coluna `image_processing_status text` via nova migration, com CHECK restringindo a `('pending', 'processing', 'done', 'failed', 'skipped')`. Fluxo: ao iniciar, marca `processing`; ao terminar, `done` (preenchendo `image_orientation` + `image_url_tratada`); em erro, `failed` (preserva registro de falha); Unsplash e similares entram como `skipped`. Retomada = `SELECT ... WHERE image_processing_status IN ('pending', 'failed')`. **⚠️ Essa migration ainda não foi aplicada — aguarda seu OK para rodar.**

**E4. O que fazer quando uma imagem individual falhar (corrompida, formato inválido, produto não detectado)?**
Log + segue batch, retry automático, ou abortar?
- Resposta: **Log + segue batch.** A linha é marcada como `failed` na coluna de status (E3), o erro é logado com `product_id + motivo`, e o pipeline continua para a próxima. Retry fica a cargo de uma nova execução (que pegará os `failed` automaticamente).

**E5. Credencial de execução: RLS está ativo na tabela e a única policy existente é de `SELECT` para role `authenticated`. A automação usará `service_role` (chave server-side) para poder escrever `image_orientation` / `image_url_tratada`?**
- Resposta: **Sim, service_role.** Esclarecimento importante sobre sua pergunta ("vamos salvar a imagem tratada em uma nova coluna, certo?"): a nova **coluna** (`image_url_tratada`) guarda **apenas a URL pública** do arquivo tratado — uma string de texto. O **binário** do PNG tratado é enviado para um **bucket do Supabase Storage** (D3 pendente: qual bucket). Service_role é necessário tanto para o `UPDATE` na tabela quanto para escrever no bucket (se o bucket tiver RLS). Nunca usar a `anon key` no script.

### F. Validação e aceitação

**F1. Como validar que o resultado ficou bom?**
Revisão visual de amostra aleatória, comparação antes/depois, aceite cego.
- Resposta: **Revisão visual manual pelo usuário.** Por isso o batch dinâmico (E2) é crítico: roda 10, revisa, ajusta parâmetros, roda o próximo lote.

**F2. Existe critério objetivo de rejeição?**
Ex: produto ocupa menos de X% do canvas, bounding box não detectado, orientação ambígua.
- Resposta: **Nenhum critério objetivo por enquanto.** A automação processa tudo que consegue e marca `failed` só em caso de erro técnico (download falhou, PNG corrompido, rembg não retornou máscara). Produtos com bbox minúsculo ou classificação duvidosa **não** são bloqueados — vão para revisão visual (F1).

---

## Simplificações MVP (débito consciente)

Para evitar over-engineering no MVP, os itens abaixo foram **adiados propositalmente**. Ficam documentados aqui para não perdermos de vista — se em execução alguma hipótese cair, reabre o escopo.

### S1. Sem coluna `image_processing_status` (cancela parte de E3)
- **O que fica fora:** a migration com a coluna de status (`pending|processing|done|failed|skipped`) e a máquina de estados correspondente.
- **Substituto MVP:** usar o próprio estado da linha como controle.
  - Pendente → `image_url_tratada IS NULL AND image_orientation IS NULL AND image_url NOT LIKE '%images.unsplash.com%'`.
  - Processado → `image_url_tratada IS NOT NULL AND image_orientation IS NOT NULL`.
  - Falha → registrada em log de arquivo (ex: `logs/run_<timestamp>.log` com `product_id + motivo`); retomada = rodar de novo, a query de pendentes pega o que faltou.
- **Quando reabrir:** se precisarmos distinguir "falhou tecnicamente" de "nunca foi tentado" no banco (ex: dashboard de status, retry seletivo), aí aplica a migration e preenche retroativo.

### S2. Sem script exploratório de análise de fundo (cancela B1 como item separado)
- **O que fica fora:** script dedicado que amostra as 501 imagens válidas, mede cor dominante nas bordas, uniformidade, presença de alfa.
- **Substituto MVP:** usar `rembg` direto no pipeline desde o início. Como 90,8% das imagens vêm do mesmo bucket (`zemglmsosdrdkenazqrw.supabase.co/imgprodutos`), a hipótese é que o fundo é razoavelmente uniforme e o `rembg` resolve.
- **Quando reabrir:** se a revisão visual dos primeiros lotes (10 → 50) mostrar taxa alta de falha do `rembg` (ex: cortes no produto, halos, máscara incompleta), aí vale o script de análise para calibrar threshold ou trocar modelo.

### S3. Sem abstração `ImageSource` upfront (adia parte de A1)
- **O que fica fora:** a interface desacoplada de leitura de imagens (trocar origem sem reescrever o pipeline).
- **Substituto MVP:** download HTTP direto via `httpx`/`requests`, chamada inline no pipeline.
- **Quando reabrir:** quando aparecer a segunda origem real (ex: migrar para bucket interno, aceitar upload direto, ler de outra tabela). Aí vira refactor guiado por necessidade concreta, não especulação.
