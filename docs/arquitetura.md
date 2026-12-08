# Arquitetura: detalhes técnicos

Este documento complementa o diagrama e as tabelas do [documento de entrega](entrega-projeto.md). Aqui estão os contratos, a consistência dos dados e o comportamento em falhas.

## Protocolos

### Socket TCP (`usuario-interface` → `usuario-service:5001`)

- **Enquadramento:** cada mensagem é um JSON terminado em `\n`, com até 1 MiB. A resposta segue o mesmo formato. O servidor lê com `readline`, então uma mensagem dividida em vários pacotes TCP não é confundida com o fim da mensagem.
- **Requisição:** `{"action": "...", "data": {...}, "token": "<JWT>", "request_id": "..."}`.
- **Ações internas:** as que começam com `internal_` (`internal_get_user`, `internal_booking_context`, `internal_list_doctors`) também exigem `service_token`, comparado em tempo constante.
- **Conexões persistentes:** o servidor atende várias mensagens na mesma conexão e fecha conexões paradas por 30 s. O gateway mantém um *pool* de até 8 conexões. Se uma conexão reaproveitada falhar, ele tenta de novo uma vez com uma conexão nova.
- **Concorrência:** um `ThreadPoolExecutor` com até 32 *workers* (`SOCKET_MAX_WORKERS`), limitado por um semáforo. Se não houver vaga em 5 s, a resposta é `{"status": "error", "code": 503}`. O `listen(128)` define a fila de conexões pendentes.

### gRPC (`agendamento-interface` → `agendamento:9090`)

- **Contrato:** [`agendamento.proto`](../servico-agendamento/src/main/proto/agendamento.proto). Os stubs Python são gerados no build da imagem do gateway.
- **Autenticação:** o token JWT vai em cada mensagem protegida. O servidor Java valida o token sozinho, então não adianta chamar o gRPC direto para pular a autorização.
- **Balanceamento:** o Service `agendamento` é *headless* (`clusterIP: None`). O cliente usa `dns:///agendamento:9090` com `round_robin` e distribui as chamadas entre as réplicas. Um Service ClusterIP comum prenderia a conexão HTTP/2 em um único pod.
- **Rastreio:** o `x-request-id` vai na *metadata*. Um `ServerInterceptor` o coloca no `Context` e no MDC do log.

### HTTP/REST interno

| Chamada | Proteção |
|---|---|
| `agendamento` → `GET /internal/booking-context`, `/internal/users/{id}`, `/internal/veterinarios` (usuario-interface) | `X-Service-Token` |
| `agendamento` → `POST /api/payloads`, `POST /api/payloads/by-appointment/{id}/cancel` (pagamentos) | `X-Service-Token` |
| `pagamentos` → `PUT /api/agendamentos/{id}/status` (agendamento-interface → gRPC `AtualizarStatusConsulta`) | `X-Service-Token` |

Chamadas sem o token recebem 403. O teste `test_19` verifica isso.

### AMQP (RabbitMQ)

| Item | Detalhes |
|---|---|
| Publicação | Exchange *topic* durável `notificacoes_exchange`, *routing key* `sd/notificacoes`. Mensagem JSON `{email, assunto, mensagem, ...}`. Mensagens persistentes, com *publisher confirms* nos três produtores. |
| Consumo | O Node consome `notificacoes.veterinaria` com *ack* manual. O *ack* só acontece depois do envio SMTP ou da republicação confirmada em `.retry`. |
| Falha temporária | A mensagem vai para `notificacoes.veterinaria.retry` (TTL 5 s) e volta à fila principal. Depois de 5 tentativas, vai para `notificacoes.veterinaria.dead`. |
| JSON inválido | Vai direto para `.dead`. |
| Rastreio | O `request_id` vai no cabeçalho `x-request-id` e no `correlation_id`. O Node o repassa ao e-mail como cabeçalho `X-Request-ID`, visível no Mailpit. |

## Dados

| Banco (usuário MySQL) | Tabelas | Dono |
|---|---|---|
| `vet_usuarios` (`svc_usuarios`) | `app_users`, `animais`, `user_notifications` | usuario-service (SQLAlchemy) |
| `vet_agendamento` (`svc_agendamento`) | `horarios`, `consultas`, `veterinario_agenda`, `integration_tasks` | agendamento (JPA/Hibernate) |
| `vet_pagamentos` (`svc_pagamentos`) | `payloads`, `payment_events`, migrations | pagamentos (Laravel) |

- Os bancos e usuários são criados pelo Job `db-bootstrap`. Cada usuário só tem `GRANT` no próprio banco.
- Referências entre serviços (tutor e animal na consulta, consulta no pagamento) são IDs verificados pela aplicação via API. Não existe chave estrangeira entre bancos.
- A consulta guarda um *snapshot* dos nomes de tutor, animal e veterinário. O pagamento guarda um `contexto` com os dados necessários para os e-mails. Assim, nenhum serviço precisa ler o banco de outro para montar suas respostas.

