# Design do LivreConvert (v0.3)

O que é: um utilitário de desktop para PDFs e imagens, offline e privado. Quem usa: gente que
trabalha com documentos no dia a dia (escritório, estudo, serviço público). Trabalho principal da
interface: **achar a ferramenta, soltar os arquivos, ajustar 1–3 opções e salvar o resultado**, com
o menor número de cliques e sem dúvida sobre o que aconteceu.

Referências de padrão (não de estética): utilitários de desktop maduros — barra lateral com a lista
de ferramentas, área de trabalho à direita, barra de ações fixa no rodapé da área de trabalho.

## Tokens

### Cor (claro)
| token | hex | uso |
|---|---|---|
| `--canvas` | `#F2F3F5` | fundo da janela e da barra lateral |
| `--surface` | `#FFFFFF` | área de trabalho, campos, listas |
| `--line` | `#D9DCE1` | bordas e divisórias (1 px) |
| `--ink` | `#1C2128` | texto principal |
| `--ink-2` | `#596270` | texto secundário, ícones |
| `--accent` | `#155E75` | ação primária, seleção, foco (azul-petróleo) |
| `--accent-hover` | `#0E4B5E` | hover/pressionado da ação primária |
| `--accent-subtle` | `#E2EEF2` | item selecionado na barra lateral, arrastar arquivo |
| `--success` | `#1D7344` | resultado concluído, redução de tamanho |
| `--danger` | `#B42318` | erros e ações destrutivas |
| `--warning` | `#9A5B00` | avisos (ex.: requer LibreOffice) |

### Cor (escuro)
`--canvas #15181C`, `--surface #1D2126`, `--line #2F353D`, `--ink #E5E7EA`, `--ink-2 #9AA3AE`,
`--accent #4FA8C2`, `--accent-hover #6BBBD2`, `--accent-subtle #17323B`, `--success #4CB97E`,
`--danger #F0766B`, `--warning #D9A441`. Texto sobre `--accent` no escuro: `#0B1F26`.

Sem gradientes, sem sombras difusas. Uma única sombra existe: `0 1px 2px rgb(0 0 0 / .06)` em
menus/popovers. Hierarquia vem de superfície (canvas × surface) e de divisórias.

### Tipografia
Uma família: **IBM Plex Sans** (empacotada localmente quando disponível em `static/fonts/`), com
fallback `"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif`. Números tabulares
(`font-variant-numeric: tabular-nums`) em tamanhos, páginas e porcentagens.

Escala (px): 12 legenda · 13 secundário/rótulos · 14 corpo (base da interface) · 16 títulos de
seção · 20 título da ferramenta · 24 único uso: número principal do resultado.
Pesos: 400 corpo, 500 rótulos/itens, 600 títulos. Nada em caixa alta; tudo em sentence case.

### Forma e espaço
- Grade de 4 px. Espaçamentos usados: 4, 8, 12, 16, 24, 32.
- Raios: 4 px (campos, botões, itens de lista), 6 px (zona de soltar, avisos), 8 px (painéis
  flutuantes). Nenhum elemento em pílula, exceto o indicador de progresso.
- Controles com altura 32 px (padrão) e 36 px (ação primária).
- Ícones: Lucide, 16 px na interface e 18 px na barra lateral, traço 1.75, sempre `currentColor`.

## Layout

