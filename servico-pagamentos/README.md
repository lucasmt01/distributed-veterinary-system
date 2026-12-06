# Pagamentos veterinários simulados — Laravel

Execute pelo [Compose principal](../README.md). PHP 8.4 respeita o `composer.lock`. O startup aplica migrations, inicia o worker de eventos e serve HTTP com `--no-reload`, preservando as variáveis fornecidas pelo Compose e habilitando workers PHP. Não há integração financeira externa.

| Endpoint | Autorização e efeito |
|---|---|
| `POST /api/payloads` | `X-Service-Token`; criação idempotente por `agendamento_id` |
| `GET /api/payloads/{id}` | JWT do tutor proprietário ou equipe |
| `POST /api/payloads/{id}/pay` | JWT autorizado; quita simulação e confirma consulta via HTTP → gRPC |
| `POST /api/payloads/by-appointment/{id}/cancel` | Credencial interna; cancela pendente ou estorna quitado |
| `GET /up` | Saúde Laravel |

Contrato de criação: `agendamento_id`, `total`, `payment_method= pix_simulado`, `customer_email`. Status: `pending`, `paid`, `cancelled`, `refunded`. Consulta cancelada não pode ser reativada pelo callback. Pagamentos não são excluídos fisicamente; alterações arbitrárias de status não são expostas.

Eventos são gravados em `payment_events` junto à transação. `php artisan notifications:work` publica pendências com confirmação do RabbitMQ. `payloads.agendamento_id` é único. O serviço usa o banco MySQL compartilhado e valida propriedade da consulta, sem confiar no e-mail enviado pelo cliente.

Testes Laravel originais: `docker compose exec -T pagamentos php artisan test` (dois exemplos). Validação funcional real: `docker compose run --rm --no-deps app-scripts python test_veterinary.py`. A interface de pagamentos está integrada à página Consultas em http://localhost:5000.
