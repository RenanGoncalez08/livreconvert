# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [0.1.1]

### Corrigido
- `pdf_to_text` não falha mais em PDFs válidos com páginas de conteúdo enorme (limite de tokens do pypdf) e ficou muito mais rápido: agora usa pypdfium2, com fallback para pypdf por página (bug 011).
- Operações com PDFs protegidos por senha em requisições simultâneas não geram mais "senha incorreta" espúrio nem saídas corrompidas: pikepdf/qpdf agora é serializado por `QPDF_LOCK` (bug 012).
- Renderização de PDF em imagens simultânea não derruba mais o aplicativo: todo uso de pypdfium2 é serializado por `PDFIUM_LOCK` (bug 013).

### Adicionado
- `scripts/e2e_smoke.py`: teste de fumaça ponta a ponta com arquivos reais (com opção de concorrência).
- `livreconvert.core.locks` com as travas globais e o decorator `with_qpdf_lock`.
- Teste de estresse com ferramentas misturadas em paralelo.

## [0.1.0]

Primeira versão.
- App de desktop (pywebview) com API local FastAPI e CLI.
- Ferramentas de PDF (juntar, dividir, extrair, excluir, girar, reordenar, marca d'água, numeração de páginas, comprimir, reparar, proteger, desbloquear, PDF para imagens/texto, imagens para PDF), de imagem e de Office (via LibreOffice).
