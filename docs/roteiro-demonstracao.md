# Roteiro de demonstração

Orientação vigente: Projeto Final/2026. Documento e GitHub em 07/12; apresentação e arguição em 08/12. A divisão de atividades está no README e em `entrega-projeto.md`. Todos devem conhecer a solução completa e participar. Duração sugerida: 10–15 minutos, ajustável pelo professor.

## Preparação

Use `.\preparar-apresentacao.ps1` para uma instalação independente e sem dados de testes. Depois do primeiro build, `-SemBuild`. Nunca limpar volumes para apresentar. Não executar suites de teste nessa base. Endereços da apresentação: web **http://localhost:5003**, Mailpit **http://localhost:8027**, RabbitMQ **http://localhost:15674**, agenda/API **8083**, pagamentos/API **8003**. As APIs não possuem telas de gestão próprias; a web concentra a interface.

Contas fictícias: `tutor@example.test`, `outro.tutor@example.test`, `recepcao@example.test`, `admin@example.test`. Senha `DemoVet123!`. Na instalação principal, portas correspondentes são 5000/8025/15672/8080/8000; não confundir as duas bases. O seed usa os próximos sete dias e não reabre reservas. Repetir o inicializador preserva dados.

## Sequência da apresentação

1. Apresente o problema: organizar animais e consultas de uma clínica veterinária. Mostre a Clínica Viva e seus usuários: tutor, recepção, administração e profissionais do catálogo. Diferencie o reaproveitamento do projeto médico e o domínio implementado pelo grupo; preserve os créditos originais.
2. Mostre o diagrama de implementação no README e explique quatro serviços de domínio, dois gateways, banco compartilhado, broker e captura SMTP. Indique responsabilidades, setas, portas e comunicação síncrona/assíncrona.
3. Execute o inicializador da apresentação ou mostre seu resultado e `docker compose --env-file .env.apresentacao.example -p veterinaria-apresentacao -f docker-compose.yml -f compose.apresentacao.yml ps`. Explique que saúde do container não substitui os fluxos demonstrados.
4. Faça login como Marina (`tutor@example.test`), mostre Luna, Nino e Pipoca e indicadores próprios. Mostre o perfil e edite um campo fictício se desejado. Faça logout.
5. Cadastre um tutor com nome natural fictício e e-mail `apresentacao@example.test` (usar outro endereço fictício se já existir). Cadastre dois animais de espécies diferentes e edite raça/peso. Mostre que pertencem a esse tutor.
6. Em Consultas, consulte o catálogo de veterinários, serviços e preços. Escolha animal, profissional, atendimento e uma vaga futura oferecida. Confirme e mostre a consulta aguardando pagamento. Explique a transação/lock que impede duas reservas da vaga.
7. Aguarde a integração de pagamento e clique Atualizar. Abra Ver pagamento e mostre valor em reais e status pendente. Simule pagamento; a consulta fica confirmada por callback HTTP → gateway Python → gRPC Java. Não existe cobrança real.
8. Abra o RabbitMQ com as credenciais fictícias do exemplo (`admin` / `rabbit_demo_123`). Mostre exchange `notificacoes_exchange`, fila `notificacoes.veterinaria`, retry e DLQ. Observe contadores; fila vazia pode indicar consumo rápido.
9. Abra Mailpit e pesquise o destinatário fictício do tutor. Mostre boas-vindas, consulta, pagamento e confirmação, com animal, profissional, serviço e data. Explique que são e-mails capturados localmente e que SMTP externo é configurável, mas não foi validado.
10. Mostre o histórico; cancele a consulta e atualize após alguns segundos. Mostre cancelamento/estorno simulado e vaga liberada. Uma nova reserva na mesma vaga preserva o histórico cancelado. Se não for necessário, não deixe outra consulta ativa ao terminar o ensaio.
11. Entre como `outro.tutor@example.test` e mostre somente Amora e as consultas dessa conta. Os testes também alteram identificadores e verificam rejeição no backend, além de ocultar ações na web.
12. Entre como recepção: explique gestão dos tutores/animais e consultas, visão global e publicação de vaga. Entre como admin: mostre cadastro de profissional, equipe e desativação, sem desativar uma conta essencial da demonstração. Mostre que saudações e nomes de animais continuam corretos para a equipe.
13. Mostre o cliente interativo Python (`veterinaria.py`) pelo job app-scripts do projeto correto. Ele usa HTTP como o navegador; não acessa o TCP/gRPC diretamente. Não usar scripts médicos antigos como demonstração do novo contrato.
14. Mostre `test-results/auditoria/concurrency.json`: duas solicitações, 201/409 e uma linha ativa no MySQL. Explique cancelamento/reabertura e pagamentos idempotentes. Se executar a suíte ao vivo, usar exclusivamente **veterinaria-teste**, conforme README.
15. Mostre `resilience.json`, `payment-recovery.json` e os snapshots com hashes iguais após reinício. Explique retry, reconexão, tarefas persistidas e consistência eventual. A demonstração opcional de falha usa `.\scripts\audit_failures.ps1`, somente na base de testes e com restauração; não parar outros projetos, não remover volumes.
16. Encerre com os limites: workers de uma instância, entrega ao menos uma vez e possível e-mail duplicado após queda em uma janela específica, SMTP externo e produção não validados. A orientação de 2026 exige pelo menos três tecnologias; são usadas Sockets, gRPC, HTTP/REST e RabbitMQ. Kubernetes é bônus opcional, não requisito.

