## O que muda

<!-- Resumo objetivo da mudança e o motivo. -->

## Como testar

<!-- Comandos ou passos para verificar. -->

## Checklist

- [ ] Li o [CONTRIBUTING.md](../CONTRIBUTING.md) e sigo as regras de [AGENTS.md](../AGENTS.md)
- [ ] `ruff check src tests` passa
- [ ] `pytest -q` passa
- [ ] Adicionei testes para código novo (`tests/unit/` ou `tests/api/`)
- [ ] adicionei teste de regressão se corrigi um bug (`tests/regression/test_bug_<NNN>_<slug>.py`, com `@pytest.mark.regression`)
- [ ] Registrei o bug em `docs/BUGS.md` (se corrigi um bug)
- [ ] Não apaguei nem enfraqueci testes de regressão existentes
- [ ] Mudei só os arquivos que a tarefa pedia (ou expliquei abaixo por que mudei outros)
- [ ] Atualizei a documentação afetada (README, `docs/ARCHITECTURE.md`) quando necessário
- [ ] Dependências novas são compatíveis com MIT (sem PyMuPDF/AGPL no núcleo)

## Observações para o revisor

<!-- Riscos conhecidos, decisões de design, o que ficou de fora. -->
