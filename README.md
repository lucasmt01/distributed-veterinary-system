# Sistema Distribuído de Consultas Veterinárias

**Clínica Viva** é a adaptação acadêmica do [distributed-medical-system](https://github.com/samuellopess03/distributed-medical-system) para a disciplina de Sistemas Distribuídos da UFC, Campus de Crateús. Reaproveita Python, Java, Laravel e Node.js para demonstrar comunicação entre serviços, persistência compartilhada e integração assíncrona.

## Funcionalidades

- Cadastro e autenticação de tutores com senha bcrypt e JWT; administração de usuários e perfis.
- Múltiplos animais por tutor, listagem e edição com controle de propriedade.
- Catálogo de veterinários, cinco serviços e horários publicados para os próximos sete dias.
- Publicação de vagas futuras pela equipe, com proteção contra sobreposição de 60 minutos.
- Agendamento, acompanhamento e cancelamento; proteção contra disputa e sobreposição de horários.
- Pagamento **simulado**, confirmação da consulta e cancelamento/estorno simulado.
- Eventos persistentes, RabbitMQ, notificações SMTP capturadas no Mailpit, retentativas e fila de mensagens inválidas.
- Interface web responsiva em português, incluindo recepção, e cliente interativo Python.

Os resultados efetivamente executados e eventuais limitações estão em [relatorio-testes.md](docs/relatorio-testes.md). Não se trata de aplicação de produção ou cobrança financeira real.

A referência acadêmica vigente é a orientação **Projeto Final (2026)** fornecida pelo grupo: pelo menos três tecnologias entre Sockets, gRPC, HTTP/REST, RMI e RabbitMQ. Esta solução usa quatro delas. Docker Compose é aceito sem penalização; Kubernetes é somente bônus. Documento e projeto no GitHub: **07/12**; apresentação e arguição: **08/12**, conforme o PDF. A [auditoria final](docs/auditoria-final.md) registra a rastreabilidade e as pendências humanas de entrega.

## Arquitetura e tecnologias

```mermaid
flowchart LR
    C[Web / Cliente Python] -->|HTTP REST| U[Flask 5000: web e API de usuários]
    U -->|TCP JSON com newline| US[Python 5001: tutores e animais]
    C -->|HTTP REST| G[Flask 8080: API de agenda]
    U -->|HTTP REST| G
    U -->|HTTP REST: proxy web| P
    G -->|gRPC / protobuf / HTTP2| A[Java 9090: vagas e consultas]
    A -->|HTTP REST: validar JWT em users/verify-token| U
    C -->|HTTP REST| P[Laravel 8000: pagamentos simulados]
    P -->|HTTP REST: validar JWT em users/verify-token| U
    A -->|HTTP REST| P
    P -->|HTTP callback via gateway gRPC| G
    US -->|SQL| DB[(MySQL 3306: clinica_veterinaria)]
    A -->|SQL| DB
    P -->|SQL| DB
    US -->|AMQP| R[RabbitMQ 5672: filas duráveis e retry]
    A -->|AMQP| R
    P -->|AMQP| R
    R -->|AMQP: entrega| N[Node 3003: consumidor e e-mails]
    N -->|AMQP: ACK e retry| R
    N -->|SMTP| M[Mailpit 1025: SMTP / 8025: captura]
    S[Job Python: seed e testes] -->|HTTP REST| U
    S -->|HTTP REST| G
    S -->|HTTP REST| P
    S -->|SQL: vagas do seed e verificações| DB
```

O gRPC principal atravessa containers e linguagens **Python → Java**. O Java valida o JWT por HTTP na API de usuários, que consulta o serviço TCP; pagamentos também utiliza essa API para autorizar o acesso do tutor. O gateway REST Java original foi preservado internamente; a entrada pública de agendamento é o gateway Python. TCP e gRPC ficam disponíveis somente na rede Docker. RabbitMQ é o broker implementado. Detalhes, mensagens, tabelas e consistência: [arquitetura.md](docs/arquitetura.md).

## Executar no Windows / PowerShell 5.1

Pré-requisitos: Git e Docker Desktop iniciado com engine Linux/Compose v2. Não é necessário instalar Python, PHP, Maven ou Node.js no host. Reserve memória para os containers; a JVM usa no máximo 384 MB de heap.

```powershell
git clone https://github.com/lucasmt01/distributed-veterinary-system.git
Set-Location distributed-veterinary-system
Copy-Item .env.example .env  # somente na primeira execução
.\iniciar-sistema.ps1
```

O script valida a configuração, constrói imagens, aguarda os serviços e popula dados fictícios. Não para outros projetos nem remove volumes. Após o primeiro build:

```powershell
.\iniciar-sistema.ps1 -SemBuild
```

Alternativa manual:

```powershell
docker compose config --quiet
$env:COMPOSE_PARALLEL_LIMIT = '1'
docker compose build
docker compose up -d
docker compose logs app-scripts
docker compose ps -a
```

`app-scripts` é um job de seed: **Exited (0)** indica sucesso. Para repopular horários futuros, sem duplicar usuários/animais/horários ou reabrir reservas:

```powershell
docker compose run --rm app-scripts python init_system.py
```

O bootstrap de administrador só ocorre com `SEED_DEMO=true`. O seed usa a senha `DEMO_PASSWORD`; alterar essa variável não modifica senhas de contas que já existem.

## Acessos e configuração

| Endereço padrão | Finalidade |
|---|---|
| http://localhost:5000 | Interface web e API de usuários/animais |
| http://localhost:8080 | API de agendamento Python → gRPC Java |
| http://localhost:8000 | API de pagamentos simulados |
| http://localhost:8025 | E-mails capturados pelo Mailpit |
| http://localhost:15672 | RabbitMQ Management |
| `127.0.0.1:3306` | MySQL para inspeção local |
| `127.0.0.1:5672` | AMQP para demonstração |
| `usuario-service:5001` | TCP interno |
| `agendamento:9090` | gRPC interno |
| `mailpit:1025` | SMTP interno |

Os acessos publicados são limitados ao loopback do host. Portas configuráveis no `.env`: `WEB_PORT`, `SCHEDULING_PORT`, `PAYMENTS_PORT`, `MYSQL_PORT`, `AMQP_PORT`, `RABBITMQ_UI_PORT`, `MAILPIT_PORT`.

O exemplo contém todas as variáveis do Compose: credenciais fictícias de MySQL/RabbitMQ, `JWT_SECRET`, `INTERNAL_SERVICE_TOKEN`, `APP_KEY`, `SEED_DEMO`, `DEMO_PASSWORD` e SMTP. O banco padrão é `clinica_veterinaria`. Volumes `veterinaria_mysql_veterinaria`, `veterinaria_rabbitmq_veterinaria` e `veterinaria_mailpit_veterinaria` persistem entre reinicializações. Dados do banco médico anterior não são migrados automaticamente. Não execute `down -v` para reiniciar.

SMTP externo: configure `EMAIL_HOST`, `EMAIL_PORT` (587 para STARTTLS, 465 para TLS implícito), `EMAIL_SECURE`, `EMAIL_USER`, `EMAIL_PASS`, `EMAIL_FROM` no `.env`, e recrie apenas `notificacoes`. Deixe `EMAIL_USER`/`EMAIL_PASS` vazios para Mailpit. Não versione `.env` nem use credenciais pessoais na demonstração. Caracteres reservados em credenciais AMQP precisam de percent encoding na URL; o exemplo usa valores simples.

## Dados fictícios

Senha de todas as contas de demonstração: **`DemoVet123!`**, salvo configuração diferente em `DEMO_PASSWORD`.

| E-mail | Perfil |
|---|---|
| `tutor@example.test` | Tutor de Luna (cachorro), Nino (gato), Pipoca (ave) |
| `outro.tutor@example.test` | Tutor de Amora (coelho) |
| `admin@example.test` | Administração |
| `recepcao@example.test` | Recepção, seleciona o tutor para atender |
| `helena@example.test`, `andre@example.test` | Veterinários de demonstração |

Serviços: consulta clínica geral (R$ 150), vacinação (R$ 80), consulta dermatológica (R$ 180), avaliação odontológica (R$ 160), retorno (R$ 60). São preços fictícios; cada vaga tem um serviço definido. Os pagamentos levam alguns segundos para aparecer, porque a integração é recuperável e executada após o commit.

RabbitMQ: usuário `admin`, senha `rabbit_demo_123` no exemplo. MySQL: usuário `veterinaria`, senha `veterinaria_demo_123`. Use os valores do seu `.env` se diferentes.

## Testes e cliente

```powershell
docker compose run --rm app-scripts python test_veterinary.py
docker compose run --rm app-scripts python veterinaria.py
docker compose exec pagamentos php artisan test
```

A suíte de integração usa contas únicas `@example.test`, verifica contratos reais, autorização, concorrência, pagamento, cancelamento, e-mail e DLQ. Grava `test-results/integration.json` no host. Não utiliza mocks. Os dois testes Laravel originais são exemplos e não substituem a integração. Consulte a evidência e os procedimentos de falhas/persistência no [relatório de testes](docs/relatorio-testes.md). Scripts médicos antigos são históricos e não representam o novo contrato; use `veterinaria.py`.

Os testes criam registros identificáveis, sem removê-los. Para preservar a apresentação, prefira o projeto separado `veterinaria-teste`:

```powershell
docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml up -d --build --wait db rabbitmq mailpit notificacoes pagamentos usuario-service usuario-interface agendamento agendamento-interface
docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml run --rm --build --no-deps app-scripts python init_system.py
docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml run --rm --no-deps app-scripts python test_veterinary.py
docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml run --rm --no-deps app-scripts python audit_retest.py
```

Esse ambiente usa web **5002**, agenda **8082**, pagamentos **8002**, Mailpit **8026**, RabbitMQ **15673**, MySQL **3307** e volumes próprios. O SMTP de teste é fixado no Mailpit pelo override. Resultados ficam em `test-results/auditoria/`. Não execute suites simultâneas na mesma base. A auditoria extra recusa execução sem a configuração isolada.

Playwright reproduzível (Node.js necessário somente para os testes no host):

```powershell
Push-Location scripts
npm.cmd ci
npx.cmd playwright install chromium
Pop-Location
$env:WEB_URL = 'http://localhost:5002'
$env:RESULTS_DIR = Join-Path (Get-Location) 'test-results/auditoria'
node scripts/test_ui.cjs
node scripts/audit_ui.cjs
```

`CHROME_PATH` é opcional para usar um navegador já instalado. O lockfile está em `scripts/`; nenhum teste depende de `tmp/` ou de um caminho do computador de origem. Resultados e limites da auditoria estão em [auditoria-final.md](docs/auditoria-final.md).

## Apresentação sem dados de testes

```powershell
.\preparar-apresentacao.ps1
# Depois do primeiro build:
.\preparar-apresentacao.ps1 -SemBuild
```

Cria o projeto **veterinaria-apresentacao**, independente da instalação principal e dos testes: web **http://localhost:5003**, agenda **8083**, pagamentos **8003**, Mailpit **8027**, RabbitMQ **15674**, MySQL **3308**. Somente o seed é executado, com seis contas fictícias, quatro animais e vagas futuras. Não execute testes nessa instalação. Na primeira execução não há registros de testes; nas seguintes os dados da própria apresentação são preservados. O script nunca limpa registros/volumes e força SMTP local. Volumes já existentes não são substituídos. Para parar somente essa instalação:

```powershell
docker compose --env-file .env.apresentacao.example -p veterinaria-apresentacao -f docker-compose.yml -f compose.apresentacao.yml stop
```

## Operação e estrutura

```powershell
docker compose logs --tail 100
docker compose logs -f agendamento notificacoes pagamentos
docker compose restart usuario-service agendamento notificacoes
docker compose stop
docker compose start
docker compose down  # preserva volumes
```

Se uma porta estiver ocupada, altere o respectivo `*_PORT` no `.env`. Se o engine estiver inacessível, inicie o Docker Desktop. Em falha de build, consulte o primeiro erro: o PHP foi fixado em 8.4 para respeitar o `composer.lock`. Build Java usa Maven da imagem e não depende de cache local do host. Filas de retry/DLQ podem ser inspecionadas no painel RabbitMQ.

| Diretório | Responsabilidade |
|---|---|
| `servico-usuario/` | TCP Python, modelos de tutores/animais, Flask, HTML/CSS/JS |
| `servico-agendamento/` | Spring/JPA, protobuf, gRPC Java e gateway Python |
| `servico-pagamentos/` | Laravel, migrations, pagamentos e eventos persistidos |
| `servico-notificacoes/` | Consumidor AMQP e remetente SMTP |
| `scripts/` | Seed, cliente e testes de integração |
| `docs/` | Diagnóstico, arquitetura, adaptação, testes, demonstração e progresso |

Roteiro para apresentação: [roteiro-demonstracao.md](docs/roteiro-demonstracao.md). Estado persistente das atividades: [PROGRESSO.md](docs/PROGRESSO.md). Documentos históricos `IMPLEMENTACAO.md` e `MUDANCAS.md` descrevem o projeto de origem; prevalecem este README e `docs/`.

## Equipe e divisão de atividades

| Integrante | Função e responsabilidades |
|---|---|
| Francisco Jefferson Lima de Miranda | Validação funcional, execução de testes manuais e identificação de inconsistências nos fluxos do sistema. |
| Lucas Eduardo Mota | Desenvolvimento e adaptação veterinária, implementação de funcionalidades, integração entre serviços, infraestrutura Docker, automação de testes e correções técnicas. |
| Lucas Lima Cavalcante | Documentação, elaboração dos slides e organização do roteiro da apresentação acadêmica. |
| Samuel Lopes de Sousa | Apoio técnico à arquitetura distribuída, revisão dos mecanismos de comunicação e validação das integrações. |
| Thiago Soares Vasconcelos | Product Owner (PO): definição de requisitos, organização do escopo, regras de negócio e elaboração do diagrama de arquitetura. |

A divisão foi informada pelo grupo, que também informou a conclusão da validação manual. O acompanhamento distingue as entregas já disponíveis das atividades de fechamento, sem presumir autoria individual de cada teste ou alteração.

| Responsável | Entregas disponíveis e verificadas | Atividades previstas para fechamento |
|---|---|---|
| Francisco Jefferson Lima de Miranda | Validação manual do projeto informada pelo grupo; inconsistências apontadas investigadas e retestadas. | Conferência do registro das validações e preparação da apresentação desses resultados. |
| Lucas Eduardo Mota | Adaptação veterinária, funcionalidades, integrações, Docker, automação de testes e correções validadas localmente. | Revisão do diff e preparação da publicação final após decisão do grupo. |
| Lucas Lima Cavalcante | Documentação técnica e roteiro de demonstração disponíveis. | Elaboração/revisão dos slides e organização do ensaio. |
| Samuel Lopes de Sousa | Arquitetura, protocolos e integrações conferidos na auditoria, como base para a revisão técnica. | Revisão final das integrações e preparação das explicações dos protocolos. |
| Thiago Soares Vasconcelos | Requisitos, regras de negócio e diagrama de arquitetura fornecidos pelo grupo. | Conferência final do escopo e dos critérios de aceitação. |

Todos os integrantes participam da revisão final, do ensaio, da apresentação e da arguição de 08/12. Os estados acima descrevem artefatos do projeto e a divisão informada; não constituem medição de horas ou auditoria de autoria individual. Matrículas e documentos acadêmicos com dados pessoais permanecem fora do repositório público.

## Limites e créditos

O PDF médico de 2025.2 é uma referência histórica e não define os requisitos vigentes. A orientação de 2026 não exige RMI adicional nem cliente assinante AMQP independente. A aplicação segue o diagrama veterinário: TCP/gRPC/HTTP/AMQP/SMTP. Não há prontuário, estoque, cobrança real, recuperação de senha, TLS interno ou operação em múltiplas réplicas dos workers. Eventos têm entrega ao menos uma vez; uma interrupção entre envio e confirmação pode duplicar notificações. Admin e recepção publicam vagas em **Equipe e tutores**; não há edição/exclusão da vaga já publicada, apenas reserva e liberação pelo fluxo de consulta.

Créditos preservados ao projeto original de [samuellopess03/distributed-medical-system](https://github.com/samuellopess03/distributed-medical-system) e seus colaboradores. Este fork está em [lucasmt01/distributed-veterinary-system](https://github.com/lucasmt01/distributed-veterinary-system). Nenhum documento acadêmico com dados pessoais deve ser adicionado ao Git.
