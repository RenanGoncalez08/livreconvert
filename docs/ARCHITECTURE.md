# Arquitetura

```
src/livreconvert/
  core/        # infraestrutura compartilhada (errors, pages, pdfio) — dono: orquestrador
  tools/       # funções puras bytes -> bytes, uma por operação
  service.py   # camada de execução compartilhada por API e GUI: run_tool(tool_id, files, params)
  api/         # FastAPI: endpoints HTTP + frontend estático (modo servidor / Docker)
  gui/         # interface nativa Qt (PySide6): app de desktop
  cli.py       # linha de comando
tests/
  unit/        # testes das funções de tools/ e core/
  api/         # testes HTTP (TestClient)
  regression/  # um arquivo por bug corrigido — NUNCA apagar
```

Stack: Python ≥ 3.10, **pypdf** (BSD), **pikepdf** (MPL-2.0), **pypdfium2** (Apache/BSD) para
renderizar PDF, **Pillow** para imagens, **reportlab** para desenhar camadas (marca d'água, números),
**FastAPI** na API, **LibreOffice headless** (opcional) para Office ↔ PDF, **PySide6-Essentials**
(Qt, LGPL) para o app de desktop. Frontend web em HTML/CSS/JS puro servido pela própria API (sem
etapa de build). Tudo roda localmente: nenhum arquivo sai da máquina.

## Convenções de todas as funções em `tools/`

- Entrada: `bytes` (ou `list[bytes]`) + parâmetros com padrões sensatos. Saída: `bytes`, ou
  `list[tuple[str, bytes]]` quando gera vários arquivos (nome sugerido, conteúdo).
- Intervalos de páginas são strings 1-based (`"1-3,5"`), interpretadas por `core.pages.parse_page_spec`.
- PDFs são abertos com `core.pdfio.open_pdf(data, password)` e salvos com `core.pdfio.save_pdf(pdf)`.
- Erros esperados: `InvalidInputError`, `PasswordError`, `DependencyMissingError` (`core.errors`).

## Seção 1 — núcleo de ferramentas

### `tools/pdf_organize.py`
- `get_info(data, password="") -> dict` → `{"pages": int, "encrypted": bool, "page_sizes": [(w_pt, h_pt), ...], "metadata": {str: str}}`
- `merge_pdfs(files: list[bytes]) -> bytes` — ≥ 2 arquivos, ordem preservada.
- `split_pdf(data, mode="each", ranges=None) -> list[tuple[str, bytes]]`
  - `mode="each"`: um arquivo por página (`page_001.pdf`, ...).
  - `mode="ranges"`: `ranges="1-3,4-5"` → um arquivo por grupo separado por vírgula (`part_01_p1-3.pdf`).
- `extract_pages(data, spec) -> bytes` — novo PDF só com as páginas, na ordem do spec.
- `delete_pages(data, spec) -> bytes` — erro se tentar apagar todas.
- `rotate_pdf(data, angle, spec=None) -> bytes` — angle ∈ {90, 180, 270, -90}; soma à rotação existente.
- `reorder_pages(data, order) -> bytes` — `order` deve citar cada página exatamente uma vez.

### `tools/pdf_security.py`
- `protect_pdf(data, user_password, owner_password=None, allow_print=True, allow_copy=False) -> bytes` — AES-256.
- `unlock_pdf(data, password) -> bytes` — devolve PDF sem criptografia.

### `tools/pdf_edit.py`
- `add_watermark(data, text, font_size=48, opacity=0.3, angle=45, color="#888888", spec=None) -> bytes` — texto centralizado, aceita acentos.
- `add_page_numbers(data, position="bottom-center", start=1, fmt="{n}", font_size=12, spec=None) -> bytes`
  - position ∈ {top,bottom}-{left,center,right}; fmt aceita `{n}` e `{total}`.

### `tools/pdf_optimize.py`
- `compress_pdf(data, level="medium") -> bytes` — level ∈ {low, medium, high}. Recomprime imagens
  (JPEG com qualidade/escala por nível), compacta streams/object streams. **Nunca devolve arquivo
  maior que a entrada** (nesse caso devolve a entrada intacta).
- `repair_pdf(data) -> bytes` — reescreve o PDF com pikepdf (corrige xref etc.).

### `tools/pdf_convert.py`
- `pdf_to_images(data, fmt="png", dpi=150, spec=None, password="") -> list[tuple[str, bytes]]` — via pypdfium2; fmt ∈ {png, jpg}; dpi 36–600.
- `images_to_pdf(images: list[bytes], page_size="fit", margin=0) -> bytes` — page_size ∈ {fit, A4, letter}; imagem centralizada e ajustada; aceita RGBA/P/CMYK.
- `pdf_to_text(data, password="") -> str` — texto de todas as páginas separado por `\f`.

### `tools/image_tools.py`
- `SUPPORTED_FORMATS = {"png", "jpg", "jpeg", "webp", "bmp", "gif", "tiff"}`
- `convert_image(data, target_fmt, quality=90) -> bytes` — transparência vira fundo branco em formatos sem alfa.
- `resize_image(data, width=None, height=None, percent=None, keep_aspect=True) -> bytes` — mesmo formato da entrada.
- `compress_image(data, quality=70) -> bytes` — mesmo formato; nunca maior que a entrada.
- `rotate_image(data, angle) -> bytes` — angle em graus (sentido horário), expande a tela.

## Seção 2 — conversões Office, API, CLI

### `tools/office.py`
- `libreoffice_available() -> bool`
- `office_to_pdf(data, filename) -> bytes` — docx/doc/odt/xlsx/xls/ods/pptx/ppt/odp/rtf/txt → PDF via `soffice --headless --convert-to pdf` em diretório temporário, com timeout; `DependencyMissingError` sem LibreOffice.
- `pdf_to_docx(data) -> bytes` — via LibreOffice (`--infilter=writer_pdf_import`); qualidade básica.

### `api/app.py`
- `create_app() -> FastAPI`; `app = create_app()`.
- `GET /api/health`, `GET /api/tools` (catálogo para o frontend).
- `POST /api/<grupo>/<operação>` com `multipart/form-data`; respostas: arquivo único direto, vários
  arquivos em `.zip`. Erros: JSON `{"error": msg}` com o `http_status` da exceção.
- Limite de upload configurável (`LIVRECONVERT_MAX_MB`, padrão 100).
- Serve o frontend em `/` a partir de `api/static/`.

#### Endpoints (todos `POST`, `multipart/form-data`; campo de arquivo `file` ou `files` repetido)

| Endpoint | Arquivos | Campos | Saída |
|---|---|---|---|
| `/api/pdf/merge` | `files` (≥2 PDF) | — | `merged.pdf` |
| `/api/pdf/split` | `file` | `mode` (each/ranges), `ranges` | zip |
| `/api/pdf/extract` | `file` | `pages` | pdf |
| `/api/pdf/delete` | `file` | `pages` | pdf |
| `/api/pdf/rotate` | `file` | `angle`, `pages` | pdf |
| `/api/pdf/reorder` | `file` | `order` | pdf |
| `/api/pdf/compress` | `file` | `level` | pdf |
| `/api/pdf/repair` | `file` | — | pdf |
| `/api/pdf/protect` | `file` | `password`, `allow_print`, `allow_copy` | pdf |
| `/api/pdf/unlock` | `file` | `password` | pdf |
| `/api/pdf/watermark` | `file` | `text`, `font_size`, `opacity`, `angle`, `color`, `pages` | pdf |
| `/api/pdf/page-numbers` | `file` | `position`, `start`, `fmt`, `font_size`, `pages` | pdf |
| `/api/pdf/to-images` | `file` | `fmt`, `dpi`, `pages` | imagem única ou zip |
| `/api/pdf/to-text` | `file` | — | `.txt` |
| `/api/pdf/to-docx` | `file` | — | `.docx` (LibreOffice) |
| `/api/pdf/info` | `file` | `password` | JSON |
| `/api/images/to-pdf` | `files` (≥1 imagem) | `page_size`, `margin` | pdf |
| `/api/image/convert` | `files` | `target_fmt`, `quality` | arquivo único ou zip |
| `/api/image/resize` | `files` | `width`, `height`, `percent` | arquivo único ou zip |
| `/api/image/compress` | `files` | `quality` | arquivo único ou zip |
| `/api/image/rotate` | `files` | `angle` | arquivo único ou zip |
| `/api/office/to-pdf` | `files` | — | pdf único ou zip (LibreOffice) |

Regra geral: **1 arquivo de saída → devolve o arquivo; vários → `.zip`**. Nome no
`Content-Disposition` derivado do nome enviado (ex.: `relatorio_comprimido.pdf`).

#### `GET /api/health` → `{"status": "ok", "version": "0.1.1", "libreoffice": bool}`

#### `GET /api/tools` → catálogo que o frontend usa para montar as telas sozinho
```json
[{
  "id": "pdf-compress", "group": "pdf", "name": "Comprimir PDF",
  "description": "Reduz o tamanho do PDF mantendo a qualidade.",
  "icon": "compress", "endpoint": "/api/pdf/compress",
  "accept": [".pdf"], "file_field": "file", "multiple": false, "min_files": 1,
  "requires": null,
  "options": [
    {"name": "level", "type": "select", "label": "Nível", "default": "medium",
     "choices": [{"value": "low", "label": "Baixa"}, {"value": "medium", "label": "Recomendada"},
                 {"value": "high", "label": "Extrema"}]}
  ]
}]
```
Tipos de opção: `select`, `text`, `password`, `number` (`min`, `max`, `step`), `checkbox`, `color`.
`requires: "libreoffice"` marca ferramentas que dependem do LibreOffice (o frontend as mostra
desabilitadas se `/api/health` disser `libreoffice: false`). Grupos: `pdf`, `convert`, `image`, `security`.

### `cli.py`
- `livreconvert merge a.pdf b.pdf -o out.pdf`, `livreconvert compress in.pdf -l high -o out.pdf`, etc.

## Seção 6 — app nativo (`service.py`, `gui/`)

### `service.py` (camada de execução compartilhada, sem Qt e sem HTTP)
- `run_tool(tool_id: str, files: list[tuple[str, bytes]], params: dict | None = None) -> FileResult | InfoResult`
  — executa uma ferramenta do catálogo (`api/catalog.py`, pelo `id`, ex. `"pdf-merge"`). Aplica os
  mesmos padrões, limites (tamanho, quantidade, arquivo vazio), nomes de saída, zip para várias saídas
  e checagem de LibreOffice das rotas HTTP. Parâmetros aceitam `str` (como o formulário HTTP), `bool`,
  `int`, `float` ou vazio (padrão). Id desconhecido → `InvalidInputError`; erros sempre são
  `LivreConvertError`.
- `FileResult(filename, data, media_type)`: saída pronta para salvar (nome já saneado).
- `InfoResult(info)`: o mesmo JSON de `/api/pdf/info`.
- `api/app.py` delega cada rota a `run_tool`; a API e a GUI usam o mesmo caminho de código.

### `gui/` (interface nativa Qt Widgets)
- `icons.py`: ícones Lucide embutidos (`icon`, `icon_pixmap`), recoloridos via `currentColor`.
- `fonts.py`: `load_fonts()` registra IBM Plex Sans (TTF em `gui/fonts/`) e devolve o nome da família.
- `theme.py`: tokens de `docs/DESIGN.md` como QSS (`stylesheet(mode)`) e `palette(mode)`; tema
  claro/escuro/sistema salvo com QSettings.
- `widgets.py`: componentes reutilizáveis (zona de soltar, lista de arquivos, campos do formulário, régua de tamanho).
- `window.py` (`MainWindow`): barra superior, barra lateral de ferramentas, área de trabalho, tela
  de ferramenta gerada a partir de `build_catalog()` e barra de ações fixa.
- `worker.py`: executa `service.run_tool` fora da thread da interface (QThreadPool), sem travar a janela.
- `app.py`: `main()`, ponto de entrada do comando `livreconvert-app` e do executável PyInstaller
  (`packaging/launcher.py`).

Não há HTTP nem servidor local no app de desktop. A interface web (`api/static/`) continua para
`livreconvert serve` e Docker.

## Seção 3 — frontend web (`api/static/`)
Página única: grade de ferramentas → tela da ferramenta (arrastar e soltar, reordenar arquivos,
opções, botão processar, download). PT-BR, responsivo, modo escuro, sem dependências externas/CDN.

## Seção 3b — app de desktop
O produto principal é um **aplicativo de desktop**, não um site. Desde a seção 6, `livreconvert-app`
(ou o executável do PyInstaller) abre a interface nativa Qt de `gui/` (entrada `gui.app:main`), que
chama `service.run_tool` diretamente. Não há servidor HTTP nem navegador embutido.
`packaging/livreconvert.spec` inclui as fontes (`gui/fonts`) e o ícone da janela
(`api/static/icon.png`); os módulos Qt não usados são excluídos. O workflow `release.yml` gera binários
Windows/macOS/Linux ao criar uma tag `v*`.

`desktop.py` mantém as funções auxiliares (`Bridge`, `start_server`, `sanitize_filename`) e um modo
legado `main` com pywebview, usado só se o pacote pywebview estiver instalado.
O modo servidor (`livreconvert serve`, Docker) continua existindo como opção secundária.

## Seção 4 — entrega
Dockerfile (com LibreOffice), docker-compose, GitHub Actions (ruff + pytest), README completo.

## Seção 5 — compressão de PDF v2 (`compress_pdf` mais eficiente)

Objetivo: arquivos menores **e** menos perda visível. A assinatura pública não muda:
`compress_pdf(data, level="medium") -> bytes`, level ∈ {low, medium, high}, nunca maior que a entrada.
Todos os módulos abaixo são puros (bytes/objetos pikepdf em memória), sem rede, sem disco, e só
lançam exceções de `core.errors` (ou devolvem "não mexi").

### Parâmetros por nível (`pdf_optimize._LEVELS`, dataclass `Level`)

| level | target_dpi | downsample se dpi efetivo > | min_ssim | faixa de qualidade JPEG | bitonal (G4) |
|---|---|---|---|---|---|
| low (máx. qualidade) | 300 | 450 | 0.985 | 60–95 | não |
| medium (recomendado) | 150 | 225 | 0.965 | 40–92 | sim |
| high (menor arquivo) | 100 | 150 | 0.94 | 25–85 | sim |

### `core/pdf_placement.py` (Agente A)
- `image_display_sizes(pdf: pikepdf.Pdf) -> dict[tuple[int,int], tuple[float,float]]`
  — para cada XObject de imagem (chave = `objgen`), o **maior** tamanho em que ele é desenhado em
  alguma página, em pontos (1/72"), `(largura, altura)`. Percorre o content stream de cada página
  (`pikepdf.parse_content_stream`), mantendo a CTM com `q`/`Q`/`cm`; em `Do` de imagem a caixa
  desenhada é a imagem do quadrado unitário pela CTM: largura = hypot(a, b), altura = hypot(c, d).
  Recursivo em Form XObjects (aplica `/Matrix`, protege contra ciclos e profundidade > 20), e
  também nas aparências de anotações (`/AP /N`). Imagens nunca encontradas não aparecem no dict.
  Content stream ilegível em uma página → ignora aquela página (não lança).
- `effective_dpi(px_w, px_h, size_pt) -> float` — min(px_w / (w/72), px_h / (h/72)), robusto a
  tamanho zero/negativo (devolve `inf`).

### `tools/_image_codec.py` (Agente B)
- `ssim(a: PIL.Image, b: PIL.Image) -> float` — SSIM na luminância (numpy, janela gaussiana 11/1.5
  ou equivalente via convolução separável), imagens reduzidas para no máx. 512 px no lado maior antes
  de medir (era 768; bug 020). Mesmo tamanho exigido (redimensiona `b` para o tamanho de `a` se diferir).
- `encode_jpeg_adaptive(img, min_ssim, q_min, q_max) -> tuple[bytes, int]` — busca binária na
  qualidade (≤ 4 medições + 1 de q_max só se a primeira falhar; candidatos em JPEG baseline e
  decodificados em escala reduzida; só o vencedor é codificado com optimize/progressive) pela **menor** qualidade com SSIM(img, decodificado) ≥ min_ssim;
  JPEG `optimize=True, progressive=True`, subsampling 4:2:0 (4:4:4 se q ≥ 90). Devolve (bytes, q).
  Aceita modos L, RGB e CMYK.
- `is_bitonal(img) -> bool` — imagem cuja ≥ 99,5 % dos pixels de luminância é < 48 ou > 207 e sem
  cor (saturação desprezível). Imagens < 200×200 → False.
- `encode_g4(img) -> bytes | None` — converte para 1 bit (limiar 128) e devolve o fluxo CCITT G4
  cru (sem cabeçalho TIFF) pronto para `/CCITTFaxDecode` com `K=-1, Columns=w, Rows=h, BlackIs1=false`.
  Implementação: Pillow TIFF `compression="group4"` com uma única faixa (RowsPerStrip = altura) e
  extração dos bytes pela tag StripOffsets/StripByteCounts. Falha → None.
- `encode_flate_lossless(img) -> bytes` — zlib nível 9 dos pixels crus (para SMasks).

### `tools/_pdf_cleanup.py` (Agente C)
- `dedupe_streams(pdf) -> int` — encontra streams idênticos (mesmo dicionário sem `/Length` + mesmos
  bytes crus; hash sha256) e reaponta toda referência indireta para o canônico (percorre dicionários
  e arrays, inclusive objetos diretos aninhados, de todos os objetos e do trailer). Devolve quantos
  foram removidos. Os duplicados ficam órfãos e o qpdf os descarta ao salvar.
- `strip_junk(pdf) -> None` — remove `/Thumb` das páginas e `/PieceInfo` de páginas, Form XObjects
  e do catálogo. Não remove XMP, estrutura, formulários, links nem anexos.

### `tools/pdf_optimize.py` (integração — Agente E, depois de A/B/C)
Para cada imagem (sem `/ImageMask`, sem `/Decode` não trivial, não usada como máscara):
1. Decodifica com `PdfImage(...).as_pil_image()` (P → RGB, LA/RGBA → separa alfa).
2. **Escala pelo DPI efetivo** (A): se a imagem aparece e o dpi efetivo > limite do nível, reduz para
   `target_dpi` (LANCZOS). Se não aparece em lugar nenhum, só reduz se o lado maior > 3000 px (para 3000).
3. **Bitonal** (medium/high, B): `is_bitonal` → `/CCITTFaxDecode` 1 bit. Senão:
4. **JPEG adaptativo** (B) em L/RGB/CMYK (CMYK com `/Decode [1 0 1 0 1 0 1 0]` se o Pillow gravar
   invertido — **verificar renderizando com pdfium**). Imagens já DCT só são recodificadas se o
   resultado ficar ≥ 10 % menor (evita perda dupla por quase nada).
5. **SMask**: o `/SMask` (stream) é reduzido na mesma escala e regravado sem perdas (Flate). `/Mask`
   como array (color key) → pula a imagem. `/Mask` stream → mantém como está.
6. Substitui só se o novo stream (incluindo SMask) for menor; nunca derruba o processo por causa de
   uma imagem ruim.
Depois: `dedupe_streams`, `strip_junk`, salva com object streams e Flate nível 9 (ajustado via
`pikepdf.settings` dentro do QPDF_LOCK e restaurado num `finally`). Imagens idênticas são processadas
uma vez só.

### `scripts/bench_compress.py` (Agente D)
`python scripts/bench_compress.py --list arquivos.txt [--baseline caminho/baseline_optimize.py]
[--levels low,medium,high] [--out dir] [--workers N]` — para cada PDF e nível: tamanho original,
comprimido (novo e baseline), tempo, e **SSIM visual** (renderiza as primeiras 3 páginas a 72 dpi com
pypdfium2 no original e no comprimido e mede `ssim`). Gera `report.csv` e um resumo no terminal
(mediana de redução, mediana/mínimo de SSIM, por nível, novo vs baseline). Nunca grava nada perto dos
arquivos de entrada; só em `--out`.
