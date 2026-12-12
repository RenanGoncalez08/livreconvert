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
acima vale para as duas interfaces; a implementação Qt segue assim:

- **Cores e tipografia**: os mesmos tokens (claro e escuro) viram QSS em `gui/theme.py`
  (`stylesheet(mode)`), com a paleta do Qt (`palette(mode)`) espelhando os mesmos valores hex.
  A fonte é IBM Plex Sans em TTF (`gui/fonts/`), registrada por `gui/fonts.py`; sem ela, cai para a
  fonte do sistema.
- **Ícones**: os mesmos Lucide de `gui/icons.py`, renderizados em SVG e pintados com `currentColor`.
- **Medidas**: barra superior 48 px, lateral 248 px, área de trabalho com no máximo 880 px, janela
  inicial 1200 × 820 e mínima 800 × 600. Abaixo de 900 px de largura, a lateral vira gaveta.
- **Estados** (vazio, carregando, erro, sucesso com régua, desabilitado por falta do LibreOffice)
  e textos são os mesmos da interface web.
- **Foco e atalhos** seguem o comportamento do Qt (Ctrl+K e "/" para buscar, Tab para navegar).
