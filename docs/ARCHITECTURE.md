# Arquitetura

```
src/livreconvert/
  core/        # infraestrutura compartilhada (errors, pages, pdfio) — dono: orquestrador
  tools/       # funções puras bytes -> bytes, uma por operação
  api/         # FastAPI: endpoints HTTP + frontend estático
  cli.py       # linha de comando
tests/
  unit/        # testes das funções de tools/ e core/
  api/         # testes HTTP (TestClient)
  regression/  # um arquivo por bug corrigido — NUNCA apagar
```

Stack: Python ≥ 3.10, **pypdf** (BSD), **pikepdf** (MPL-2.0), **pypdfium2** (Apache/BSD) para
renderizar PDF, **Pillow** para imagens, **reportlab** para desenhar camadas (marca d'água, números),
**FastAPI** na API, **LibreOffice headless** (opcional) para Office ↔ PDF. Frontend em HTML/CSS/JS
puro servido pela própria API (sem etapa de build). Tudo roda localmente: nenhum arquivo sai da máquina.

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

#### `GET /api/health` → `{"status": "ok", "version": "0.1.0", "libreoffice": bool}`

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

## Seção 3 — frontend (`api/static/`)
Página única: grade de ferramentas → tela da ferramenta (arrastar e soltar, reordenar arquivos,
opções, botão processar, download). PT-BR, responsivo, modo escuro, sem dependências externas/CDN.

## Seção 3b — app de desktop (`desktop.py`)
O produto principal é um **aplicativo de desktop**, não um site. `livreconvert-app` (ou o executável
gerado pelo PyInstaller) sobe a API FastAPI num thread em `127.0.0.1` numa porta livre aleatória e abre
uma janela nativa com **pywebview** (WebView2 no Windows, WebKit no macOS, GTK/Qt no Linux) apontando para
ela. Nada é exposto na rede. Downloads passam por uma ponte JS → Python (`window.pywebview.api.save_file`)
que abre o diálogo nativo "Salvar como"; no navegador comum o frontend continua usando download normal.
O modo servidor (`livreconvert serve`, Docker) continua existindo como opção secundária.
Empacotamento: `packaging/livreconvert.spec` (PyInstaller, inclui `api/static`), workflow
`release.yml` gera binários Windows/macOS/Linux ao criar uma tag `v*`.

## Seção 4 — entrega
Dockerfile (com LibreOffice), docker-compose, GitHub Actions (ruff + pytest), README completo.