## Como provar cada protocolo

| Protocolo | Origem → destino | Dados e momento | Implementação | Demonstração concreta |
|---|---|---|---|---|
| HTTP/REST | Web/CLI → gateways; agenda → Laravel; Laravel → gateway de agenda | JSON, JWT ou credencial de serviço; catálogo, reserva, criar/pagar/cancelar | `servico-usuario/user_interface.py`, `servico-agendamento/gateway/app.py`, `client/PagamentoClient.java`, `Http/Controllers/PayloadController.php` | Rede do navegador e fluxo completo de reserva/pagamento/callback |
| TCP | Gateway Flask → serviço Python 5001 | JSON/LF com action/data/token no login, usuários e animais | `servico-usuario/user_interface.py` e `user_service.py` | Login/cadastro real; teste I08 envia 12 KiB fragmentados; A09 verifica erros enquadrados |
| gRPC | Gateway Python → Java 9090 | Protobuf com token e campos de vaga/consulta | `agendamento.proto`, gateway Python, `AgendamentoGrpcService.java` | Reservar/publicar/cancelar; explicar stubs gerados e comunicação entre duas linguagens |
| AMQP/RabbitMQ | Python/Java/PHP → broker → Node | Eventos JSON com destinatário, assunto e mensagem | `rabbitmq_publisher.py`, `messaging/NotificationProducer.java`, `Services/RabbitMQService.php`, `servico-notificacoes/src/rabbitmq.js` | Filas/exchange/contadores, DLQ e recuperação real após broker indisponível |
| SMTP | Consumidor Node → Mailpit 1025 | E-mail do evento após consumo AMQP | `servico-notificacoes/src/emailService.js` | E-mails capturados, conteúdo completo e retry observado com SMTP interrompido |
| SQL/persistência | Serviços → MySQL | Tutores/animais, vagas/consultas, pagamentos e eventos | SQLAlchemy, JPA, migrations Laravel | Registros preservados e hashes idênticos após reinicialização |

Caminhos Java são relativos a `servico-agendamento/src/main/java/com/sd/servico_agendamento/`; PHP a `servico-pagamentos/app/`.

## Preparação dos integrantes

| Integrante | Preparação prevista, conforme divisão do grupo |
|---|---|
| Francisco Jefferson Lima de Miranda | Revisão manual final e apresentação das validações funcionais/inconsistências corrigidas. |
| Lucas Eduardo Mota | Revisão da implementação, Docker, automação e correções; preparação da demonstração técnica. |
| Lucas Lima Cavalcante | Slides, documento e organização do roteiro/ensaio. |
| Samuel Lopes de Sousa | Revisão das integrações e explicações dos mecanismos de comunicação. |
| Thiago Soares Vasconcelos | Conferência dos requisitos, escopo, regras de negócio e diagrama. |

A implementação, testes, documentação e roteiro já têm evidências locais; elaboração/revisão de slides, fechamento manual e ensaio permanecem previstos. Confirmar a versão revisada do documento e do repositório antes de 07/12. Todos devem explicar também componentes fora da própria responsabilidade e responder à arguição de 08/12.
