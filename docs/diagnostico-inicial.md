# Diagnóstico inicial

## Evidências de código
O original contém Python 3.11/Flask/SQLAlchemy/bcrypt/JWT, Java 21/Spring Boot 3.4.1/JPA/gRPC, PHP/Laravel 12 e Node.js/amqplib/nodemailer. A infraestrutura define MySQL 8 e RabbitMQ, sem Mosquitto implementado.

| Componente | Fluxo e porta original | Situação observada |
|---|---|---|
| Usuários | REST 5000 → TCP 5001 → `app_users` | CRUD e login existentes; chave JWT fixa, cadastro público aceita admin, atualização permite qualquer usuário autenticado |
| Agendamento | HTTP 8080 → gRPC 9090 → `consultas`/`horarios` | gRPC realmente chamado; sem autorização ou animais; permite inventar horários, sem lock concorrente |
| Pagamentos | Laravel HTTP 8000 → `payloads` | Pagamento simulado e callback existentes; endpoints públicos, falhas HTTP ignoradas, cancelamento não libera horário por regra centralizada |
| Notificações | AMQP 5672 → Node.js → SMTP | Exchange `notificacoes_exchange`, routing key `sd/notificacoes`; fila exclusiva efêmera e confirmação mesmo após falha SMTP |
| Banco | MySQL 3306 `consultamedica` | Banco compartilhado; schemas criados por SQLAlchemy, Hibernate e migrations Laravel |

## Interfaces, testes e reutilização
Não há aplicação web de gestão no original: Flask e Spring expõem APIs; Laravel conserva a página padrão. Scripts CLI Python oferecem interação. Há um teste de contexto Spring, testes Laravel de exemplo e scripts de integração, sem comprovação inicial de passagem. Reutilizar modelos, protocolos, bibliotecas e separação de serviços; ampliar contratos para animais e acesso autenticado.

## Infraestrutura e configuração
Primeiro `docker compose config --quiet`: reprovado por `.env` inexistente; avisos de credenciais SMTP ausentes e atributo `version` obsoleto. Exemplo `.env` não controla várias credenciais fixadas no Compose. Docker acessível fora do sandbox. Build original tentado antes de mudanças de domínio; resultado será registrado no relatório de testes. Não havia containers ativos e nenhum recurso de outro projeto foi alterado.

Resultado recuperado: o build original falhou por incompatibilidade de `php:latest` (PHP 8.6) com pacotes do `composer.lock` limitados a PHP 8.5. Inicialização funcional original ficou bloqueada pelo build. O Docker Desktop também sofreu interrupção na primeira tentativa, recuperada por reinicialização. Na adaptação, PHP 8.3 revelou limite mínimo de PHP 8.4 de outros pacotes; a versão final compatível é PHP 8.4, sem atualizar o lockfile.

## Lacunas frente à proposta
Faltam relacionamento tutor/animal, CRUD de animais, catálogo de veterinários/serviços, agenda previamente oferecida, consulta de múltiplos agendamentos, controle de propriedade, testes de concorrência, captura local de e-mails e identidade visual veterinária. O cancelamento deve liberar o horário e cancelar/reembolsar o pagamento simulado. A relação `OneToOne` consulta/horário impede reutilizar um horário mantendo histórico de consultas canceladas.

## Referências locais
Diagrama `docs/arquitetura-veterinaria.jpeg` inspecionado: exige TCP, gRPC, HTTP, AMQP, SMTP e MySQL compartilhado. PDF da proposta localizado na raiz; mantido local e fora de novas adições ao Git.
