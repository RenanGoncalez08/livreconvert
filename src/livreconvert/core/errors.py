"""Exceções públicas. A camada de API traduz cada uma num status HTTP."""


class LivreConvertError(Exception):
    """Base de todos os erros esperados (viram 4xx/5xx amigáveis na API)."""

    http_status = 400


class InvalidInputError(LivreConvertError):
    """Arquivo corrompido, formato errado, parâmetro inválido (HTTP 400)."""

    http_status = 400


class PasswordError(LivreConvertError):
    """PDF protegido sem senha, ou senha incorreta (HTTP 401)."""

    http_status = 401


class DependencyMissingError(LivreConvertError):
    """Ferramenta externa opcional ausente, ex.: LibreOffice (HTTP 501)."""

    http_status = 501
