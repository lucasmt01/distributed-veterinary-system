# Arquitetura veterinária

O diagrama Mermaid e os acessos estão no README. Há quatro serviços de domínio, dois gateways Python, MySQL compartilhado, RabbitMQ, Mailpit e um job de seed/cliente. Cada componente executável possui Dockerfile. A rede e volumes usam o projeto Compose `veterinaria`.

## Comunicação efetiva

1. Navegador e cliente Python usam HTTP/JSON. A interface web é servida pelo gateway de usuários; seus proxies encaminham agendamento e pagamentos, mantendo a mesma origem no navegador.
2. O gateway de usuários abre socket para `usuario-service:5001`. Protocolo: um JSON por conexão terminado em LF, até 1 MiB, resposta JSON/LF. `action`, `data` e `token` estruturam a requisição. O servidor valida autenticação e propriedade; fragmentação TCP não é interpretada como fim de mensagem.
3. O gateway de agendamento Python gera stubs de `agendamento.proto` no build e chama o servidor Java em `agendamento:9090`, usando gRPC/HTTP2. Agenda, horários, catálogo, listagem, consulta, cancelamento e confirmação passam por RPCs reais. Token é parte explícita de cada operação protegida; o Java valida pela API de usuários, que utiliza TCP. O servidor gRPC impede contornar a autorização pelo acesso direto ao protocolo.
4. O worker Java envia HTTP ao Laravel para criar ou cancelar pagamento. Laravel chama o gateway Python, que usa gRPC para confirmar a consulta; credencial interna distinta do JWT protege callbacks e criação de pagamentos.
5. Os três produtores publicam mensagens JSON na topic exchange durável `notificacoes_exchange`, routing key `sd/notificacoes`, por AMQP. Contrato comum: `email`, `assunto`, `mensagem`; pagamentos acrescentam identificadores de consulta/pagamento e evento. Todas as mensagens de consultas identificam o agendamento.
6. Node.js consome a fila durável `notificacoes.veterinaria` e envia e-mail SMTP. Mailpit captura localmente. Falhas transitórias retornam pela fila `.retry` com TTL de 5 segundos; após cinco retentativas vão para `.dead`. JSON inválido vai diretamente para `.dead`. O ACK acontece após envio bem-sucedido ou publicação confirmada na fila de retry. Broker indisponível dispara reconexão.

O gateway Java REST original permanece interno e utiliza os mesmos contratos gRPC. O caminho público padrão utiliza Python → Java para atender ao requisito de interoperabilidade entre linguagens.

## Dados e concorrência

| Tabelas | Responsável |
|---|---|
| `app_users`, `animais`, `user_notifications` | SQLAlchemy/Python |
| `horarios`, `consultas`, `integration_tasks` | Hibernate/Java |
| `payloads`, `payment_events`, migrations Laravel | Laravel/PHP |

`animais.tutor_id` referencia `app_users`. A consulta guarda tutor, animal, veterinário, serviço, horário e status. O Java consulta usuários/animais no banco compartilhado para validar existência, perfil ativo e propriedade. Esse compartilhamento é deliberado e compatível com a proposta; alterações de schema exigem coordenação.

Uma vaga única por veterinário/data-hora é publicada previamente. Agendar bloqueia a linha do veterinário (`FOR UPDATE`) e a vaga, verifica sobreposição de 60 minutos e marca a vaga ocupada na mesma transação da consulta. Não cria horários solicitados arbitrariamente. Relação consulta/horário é muitos-para-um para manter consultas canceladas e permitir nova reserva. Cancelar preserva a consulta, libera a vaga e persiste tarefa de integração. Datas usam horário local de Fortaleza, ISO sem offset nos contratos.

A equipe também publica novas vagas na interface ou em `POST /api/agendamentos/horarios`; o gateway encaminha `PublicarHorario` por gRPC. Apenas admin/recepção, veterinário ativo, serviço do catálogo e data futura são aceitos. Publicação bloqueia o veterinário e impede vagas a menos de 60 minutos uma da outra. Não existe edição/exclusão de vagas publicadas nesta versão.

