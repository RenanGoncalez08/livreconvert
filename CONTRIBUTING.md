# Como contribuir com o LivreConvert

Obrigado pelo interesse! Antes de começar, leia [AGENTS.md](AGENTS.md) (regras de trabalho) e
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (estrutura, contratos e endpoints).

## Preparando o ambiente

Requisitos: Python ≥ 3.10. LibreOffice é opcional (só para conversões Office ↔ PDF).

### Com uv (recomendado)

```bash
uv venv
uv pip install -e ".[dev]"
```

### Com pip

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

### LibreOffice (opcional)

Sem ele, os testes marcados com `needs_libreoffice` são pulados automaticamente.

- Debian/Ubuntu: `sudo apt-get install --no-install-recommends libreoffice-writer`
- Windows/macOS: instale o LibreOffice pelo site oficial e garanta que `soffice` esteja no PATH.

### Docker (opcional)

```bash
docker compose up --build
# depois acesse http://localhost:8000
```

## Rodando os testes e o lint

```bash
python -m pytest -q                              # suíte inteira
python -m pytest -q -m needs_libreoffice         # só os que precisam do LibreOffice
ruff check src tests                             # lint
```

A suíte deve estar verde antes de você abrir um PR. O CI roda os mesmos comandos em Linux e
Windows, com Python 3.10 e 3.13.

## Regra "sempre para frente"

Todo bug corrigido ganha:

1. um **teste de regressão** em `tests/regression/test_bug_<NNN>_<slug>.py`, marcado com
   `@pytest.mark.regression`. Escreva o teste primeiro, veja-o falhar, depois corrija e veja-o passar;
2. uma **linha em `docs/BUGS.md`** apontando para esse teste.

Testes de regressão **nunca são apagados nem enfraquecidos**. Se um deles quebrar, o código está
errado, não o teste.

## Como adicionar uma nova ferramenta

1. **Função em `src/livreconvert/tools/`**: recebe `bytes` (ou `list[bytes]`) e parâmetros com padrões
   sensatos, e devolve `bytes` (ou `list[tuple[str, bytes]]`). Sem gravar em disco fora de diretórios
   temporários e sem rede. Erros esperados usam as exceções de `livreconvert.core.errors`.
2. **Testes unitários** em `tests/unit/` cobrindo caminho feliz, entradas inválidas e limites.
   Gere os arquivos de exemplo nas fixtures de `tests/conftest.py` (sem binários no repositório).
3. **Endpoint** em `src/livreconvert/api/app.py`, seguindo o padrão de `multipart/form-data` já usado.
4. **Entrada no catálogo** em `src/livreconvert/api/catalog.py`, para que o frontend monte a tela sozinho.
5. **Teste de API** em `tests/api/` que chama o endpoint com `TestClient`.
6. Atualize a tabela de endpoints em `docs/ARCHITECTURE.md`.

## Checklist do PR

O template de PR traz a lista completa. Em resumo:

- [ ] `ruff check src tests` e `pytest -q` passam
- [ ] código novo tem testes
- [ ] adicionei teste de regressão se corrigi um bug (e a linha em `docs/BUGS.md`)
- [ ] não apaguei nem enfraqueci testes de regressão
- [ ] dependências novas são compatíveis com MIT (sem PyMuPDF/AGPL no núcleo)
- [ ] mudei só o que a tarefa pedia

## Licença

Ao contribuir, você concorda que sua contribuição será publicada sob a licença MIT do projeto.
