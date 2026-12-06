# Registro de bugs corrigidos

Cada linha aponta para o teste de regressão que impede o bug de voltar.

| Nº | Seção | Descrição | Teste |
|---|---|---|---|
| 001 | 1 | `protect_pdf` deixava vazar `ValueError` do pikepdf para senha com caractere NUL | tests/regression/test_bug_001_password_nul.py |
| 002 | 1 | `resize_image` com dimensões gigantes (1e9, 1e308, percent 1000 em imagem grande) vazava `MemoryError`/`OverflowError`; agora limite de 50 Mpx | tests/regression/test_bug_002_resize_huge.py |
| 003 | 1 | `pdf_to_images` com página enorme em DPI alto vazava `MemoryError`; agora erro claro (limite de 50 Mpx por página) | tests/regression/test_bug_003_render_huge_page.py |
| 004 | 1 | Especificação de páginas não-texto (int/float/lista) vazava `AttributeError` em extract/delete/reorder/split/watermark | tests/regression/test_bug_004_non_string_spec.py |
| 005 | 1 | Imagens entre 50 e 178 Mpx só geravam `DecompressionBombWarning` e eram processadas inteiras (convert/compress/rotate/images_to_pdf); agora rejeitadas com `InvalidInputError` | tests/regression/test_bug_005_decompression_warning.py |