```
┌─ topo 48px ─────────────────────────────────────────────────────────┐
│ ▣ LivreConvert        [ Buscar ferramenta…  Ctrl K ]          ◐     │
├─ lateral 248px ──────┬─ área de trabalho ───────────────────────────┤
│ Todas as ferramentas │ Comprimir PDF                                │
│                      │ Reduz o tamanho mantendo a qualidade visual. │
│ PDF                  │──────────────────────────────────────────────│
│  ⧉ Juntar PDF        │ ┌ Arquivos ────────────────────────────────┐ │
│  ✂ Dividir PDF       │ │  Solte arquivos aqui ou Escolher arquivos │ │
│  ▤ Comprimir PDF  ◀  │ └──────────────────────────────────────────┘ │
│ Converter            │ relatorio.pdf            2,4 MB   ↑ ↓ ✕      │
│  …                   │──────────────────────────────────────────────│
│ Imagem               │ Opções  (campos em grade de 2 colunas)       │
│  …                   │                                              │
│ Segurança            │──────────────────────────────────────────────│
│  …                   │ [Comprimir PDF]  Limpar        1 arquivo     │ ← fixa
└──────────────────────┴──────────────────────────────────────────────┘
```
- **Início** (`#/`): a área de trabalho lista todas as ferramentas agrupadas, em linhas (ícone, nome,
  descrição de uma linha) — uma lista, não uma grade de cards. A busca filtra lateral e lista.
- **Ferramenta** (`#/tool/<id>`): cabeçalho alinhado à esquerda (título 20 px + descrição),
  seções separadas por divisórias: Arquivos → Opções → barra de ações fixa.
- **Resultado**: substitui a barra de ações por uma faixa de resultado com o nome do arquivo, botões
  "Salvar" (primário) e "Começar de novo"; para compressão, uma **régua de tamanho** — barra
  horizontal do tamanho original com o tamanho novo sobreposto, e os números exatos (antes, depois,
  % de redução). Essa régua é o único elemento "expressivo" da interface.
- Até 900 px de largura a lateral vira um seletor no topo (botão "Ferramentas" que abre a lista).
- Tudo alinhado à esquerda. Largura máxima do conteúdo da área de trabalho: 880 px.

## Estados obrigatórios
hover, foco visível (anel 2 px `--accent` com 2 px de afastamento), pressionado, desabilitado,
carregando (botão primário mostra spinner e "Comprimindo…"), vazio (lista de arquivos vazia explica
o que soltar e quais formatos), erro (faixa `--danger` com o que aconteceu e como resolver),
ferramenta indisponível (linha esmaecida + "Requer LibreOffice").

## Texto
Verbos diretos e iguais do botão ao resultado ("Comprimir PDF" → "PDF comprimido"). Erros dizem o
que aconteceu e o que fazer, sem pedir desculpas. Sem "→" em botões, sem separadores "·" no rodapé.

## Movimento
Só em resposta a ações: transição de 120 ms em hover/seleção e no preenchimento da régua de tamanho.
`prefers-reduced-motion` desliga tudo.

## Implementação Qt (app de desktop)

O app de desktop é nativo (Qt Widgets via PySide6-Essentials, LGPL), sem HTML. A especificação
acima vale para as duas interfaces (a web fica como está); a implementação Qt tem o visual de app do
Windows 11 (referência: o app Configurações), mantendo as regras do projeto: cores sólidas, sem
gradiente, vidro ou neon, fonte IBM Plex Sans, raio de 4 a 10 px, ícones Lucide, nenhum card dentro
de card e todos os estados (hover, foco, pressionado, desativado, carregando).

- **Cores e tipografia**: tokens em `gui/theme.py` (`TOKENS`), convertidos em QSS (`stylesheet(mode)`)
  e na paleta do Qt (`palette(mode)`). A fonte é IBM Plex Sans em TTF (`gui/fonts/`), registrada por
  `gui/fonts.py`; sem ela, cai para a fonte do sistema.
- **Camadas** (claro / escuro):

  | Token | Claro | Escuro | Uso |
  |---|---|---|---|
  | `base` | #F3F3F3 | #202020 | janela, topbar e painel de navegação |
  | `layer` | #F9F9F9 | #272727 | área de conteúdo |
  | `card` | #FFFFFF | #2D2D2D | cartões, campos e botões secundários |
  | `line` | #E5E5E5 | #3A3A3A | bordas de 1 px e divisórias |
  | `stroke_strong` | #C8C8C8 | #4A4A4A | borda inferior dos controles |
  | `hover_fill` / `press_fill` / `select_fill` | preto a 4% / 2,5% / 6% | branco a 6% / 4% / 9% | hover, pressionado, selecionado |

  `ink`, `ink2`, `accent`, `success`, `danger` e `warning` não mudaram; todo texto mantém contraste AA
  sobre as três camadas (os testes conferem). `canvas` e `surface` seguem como apelidos de `base` e `card`.
