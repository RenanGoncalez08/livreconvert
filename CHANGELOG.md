# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [0.4.0] — 2026-12-12

### Alterado
- **App de desktop nativo**: a interface agora é Qt Widgets (PySide6-Essentials, LGPL), sem HTML e sem
  servidor local. O visual é o mesmo da 0.3.x (tokens de `docs/DESIGN.md`, IBM Plex Sans, ícones Lucide).
- `service.run_tool`: camada única de execução de ferramentas, usada pela API e pela interface.
- `livreconvert-app` aponta para `livreconvert.gui.app:main`. O executável do PyInstaller exclui os
  módulos Qt não usados (WebEngine, Quick/QML, Qt3D, Multimedia etc.).
- A interface web (`livreconvert serve` e Docker) continua igual.

### Removido
- Dependência do pywebview. O `main` de `desktop.py` ficou só como modo legado, usado se o pywebview
  estiver instalado.

## [0.3.2]

### Alterado
- Ícone novo do app (arte enviada pelo autor). A arte-mestra fica em `packaging/icon-source.png`; `scripts/make_icons.py --import <arte>` recorta, remove o fundo branco e gera `.png`/`.ico`. O `favicon.svg` da interface é um redesenho vetorial da mesma arte.

## [0.3.1]

### Alterado
- Fonte IBM Plex Sans (SIL OFL 1.1) empacotada no app, subconjunto Latin1, pesos 400/500/600.
- Ícone do programa refeito na nova paleta (`scripts/make_icons.py` gera `.png` e `.ico`).

## [0.3.0]

### Alterado
- **Visual novo**, com cara de utilitário de desktop (especificação em `docs/DESIGN.md`):
  - barra lateral com todas as ferramentas, busca no topo (Ctrl+K) e área de trabalho com barra de ações fixa;
  - tela inicial em lista agrupada, no lugar da grade de cards;
  - paleta neutra com azul-petróleo como cor de ação, cantos de 4–8 px e ícones Lucide;
  - resultado com régua de tamanho (antes, depois e % de redução);
  - tema claro, escuro ou do sistema; menu lateral em gaveta em telas estreitas.

## [0.2.0]

### Melhorado
- **Comprimir PDF muito mais eficiente.** Nos testes com 133 PDFs reais, a economia total foi +20% (nível baixo), +38% (recomendado) e +44% (extremo) em relação à 0.1.x, com qualidade visual igual ou melhor:
  - imagens reduzidas pelo **DPI efetivo** em que aparecem na página (não mais por um tamanho fixo);
  - qualidade JPEG escolhida **por imagem** medindo a semelhança visual (SSIM), em vez de um valor fixo;
  - imagens com **transparência**, **CMYK** e paleta agora também são comprimidas;
  - scans em preto e branco viram **CCITT G4** (1 bit) nos níveis recomendado e extremo;
  - imagens e fontes **duplicadas** são unificadas; miniaturas e dados privados de editores (`/PieceInfo`) removidos;
  - codificação em paralelo (até 4 threads).
- Rótulos dos níveis: "Baixa compressão (máx. qualidade)", "Recomendada", "Extrema (menor arquivo)".

### Corrigido
- Bugs 014–020 encontrados na revisão da nova compressão (ver `docs/BUGS.md`).

### Adicionado
- `scripts/bench_compress.py`: benchmark de tamanho, tempo e SSIM visual contra uma versão de referência.
- Dependência `numpy`.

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
