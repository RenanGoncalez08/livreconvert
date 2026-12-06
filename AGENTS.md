# Regras de trabalho (humanos e agentes de IA)

Este projeto é construído em **seções**. Cada seção é implementada por agentes em paralelo
(cada um dono de arquivos próprios, sem sobreposição) e, ao final, **um agente revisor
independente** revisa, roda os testes e depura antes de a seção ser commitada.

## Papéis

| Papel | Modelo típico | Faz |
|---|---|---|
| Orquestrador / arquiteto | Opus | planeja, pesquisa, define contratos, distribui tarefas, integra, commita |
| Implementador (difícil) | Sonnet | módulos com lógica não trivial (PDF, API, frontend) |
| Implementador (simples) | Haiku | módulos diretos, bem especificados |
| Revisor / depurador | Sonnet | revisa a seção inteira, roda tudo, corrige bugs, escreve testes de regressão |

## Regras invioláveis

1. **Dono de arquivo**: só edite os arquivos que a sua tarefa lista. Precisa mudar outro? Reporte ao orquestrador.
2. **Teste junto com o código**: toda função pública nova vem com testes em `tests/unit/` (ou `tests/api/`).
3. **Sempre para frente**: todo bug corrigido ganha um teste em `tests/regression/test_bug_<NNN>_<slug>.py`,
   marcado com `@pytest.mark.regression`, e uma linha em `docs/BUGS.md`. **Testes de regressão nunca são
   apagados nem enfraquecidos.** Se um quebrar, o código está errado, não o teste.
4. **Suite verde antes de entregar**: `python -m pytest -q` deve passar inteiro (testes que precisam de
   LibreOffice são pulados automaticamente quando ele não existe).
5. **Erros esperados** usam as exceções de `livreconvert.core.errors` — nunca deixe vazar exceção crua de
   biblioteca (pypdf, pikepdf, Pillow...) para o usuário.
6. **Sem arquivos binários de teste no repo**: gere entradas nas fixtures (`tests/conftest.py`).
7. **Sem rede, sem estado global**: funções de `tools/` recebem `bytes` e devolvem `bytes`
   (ou lista de `(nome, bytes)`), sem gravar em disco fora de diretórios temporários.
8. **Licenças**: só dependências compatíveis com MIT (nada de PyMuPDF/AGPL no núcleo).

## Checklist do revisor (ao fim de cada seção)

- [ ] Lê todo o código da seção contra `docs/ARCHITECTURE.md` (contratos, assinaturas, erros).
- [ ] Roda a suite inteira e tenta quebrar: arquivo vazio, corrompido, protegido por senha, 1 página,
      muitas páginas, parâmetros fora do limite, imagens RGBA/CMYK/paleta, unicode em texto.
- [ ] Para cada bug achado: escreve o teste de regressão **primeiro** (vermelho), corrige, vê verde.
- [ ] Registra os bugs em `docs/BUGS.md`.
- [ ] Relata: bugs achados/corrigidos, testes adicionados, riscos que ficaram.

## Rodando

```bash
uv venv && uv pip install -e ".[dev]"
python -m pytest -q
```