## Concorrência na agenda

- **Agendar:** numa única transação, o serviço:
  - bloqueia a linha do veterinário em `veterinario_agenda` (`INSERT IGNORE` + `SELECT … FOR UPDATE`) e a vaga;
  - verifica se há sobreposição de 60 min;
  - marca a vaga como ocupada;
  - grava a consulta e as tarefas de integração.
- **Publicar vaga:** usa o mesmo bloqueio e rejeita vagas a menos de 60 min de outra.
- **Cancelar:** preserva a consulta, libera a vaga e grava a tarefa de cancelar o pagamento.

## Outbox e workers

Os três serviços usam *transactional outbox*: o evento é gravado na mesma transação da alteração. Um worker o processa depois.

| Serviço | Tabela | Worker |
|---|---|---|
| Usuários | `user_notifications` | *thread* no `usuario-service` (2 réplicas) |
| Agendamento | `integration_tasks` | `IntegrationWorker` `@Scheduled` (2 réplicas) |
| Pagamentos | `payment_events` | Deployment `pagamentos-worker` (2 réplicas) |

Comportamento comum:

1. **Reserva:** `SELECT … FOR UPDATE SKIP LOCKED` seguido de um `UPDATE` que grava um *lease* (`locked_until`, 60 s) e passa o status para `PROCESSING`. Duas réplicas nunca pegam a mesma tarefa. Se a réplica morrer, o *lease* expira e outra assume.
2. **Ordem:** no agendamento e nos pagamentos, uma tarefa só é reservada se não houver uma anterior pendente **da mesma consulta ou pagamento** (`NOT EXISTS`). Uma consulta com problema não trava as demais.
3. **Falha:** `attempts++` e `next_attempt_at = agora + min(60, 2^tentativas)` segundos. Erros permanentes (4xx exceto 408/429) e tarefas que esgotam as tentativas vão para `FAILED`, com `last_error` preenchido.
4. **Garantia:** entrega *at-least-once*. Uma queda entre publicar e marcar `DONE` pode repetir um e-mail. As operações de pagamento são idempotentes: há um índice único em `payloads.agendamento_id` e o `store` usa `firstOrCreate`.

O `pagamentos-worker` tem uma *liveness probe* que verifica se o arquivo de *heartbeat* (`/tmp/outbox-heartbeat`) tem menos de 30 s. Se o laço travar, o Kubernetes reinicia o pod.

## Saga do pagamento

1. Uma transação local marca o pagamento como `paid` e grava dois eventos: a notificação e `confirm_appointment`.
2. Depois do *commit*, a API tenta confirmar a consulta na hora (`dispatchNow`). O resultado é devolvido ao usuário em `consulta_confirmada`.
3. Se o agendamento estiver fora do ar, o `pagamentos-worker` repete a confirmação (até 20 tentativas).
4. Se o agendamento recusar (400, 404 ou 409, por exemplo porque a consulta foi cancelada), ou se as tentativas acabarem, a **compensação** passa o pagamento para `refunded` e envia um e-mail de estorno.

Não existe transação distribuída (2PC). O sistema converge para um estado consistente por meio de retentativas e compensação.

## Autenticação

- O `usuario-service` assina o JWT com **RS256**. A chave privada fica no Secret `veterinaria-jwt`, gerado pelo `iniciar-k8s.ps1` com [`gerar_chaves_jwt.py`](../servico-usuario/gerar_chaves_jwt.py), e nunca vai para o Git.
- O agendamento (Java, `SHA256withRSA`) e os pagamentos (PHP, `openssl_verify`) validam o token com a chave pública, conferindo `alg`, `iss` e `exp`. Eles não dependem do serviço de usuários para autenticar.
- **Trade-off:** desativar uma conta bloqueia na hora o serviço de usuários, que consulta o banco. Nos outros serviços, o bloqueio só vale quando o token expira (`JWT_TTL_HOURS`, 2 h).
- **Perfis:**
  - o tutor só acessa os próprios animais, consultas e pagamentos;
  - a recepção atende qualquer tutor;
  - a administração também gerencia contas.

## Observabilidade

- O `X-Request-ID` nasce no navegador (ou no gateway, se não vier). Os logs de todos os serviços o mostram como `rid=...`.
- As mensagens de erro da interface também mostram o id.
- Para seguir uma requisição: `kubectl -n veterinaria logs -l app=agendamento --prefix | Select-String <rid>`.

## Relação com o diagrama proposto

O arquivo [`arquitetura-veterinaria.jpeg`](arquitetura-veterinaria.jpeg) é o desenho inicial do grupo. Os diagramas Mermaid do [documento de entrega](entrega-projeto.md) mostram a implementação atual. Diferenças:

- gateway Python explícito para o gRPC entre linguagens;
- proxy web para usar uma única origem;
- banco por serviço;
- outbox;
- Mailpit no lugar de SMTP externo durante a demonstração.
