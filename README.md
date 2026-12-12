# LivreConvert

[![CI](https://github.com/RenanGoncalez08/livreconvert/actions/workflows/ci.yml/badge.svg)](https://github.com/RenanGoncalez08/livreconvert/actions/workflows/ci.yml)
![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)
![Python >= 3.10](https://img.shields.io/badge/python-%3E%3D3.10-blue)

**LivreConvert** é um aplicativo de desktop **open source** para trabalhar com arquivos: juntar,
dividir, comprimir, girar e proteger PDFs, converter e redimensionar imagens e transformar documentos
do Office em PDF. É uma alternativa livre a sites como o iLovePDF, com uma diferença importante:
**seus arquivos nunca saem do seu computador**. Tudo é processado localmente, sem envio para nuvem
e sem cadastro. Licença MIT.

## Sumário

- [Ferramentas](#ferramentas)
- [Instalação](#instalação)
- [LibreOffice (opcional)](#libreoffice-opcional)
- [Linha de comando](#linha-de-comando)
- [Modo servidor (opcional)](#modo-servidor-opcional)
- [Gerar o executável](#gerar-o-executável)
- [Como funciona](#como-funciona)
- [Desenvolvimento e qualidade](#desenvolvimento-e-qualidade)
- [Contribuindo](#contribuindo)
- [Licença](#licença)

## Ferramentas

São 22 ferramentas, agrupadas por tipo. As marcadas com **(LibreOffice)** precisam do
[LibreOffice](#libreoffice-opcional) instalado.

### PDF

| Ferramenta | O que faz |
|---|---|
| Juntar PDF | Combina vários PDFs em um só, na ordem escolhida |
| Dividir PDF | Separa uma página por arquivo ou por intervalos personalizados |
| Extrair páginas | Cria um novo PDF só com as páginas escolhidas |
| Apagar páginas | Remove as páginas indicadas |
| Girar PDF | Gira todas as páginas, ou só as indicadas |
| Reorganizar páginas | Define uma nova ordem para as páginas |
| Comprimir PDF | Reduz o tamanho do arquivo (níveis baixa, recomendada e extrema) |
| Reparar PDF | Tenta consertar PDFs danificados ou com estrutura inválida |
| Marca d'água | Aplica um texto em diagonal sobre as páginas |
| Numerar páginas | Adiciona a numeração no topo ou no rodapé |
| Informações do PDF | Mostra número de páginas, tamanhos e metadados |

### Converter

| Ferramenta | O que faz |
|---|---|
| PDF para imagens | Converte cada página em PNG ou JPG, com resolução (DPI) ajustável |
| PDF para texto | Extrai o texto para um arquivo `.txt` |
| PDF para Word **(LibreOffice)** | Gera um `.docx` editável (qualidade básica) |
| Imagens para PDF | Junta uma ou mais imagens em um PDF, uma por página |
| Office para PDF **(LibreOffice)** | Converte Word, Excel, PowerPoint, ODT, ODS, RTF, CSV e similares em PDF |

### Imagem

| Ferramenta | O que faz |
|---|---|
| Converter imagem | Troca o formato (PNG, JPG, WebP, BMP, GIF, TIFF) |
| Redimensionar imagem | Altera as dimensões em pixels ou por porcentagem |
| Comprimir imagem | Reduz o tamanho do arquivo da imagem |
| Girar imagem | Gira no sentido horário em 90°, 180° ou 270° |

### Segurança

| Ferramenta | O que faz |
|---|---|
| Proteger PDF | Criptografa o PDF com AES-256 e uma senha de abertura |
| Desbloquear PDF | Remove a senha de um PDF protegido (você precisa conhecê-la) |

## Instalação

### 1. Aplicativo pronto (recomendado)

Baixe o pacote do seu sistema na página de
[Releases](https://github.com/RenanGoncalez08/livreconvert/releases):

- `LivreConvert-windows.zip`
- `LivreConvert-macos.zip`
- `LivreConvert-linux.zip`

Descompacte e execute `LivreConvert.exe` (Windows), `LivreConvert.app` (macOS) ou o executável
`LivreConvert` (Linux). Não é preciso instalar Python.

> **Aviso do Windows:** como o aplicativo ainda não tem assinatura digital, o SmartScreen pode
> mostrar "O Windows protegeu o computador". Clique em **Mais informações** e depois em
> **Executar mesmo assim**. Confira que o arquivo veio da página de Releases deste repositório.

### 2. A partir do código-fonte

Com Python 3.10 ou superior, instale direto do GitHub e rode:

```bash
pip install "livreconvert[desktop] @ git+https://github.com/RenanGoncalez08/livreconvert"
livreconvert-app
```

Ou clone o repositório para desenvolver:

```bash
git clone https://github.com/RenanGoncalez08/livreconvert.git
cd livreconvert
uv venv
uv pip install -e ".[dev,desktop]"
livreconvert-app
```

O aplicativo usa a interface nativa Qt (PySide6, LGPL), instalada pelo extra `desktop`. No Linux, o
Qt precisa de algumas bibliotecas do sistema (Debian/Ubuntu):

```bash
sudo apt-get install -y libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3
```

## LibreOffice (opcional)

As conversões **Office para PDF** e **PDF para Word** usam o LibreOffice em modo headless. As demais
ferramentas funcionam sem ele.

- **Windows e macOS:** instale pelo site oficial, [libreoffice.org](https://www.libreoffice.org).
- **Debian/Ubuntu:** `sudo apt-get install --no-install-recommends libreoffice-writer`

O LivreConvert procura o `soffice` automaticamente: primeiro na variável de ambiente
`LIVRECONVERT_SOFFICE`, depois no `PATH` e, por fim, nos locais de instalação padrão
(`C:\Program Files\LibreOffice\...` no Windows e `/Applications/LibreOffice.app` no macOS).
Se ele estiver em outro lugar, aponte o caminho:

```bash
# Linux/macOS
export LIVRECONVERT_SOFFICE=/opt/libreoffice/program/soffice

# Windows (PowerShell)
$env:LIVRECONVERT_SOFFICE = "D:\LibreOffice\program\soffice.exe"
```

Quando o LibreOffice não é encontrado, as ferramentas que dependem dele aparecem desabilitadas na
interface.

## Linha de comando

Além do aplicativo, o pacote instala o comando `livreconvert`. Sem `-o`, o arquivo de saída é criado
ao lado do original, com um sufixo (`_comprimido`, `_protegido` etc.).

```bash
livreconvert merge capitulo1.pdf capitulo2.pdf -o livro.pdf
livreconvert split livro.pdf --mode ranges --ranges "1-3,4-5" -o partes/
livreconvert compress relatorio.pdf -l high -o relatorio_leve.pdf
livreconvert rotate digitalizado.pdf -a 90 --pages 1-2
livreconvert protect contrato.pdf -p "minha-senha" --no-print
livreconvert unlock contrato_protegido.pdf -p "minha-senha"
livreconvert watermark proposta.pdf -t "CONFIDENCIAL" --opacity 0.2
livreconvert page-numbers livro.pdf --position bottom-right --fmt "Página {n}"
livreconvert to-images apresentacao.pdf --fmt jpg --dpi 200 -o imagens/
livreconvert to-text artigo.pdf
livreconvert images-to-pdf foto1.jpg foto2.png -o album.pdf --page-size A4
livreconvert convert-image foto.png -f webp -q 85
livreconvert office-to-pdf planilha.xlsx
```

Use `livreconvert <comando> --help` para ver todas as opções. Quando a operação gera mais de um
arquivo (como `split` e `to-images`), `-o` é um diretório. Para ver a versão, use
`livreconvert --version`.

## Modo servidor (opcional)

O mesmo motor pode rodar como servidor web, útil para uso em rede local ou em um servidor próprio:

```bash
livreconvert serve --host 127.0.0.1 --port 8000
# depois acesse http://127.0.0.1:8000
```

Com Docker (inclui LibreOffice):

```bash
docker compose up --build
# depois acesse http://localhost:8000
```

Variáveis de ambiente:

| Variável | Padrão | Função |
|---|---|---|
| `LIVRECONVERT_MAX_MB` | `100` | Tamanho máximo de cada upload, em MB |
| `LIVRECONVERT_MAX_FILES` | `50` | Quantidade máxima de arquivos por requisição |
| `LIVRECONVERT_SOFFICE` | (automático) | Caminho do executável `soffice` |

> **Atenção à segurança:** o modo servidor **não tem autenticação**. Quem alcançar a porta pode usar
> o serviço. Use-o apenas em redes locais ou privadas. Não exponha a porta na internet. O
> `docker-compose.yml` publica a porta em todas as interfaces (`"8000:8000"`); para limitá-la ao seu
> computador, troque por `"127.0.0.1:8000:8000"` na sua cópia do arquivo.

## Gerar o executável

O executável é gerado com PyInstaller a partir do `packaging/livreconvert.spec`:

```bash
uv pip install -e ".[build]"     # ou: pip install -e ".[build]"
python scripts/build_app.py
```

O resultado fica em `dist/LivreConvert/` (no macOS, o bundle `LivreConvert.app`).

No Windows, o limite de caminho do sistema (MAX_PATH) pode quebrar o build em pastas muito
profundas. Nesse caso, indique uma pasta curta com `--out`:

```bash
python scripts/build_app.py --out C:/lcb
# resultado em C:/lcb/dist/LivreConvert/
```

Os releases oficiais são gerados pelo workflow `.github/workflows/release.yml`. Ao criar uma tag
`v*` (por exemplo, `git tag v0.1.0 && git push origin v0.1.0`), ele compila para Windows, macOS e
Linux e anexa os três `.zip` à release correspondente.

## Como funciona

O projeto tem quatro camadas:

- **`core/`**: infraestrutura compartilhada, como exceções (`livreconvert.core.errors`), intervalos
  de páginas e abertura/gravação de PDFs.
- **`tools/`**: uma função por operação, todas puras: recebem `bytes` e devolvem `bytes` (ou uma lista
  de `(nome, bytes)` quando geram vários arquivos). Não tocam no disco fora de diretórios temporários
  e não fazem rede.
- **`service.py`**: a camada que executa uma ferramenta pelo seu `id` (`run_tool`), com as mesmas
  regras, limites e nomes de saída para a API e para a interface de desktop.
- **`api/`**: uma API FastAPI com um endpoint `POST` por ferramenta, mais `GET /api/tools`, que
  entrega o catálogo. Usada pelo modo servidor (`livreconvert serve` e Docker). O frontend web é HTML,
  CSS e JavaScript puros, sem etapa de build e sem CDN.
- **`gui/`**: a interface nativa do app de desktop, em Qt Widgets (PySide6). Não há servidor nem
  navegador embutido: nada fica exposto na rede, e os arquivos são salvos por um diálogo nativo
  "Salvar como".

Bibliotecas principais e suas licenças:

| Biblioteca | Uso | Licença |
|---|---|---|
| pypdf | Manipulação de PDF | BSD |
| pikepdf | Reparo e criptografia de PDF | MPL-2.0 |
| pypdfium2 | Renderização de páginas PDF | Apache-2.0 / BSD |
| Pillow | Imagens | HPND / MIT-CMU |
| reportlab | Desenho de marca d'água e numeração | BSD |
| FastAPI | API HTTP | MIT |
| PySide6 (Qt for Python) | Interface nativa do aplicativo | LGPL-3.0 |
| LibreOffice (opcional) | Conversões Office ↔ PDF | MPL-2.0 (instalado separadamente) |

A arquitetura completa, com contratos de cada função e de cada endpoint, está em
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Desenvolvimento e qualidade

```bash
python -m pytest -q                       # suíte inteira
python -m pytest -q -m needs_libreoffice  # testes que precisam do LibreOffice (pulados se ele não existe)
ruff check src tests                      # lint
```

A suíte fica em `tests/`: `unit/` (funções de `tools/` e `core/`), `api/` (endpoints via `TestClient`)
e `regression/`. Os arquivos de exemplo são gerados nas fixtures de `tests/conftest.py`, sem binários
no repositório. O CI roda lint e testes em Linux e Windows, com Python 3.10 e 3.13, e também testa a
conversão com LibreOffice e o build da imagem Docker.

### Regra "sempre para frente"

Todo bug corrigido ganha um **teste de regressão** permanente em
`tests/regression/test_bug_<NNN>_<slug>.py`, marcado com `@pytest.mark.regression`, e uma linha em
[docs/BUGS.md](docs/BUGS.md). Os testes de regressão **nunca são apagados nem enfraquecidos**: se um
deles quebra, o código está errado, não o teste.

### Como o projeto foi construído

O LivreConvert foi feito com agentes de IA, organizados por seção. Cada seção é implementada por
agentes em paralelo, cada um dono de um conjunto de arquivos sem sobreposição. Ao final, um agente
revisor independente lê o código da seção contra a arquitetura, roda a suíte, tenta quebrar as
entradas (arquivos vazios, corrompidos, protegidos por senha, imagens RGBA/CMYK, parâmetros fora do
limite), escreve os testes de regressão dos bugs encontrados e registra tudo em `docs/BUGS.md`. Só
então a seção é commitada. As regras de trabalho estão em [AGENTS.md](AGENTS.md).

## Contribuindo

Contribuições são bem-vindas. Leia [CONTRIBUTING.md](CONTRIBUTING.md) para preparar o ambiente, rodar
os testes e entender o checklist de PR. Antes de começar, veja também [AGENTS.md](AGENTS.md) e
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Licença

Distribuído sob a [licença MIT](LICENSE). Você pode usar, copiar, modificar e redistribuir o
software, inclusive em projetos comerciais, desde que mantenha o aviso de copyright.