`integration_tasks` é gravada na transação do agendamento/cancelamento/confirmação. O worker, em uma única instância, executa as integrações na ordem, repete tarefas com falha e marca sucesso. `payloads.agendamento_id` é único: repetir criação não duplica pagamento. Cancelamento de pagamento pendente vira `cancelled`; pagamento quitado vira `refunded` (simulado). O callback não pode reativar uma consulta cancelada. O estado converge após falhas temporárias; não existe transação distribuída atômica entre HTTP, MySQL e RabbitMQ.

Pagamentos persistem eventos em `payment_events` na transação das alterações. Após a auditoria, usuários também persistem `user_notifications` na mesma transação do cadastro/edição/desativação: falhar a gravação do evento desfaz a operação. Todos os produtores repetem envios pendentes. A entrega é ao menos uma vez: uma queda entre publicação e marcação pode gerar e-mail duplicado. Não há deduplicação global nem suporte a múltiplas réplicas dos workers. O worker Java preserva a ordem global: uma falha de pagamento pode atrasar tarefas posteriores, mas não elimina eventos. É uma opção simples para uma única instância acadêmica.

## Acesso e inicialização

Cadastro público cria somente tutores. Admin cria profissionais e altera perfis; recepção consulta usuários e gerencia animais/consultas de tutores, mas não altera contas de outros funcionários. Tutor acessa apenas seus animais/consultas/pagamentos. Perfil ativo é consultado a cada validação JWT, permitindo revogação por desativação. Senhas são bcrypt, credenciais ficam no ambiente, portas públicas somente no loopback; TCP/gRPC e SMTP permanecem internos.

Compose aguarda MySQL, RabbitMQ, consumidor com filas declaradas, migrations Laravel, gateway TCP e disponibilidade gRPC antes do seed. `bootstrap_demo.py` pode criar o admin fictício; o job `init_system.py` popula os demais dados de maneira idempotente, sem reabrir horários ocupados. Healthchecks verificam dependências concretas; o endpoint HTTP do Node indica conexão AMQP, não garante conectividade SMTP.

## Diferenças de referência

O PDF **Projeto Final**, fornecido em 05/12/2026 como orientação vigente, exige ao menos três tecnologias entre Sockets, gRPC, HTTP/REST, RMI e RabbitMQ. A implementação usa quatro; SMTP complementa a entrega de e-mails. Docker Compose atende à implantação; Kubernetes é bônus opcional. RPC/RMI separado e cliente assinante AMQP constam do PDF médico de 2025.2, que permanece apenas histórico. O Node é assinante real do RabbitMQ, mas não é o cliente assinante externo desenhado no documento antigo. Não é necessário acrescentar esse cliente no escopo vigente.

O JPEG é a arquitetura proposta. O Mermaid do README representa a implementação: acrescenta gateway Python explícito para gRPC entre linguagens, proxy web para mesma origem, retorno de pagamento via gateway e tabelas de outbox. O SMTP externo do JPEG foi substituído por Mailpit local na validação; configuração externa existe, sem teste real. `users` do JPEG corresponde a `app_users` no schema reutilizado. Todas as comunicações REST/TCP/gRPC são síncronas; publicação/consumo AMQP e processamento dos outboxes são assíncronos. Portas públicas constam no README; TCP 5001, gRPC 9090 e SMTP 1025 são internos.

Consultas referenciam horário com FK; animais referenciam tutor com FK e índice. As referências de consulta a tutor/animal/veterinário e pagamento a consulta são verificadas pela aplicação, sem FK entre schemas geridos por frameworks diferentes. O pagamento possui índice único por consulta, e a vaga índice único veterinário/data. A auditoria consultou `information_schema` e verificou ausência de órfãos/associação de tutor incorreta e reservas ativas duplicadas; alterações SQL manuais podem contornar essas validações. Não se declara integridade relacional completa somente por existir o banco compartilhado.

Na interface, tutor recebe apenas animais próprios por HTTP → TCP. Admin/recepção recebem a lista global autorizada em `GET /animals` para totalizar e resolver nomes de consultas; o seletor filtra apenas a tela de animais. Veterinário usa o próprio perfil e catálogo, sem obter permissões administrativas ou acesso global aos animais. Matriz de autorização e testes em `auditoria-final.md`.
