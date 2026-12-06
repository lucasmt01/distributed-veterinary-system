# Notificações veterinárias — Node.js / AMQP / SMTP

Execute pelo [Compose principal](../README.md). Node.js consome mensagens `{email, assunto, mensagem}` da exchange `notificacoes_exchange`, routing key `sd/notificacoes`, fila durável `notificacoes.veterinaria`.

- ACK após envio SMTP ou confirmação de publicação para retry.
- Falha SMTP: fila `.retry`, TTL 5 segundos, até cinco retentativas; depois `.dead`.
- Mensagem JSON inválida/contrato inválido: `.dead` imediatamente.
- Broker temporariamente indisponível: reconexão periódica; filas e mensagens persistem.
- `http://notificacoes:3003` indica conexão AMQP; SMTP é validado no início e no processamento.

SMTP padrão: `mailpit:1025`, sem autenticação. E-mails locais em http://localhost:8025. Para SMTP externo, configure `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_SECURE`, `EMAIL_USER`, `EMAIL_PASS`, `EMAIL_FROM` no `.env` da raiz. O template escapa conteúdo HTML e identifica a clínica veterinária. Nenhum e-mail real é necessário para testes.

Logs: `docker compose logs -f notificacoes`. Resultados de SMTP, AMQP, DLQ e falhas temporárias: [relatório de testes](../docs/relatorio-testes.md). A entrega é ao menos uma vez, podendo duplicar um e-mail após uma interrupção entre envio e ACK. Não há Mosquitto nesta implementação.
