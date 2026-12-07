# Registro de bugs corrigidos

Cada linha aponta para o teste de regressão que impede o bug de voltar.

| Nº | Seção | Descrição | Teste |
|---|---|---|---|
| 001 | 1 | `protect_pdf` deixava vazar `ValueError` do pikepdf para senha com caractere NUL | tests/regression/test_bug_001_password_nul.py |
| 002 | 1 | `resize_image` com dimensões gigantes (1e9, 1e308, percent 1000 em imagem grande) vazava `MemoryError`/`OverflowError`; agora limite de 50 Mpx | tests/regression/test_bug_002_resize_huge.py |
| 003 | 1 | `pdf_to_images` com página enorme em DPI alto vazava `MemoryError`; agora erro claro (limite de 50 Mpx por página) | tests/regression/test_bug_003_render_huge_page.py |
| 004 | 1 | Especificação de páginas não-texto (int/float/lista) vazava `AttributeError` em extract/delete/reorder/split/watermark | tests/regression/test_bug_004_non_string_spec.py |
| 005 | 1 | Imagens entre 50 e 178 Mpx só geravam `DecompressionBombWarning` e eram processadas inteiras (convert/compress/rotate/images_to_pdf); agora rejeitadas com `InvalidInputError` | tests/regression/test_bug_005_decompression_warning.py |
| 006 | 2 | Campo inteiro da API com `1e999`/`inf` (rotate angle, page-numbers start, to-images dpi, margin, quality, width/height) vazava `OverflowError` → HTTP 500; agora 400 | tests/regression/test_bug_006_api_int_overflow.py |
| 007 | 2 | Catálogo anunciava qualidade de imagem até 100, mas as ferramentas aceitam 1-95 (frontend permitia valor que dava 400); `max` corrigido para 95 + teste que exercita min/max de todo campo numérico do catálogo | tests/regression/test_bug_007_catalog_quality_range.py |
| 008 | 2 | Nome de download de 3000 caracteres gerava cabeçalho de 6 KB; nome 100% não-ASCII (ex.: `日本語.pdf`) gerava `filename=".txt"` no fallback ASCII; agora nome-base limitado a 100 e fallback `arquivo.<ext>` | tests/regression/test_bug_008_content_disposition_names.py |
| 009 | 2 | CLI estourava `UnicodeEncodeError` (já com o arquivo gravado) ao imprimir caminho Unicode em console cp1252; stdout/stderr agora toleram caracteres não representáveis | tests/regression/test_bug_009_cli_console_encoding.py |
| 101 | 3 | Executável PyInstaller sem console (`console=False`): `sys.stdout/stderr` são `None` e o logging padrão do uvicorn (`isatty`) impedia o servidor local de subir; agora `log_config=None` | tests/regression/test_bug_101_server_without_stdio.py |
| 102 | 3 | "Baixar" no desktop mandava o arquivo todo em base64 numa só chamada JS->Python (80 MB = ~107 MB de string); agora `save_begin/save_chunk/save_end` em pedaços de ~1,5 MB (`save_file` mantido). Também: `FileDialog.SAVE` do pywebview 5+/6 com fallback para `SAVE_DIALOG` | tests/regression/test_bug_102_chunked_save.py |
| 103 | 3 | Frontend mostrava "Redução 100%/82%/30%" para PDF->texto, PDF->imagens e juntar PDFs (não é compressão); agora só quando 1 arquivo de entrada e saída com a mesma extensão. Só JS: verificar manualmente em Juntar PDF / PDF para texto (sem card "Redução") e Comprimir PDF (com card) | (manual, sem teste automatizado) |
| 010 | 2 | Mensagem de imagem inválida vazava texto interno do Pillow (`<_io.BytesIO object at 0x...>`) | `tests/regression/test_bug_010_image_error_leak.py` |

### E2E (arquivos reais)

| Nº | Seção | Descrição | Teste |
|---|---|---|---|
| 011 | E2E | `pdf_to_text` falhava (400) em PDF válido com página de conteúdo enorme (pypdf: `LimitReachedError`, 2M tokens por stream) e era muito lento em PDFs grandes; agora extrai com pypdfium2, com fallback para pypdf por página | tests/regression/test_bug_011_text_huge_content_stream.py |
| 012 | E2E | pikepdf/qpdf não é thread-safe: abrir/proteger PDFs criptografados em paralelo dava `PasswordError` espúrio (401) e saídas corrompidas; agora `QPDF_LOCK` (RLock) cobre todo o trabalho com pikepdf nas ferramentas (`core/locks.py`) | tests/regression/test_bug_012_concurrent_encrypted_open.py |
| 013 | E2E | pypdfium2/PDFium não é thread-safe: `pdf_to_images` concorrente dava `PdfiumError` e derrubava o processo (crash nativo); agora `PDFIUM_LOCK` em todo uso de pdfium | tests/regression/test_bug_013_concurrent_pdfium.py |