- **Barra de título integrada** (`gui/winchrome.py`, só Windows): a barra de título do sistema usa a
  cor da topbar, o modo escuro conforme o tema, a borda `line` e cantos arredondados, para que as duas
  pareçam uma faixa só. É reaplicada a cada troca de tema; onde não há suporte, nada acontece.
- **Estrutura**: a topbar (48 px) não tem borda. A navegação (248 px) e a topbar ficam na camada `base`;
  o conteúdo é uma camada `layer` encaixada entre elas, com borda de 1 px e raio 8 só no canto superior
  esquerdo (`LayerPanel`). Largura útil do conteúdo: no máximo 880 px. Janela inicial 1200 × 820,
  mínima 800 × 600. Abaixo de 900 px a camada ocupa a janela toda e a navegação vira gaveta.
- **Navegação**: itens de 36 px, raio 4, sem borda. Hover usa `hover_fill`; o selecionado, `select_fill`,
  texto em `ink` e um indicador de 3 × 16 px na cor de destaque (raio 2) na borda esquerda, que desliza
  até o novo item em 200 ms. Os títulos de grupo seguem como antes.
- **Início**: cada grupo (PDF, Converter, Imagem, Segurança) é um único cartão (`card`, borda `line`,
  raio 8), com o título do grupo fora dele, acima. As linhas ficam dentro, separadas por divisórias de
  1 px: ícone de 20 px, nome (14 px, peso 500) com a descrição embaixo (12 px, `ink2`) e chevron à
  direita. Altura mínima de 60 px, a linha inteira é clicável e focável, com `hover_fill`.
- **Tela da ferramenta**: cabeçalho, zona de soltar tracejada (raio 8) e, abaixo, a lista de arquivos em
  um cartão com linhas de 48 px. As opções são um cartão "Opções" com uma linha por opção: rótulo e
  ajuda à esquerda, controle à direita com 240 px de largura (interruptor de 40 × 20 px nas opções
  liga/desliga, no lugar da caixa de seleção). O resultado é um cartão; a tabela das informações do PDF
  é feita de linhas dentro dele.
- **Controles Fluent**: botões de 32 px e raio 4. O primário tem fundo `accent` e borda inferior de 1 px
  um tom mais escuro; o secundário tem fundo `card`, borda `line` e borda inferior `stroke_strong`.
  Campos de texto, número, busca e seleção têm fundo `card`, raio 4, borda `line` e borda inferior
  `stroke_strong`; com foco, a borda inferior fica com 2 px na cor de destaque (TextBox do Win11). O
  select tem chevron-down. Botões e linhas navegáveis mostram um anel de 2 px no foco de teclado.
- **Rolagem**: barra overlay (`OverlayScroll`) de 2 px em `ink2` a 50%, que só aparece ao rolar ou
  passar o mouse e cresce para 6 px (raio 3) sob o cursor. Não ocupa largura.
- **Movimento** (`widgets.motion_enabled()`): transições de 120 ms nos fundos de hover, 167 ms no
  interruptor e na barra de rolagem, 200 ms no indicador da navegação e na gaveta. Se o Windows estiver
  com "Efeitos de animação" desligados (`SPI_GETCLIENTAREAANIMATION`), tudo salta direto ao estado final.
- **Ícones**: os mesmos Lucide de `gui/icons.py`, renderizados em SVG e pintados com `currentColor`
  (o chevron-right das linhas fica em `widgets._EXTRA_ICONS`, mesma grade e traço).
- **Estados** (vazio, carregando, erro, sucesso com régua, desabilitado por falta do LibreOffice)
  e textos são os mesmos da interface web.
- **Foco e atalhos** seguem o comportamento do Qt (Ctrl+K e "/" para buscar, Tab para navegar).
