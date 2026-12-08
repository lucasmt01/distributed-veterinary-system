"""Correlation-id da requisição atual, propagado entre serviços (HTTP → TCP → AMQP)."""
import contextvars
import uuid

REQUEST_ID = contextvars.ContextVar('request_id', default='-')


def new_request_id():
    return uuid.uuid4().hex[:16]


def clean_request_id(value):
    """Aceita só ids curtos e seguros para log/cabeçalho; caso contrário gera um novo."""
    if isinstance(value, str) and 0 < len(value) <= 64 and all(c.isalnum() or c in '-_.' for c in value):
        return value
    return new_request_id()


def log(message):
    print(f'[rid={REQUEST_ID.get()}] {message}', flush=True)
