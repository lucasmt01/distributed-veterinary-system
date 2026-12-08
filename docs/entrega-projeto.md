# Projeto Final — Clínica Viva: Sistema Distribuído de Consultas Veterinárias

**Universidade Federal do Ceará — Campus de Crateús**
**Disciplina:** Sistemas Distribuídos  **Professor:** Anderson Almada
**Entrega:** 07/12  **Apresentação e arguição oral:** 08/12
**Repositório:** <https://github.com/lucasmt01/distributed-veterinary-system>

**Equipe:** Francisco Jefferson Lima de Miranda, Lucas Eduardo Mota, Lucas Lima Cavalcante, Samuel Lopes de Sousa, Thiago Soares Vasconcelos.

---

## Atendimento aos requisitos

| Requisito do enunciado | Como foi atendido |
|---|---|
| 1. Arquitetura de microsserviços | 4 serviços de domínio independentes (Usuários, Agendamento, Pagamentos, Notificações), cada um com linguagem, processo, imagem Docker e **banco de dados próprios**, mais 2 gateways HTTP. |
| 2. Pelo menos três tecnologias de comunicação | **Quatro** usadas: **Sockets TCP**, **gRPC**, **HTTP/REST** e **RabbitMQ (AMQP)**. SMTP complementa o envio de e-mails. |
| 3. Implantação (Docker Compose ou Kubernetes) | **Kubernetes** (namespace `veterinaria`): Deployments, Services, ConfigMap, Secret, PVCs e Jobs em [`k8s/`](../k8s). Concorre ao **bônus de 0,5**. |
| 4. Funcionamento integrado | Um agendamento atravessa todas as tecnologias: HTTP → gRPC → HTTP → AMQP → SMTP (fluxo na seção 2.4). Há uma suíte de integração sem mocks: [`scripts/test_veterinary.py`](../scripts/test_veterinary.py). |

---

## 4.1 Descrição da aplicação

### Objetivos

A **Clínica Viva** organiza o atendimento de uma clínica veterinária: cadastro de tutores e animais, publicação de horários, agendamento, pagamento e cancelamento de consultas, e aviso por e-mail em cada etapa.

O objetivo acadêmico é mostrar na prática conceitos de sistemas distribuídos:

- divisão de responsabilidades entre serviços em linguagens diferentes;
- comunicação síncrona e assíncrona;
- consistência eventual sem transação distribuída (*outbox* e *saga*);
- tolerância a falhas (retentativas, fila de mensagens inválidas, compensação);
- escala horizontal com várias réplicas;
- implantação orquestrada em Kubernetes.

### Principais funcionalidades

- **Contas e autenticação**
  - Cadastro de tutor e login com senha protegida por bcrypt.
  - Token **JWT assinado com RS256**.
  - Perfis de tutor, veterinário, recepção e administração.
- **Animais**
  - Cada tutor pode ter vários animais (cão, gato, ave, coelho…).
  - Cada um só vê e edita os próprios animais.
- **Catálogo e agenda**
  - Veterinários, cinco serviços com preço e horários publicados pela equipe.
  - Duas vagas do mesmo veterinário não podem ficar a menos de 60 minutos uma da outra.
- **Agendamento**
  - O tutor reserva uma vaga para um animal.
  - O sistema impede reserva duplicada mesmo com pedidos simultâneos.
- **Pagamento simulado**
  - Uma cobrança é criada automaticamente para a consulta.
  - Pagar confirma a consulta.
  - Se a consulta já tiver sido cancelada, o pagamento é **estornado automaticamente**.
- **Cancelamento:** libera a vaga, mantém o histórico e cancela ou estorna o pagamento.
- **Notificações:** e-mail de boas-vindas, agendamento, pagamento e cancelamento, que podem ser vistos no Mailpit.
- **Rastreabilidade:** cada ação recebe um `X-Request-ID`, que aparece nos logs de todos os serviços e no cabeçalho do e-mail gerado.
- **Interfaces:** web responsiva em português (tutor, recepção e administração) e cliente de linha de comando em Python.

### Usuários e sistemas que utilizam a solução

| Ator | Uso |
|---|---|
| **Tutor** | Cadastra-se, cadastra animais, agenda, paga, cancela e acompanha o histórico. |
| **Recepção** | Atende tutores: seleciona o tutor e agenda ou cancela por ele; publica vagas. |
| **Administração** | Gerencia contas e perfis (inclusive desativação) e publica vagas. |
| **Veterinário** | Aparece no catálogo e tem horários e consultas vinculados ao seu perfil. |
| **Sistemas internos** | Os serviços conversam entre si por APIs internas protegidas por `X-Service-Token`. O Job de *seed* popula dados de demonstração. O Mailpit (ou um SMTP real) recebe os e-mails. |

### Telas

| Agendamento | Pagamento |
|---|---|
| ![Agendamento](evidencias/05-agendamento.png) | ![Pagamento](evidencias/06-pagamento.png) |
| **Painel administrativo** | **Equipe e publicação de vagas** |
| ![Painel administrativo](evidencias/07-dashboard-administrativo.png) | ![Equipe e vagas](evidencias/08-equipe-horarios.png) |

Todas as capturas estão em [`docs/evidencias`](evidencias/).

---

## 4.2 Arquitetura da solução

### 4.2.1 Diagrama de componentes e comunicação

Cada seta indica o **sentido da requisição ou mensagem** e o **rótulo diz a tecnologia** usada. Linhas cheias são comunicação síncrona; linhas tracejadas são assíncronas (RabbitMQ).

```mermaid
flowchart LR
    subgraph Clientes
        WEB["Navegador<br/>(HTML/CSS/JS)"]
        CLI["Cliente CLI Python"]
    end

    subgraph K8S["Cluster Kubernetes — namespace veterinaria"]
        UI["usuario-interface<br/>Gateway Flask :5000<br/>web + API de usuários"]
        US["usuario-service<br/>Python, servidor Socket TCP :5001<br/>usuários, animais, JWT"]
        AG["agendamento-interface<br/>Gateway Flask :8080<br/>REST → gRPC"]
        A["agendamento<br/>Java Spring Boot, servidor gRPC :9090<br/>vagas e consultas — 2 réplicas"]
        P["pagamentos<br/>Laravel :8000<br/>API de pagamentos"]
        PW["pagamentos-worker<br/>Laravel outbox:work — 2 réplicas"]
        R{{"RabbitMQ :5672<br/>notificacoes_exchange"}}
        N["notificacoes<br/>Node.js :3003<br/>consumidor AMQP"]
        M["Mailpit<br/>SMTP :1025 / web :8025"]
        DBU[("MySQL<br/>vet_usuarios")]
        DBA[("MySQL<br/>vet_agendamento")]
        DBP[("MySQL<br/>vet_pagamentos")]
        SEED["Job app-scripts-seed<br/>Python"]
    end

    WEB -->|HTTP/REST| UI
    CLI -->|HTTP/REST| UI
    CLI -->|HTTP/REST| AG
    CLI -->|HTTP/REST| P
    UI -->|"Socket TCP<br/>JSON por linha"| US
    UI -->|"HTTP/REST<br/>proxy /api/agendamentos"| AG
    UI -->|"HTTP/REST<br/>proxy /payments"| P
    AG -->|"gRPC / Protobuf<br/>HTTP/2"| A
    A -->|"HTTP/REST<br/>/internal/* (tutor, animal, vet)"| UI
    A -->|"HTTP/REST<br/>criar / cancelar pagamento"| P
    PW -->|"HTTP/REST<br/>confirmar consulta"| AG
    US -.->|"AMQP publish"| R
    A -.->|"AMQP publish"| R
    PW -.->|"AMQP publish"| R
    R -.->|"AMQP consume / ack"| N
    N -->|SMTP| M
    US -->|SQL| DBU
    A -->|SQL| DBA
    P -->|SQL| DBP
    PW -->|SQL| DBP
    SEED -->|HTTP/REST| UI
    SEED -->|HTTP/REST| AG
```

> Os três bancos são *schemas* separados dentro do mesmo servidor MySQL (`db:3306`). Cada serviço tem **usuário MySQL próprio**, com permissão apenas no seu banco. Nenhum serviço lê tabelas de outro.

### 4.2.2 Microsserviços e responsabilidades

| Componente | Linguagem / framework | Responsabilidade | Dados |
|---|---|---|---|
| **usuario-service** | Python 3.11, `socket`, SQLAlchemy | Cadastro, login, emissão do JWT RS256, perfis, animais e regras de propriedade. Expõe operações internas para outros serviços. Publica eventos de usuário. | `vet_usuarios`: `app_users`, `animais`, `user_notifications` (outbox) |
| **usuario-interface** | Python, Flask | Serve a interface web. Converte HTTP em mensagens TCP e reaproveita as conexões. Faz proxy para agendamento e pagamentos (mesma origem para o navegador). | — |
| **agendamento** | Java 21, Spring Boot 3.4, gRPC 1.77, JPA | Catálogo, vagas, reservas, cancelamento e confirmação. Controla a concorrência (bloqueio por veterinário). O *IntegrationWorker* chama pagamentos e publica notificações. | `vet_agendamento`: `horarios`, `consultas`, `veterinario_agenda`, `integration_tasks` (outbox) |
| **agendamento-interface** | Python, Flask, grpcio | Gateway REST → gRPC. Distribui as chamadas entre as réplicas Java (`round_robin` via DNS do Service *headless*). | — |
| **pagamentos** | PHP 8.4, Laravel 12 | Cria, consulta, paga e cancela pagamentos simulados. Valida o JWT localmente. Executa a *saga* de pagamento. | `vet_pagamentos`: `payloads`, `payment_events` (outbox) |
| **pagamentos-worker** | PHP 8.4, Laravel (comando `outbox:work`) | Processa o outbox de pagamentos: confirma a consulta no agendamento, publica notificações e executa a compensação (estorno). | `vet_pagamentos` |
| **notificacoes** | Node.js 22, amqplib, nodemailer | Consome a fila e envia e-mail SMTP. Usa retentativas com atraso e fila de mensagens inválidas (DLQ). | — |
| **RabbitMQ** | RabbitMQ 4.1 | Exchange `notificacoes_exchange`, fila `notificacoes.veterinaria`, `.retry` (TTL 5 s) e `.dead` (DLQ). | volume `rabbitmq-pvc` |
| **MySQL** | MySQL 8.0 | Um banco e um usuário por serviço, criados pelo Job `db-bootstrap`. | volume `mysql-pvc` |
| **Mailpit** | Mailpit 1.27 | Servidor SMTP local que captura os e-mails e os mostra numa página web. | volume `mailpit-pvc` |
| **app-scripts-seed** | Python (Job) | Popula dados de demonstração de forma idempotente, só por APIs HTTP. | — |

### 4.2.3 Tabela de comunicações

| # | Origem → Destino | Tecnologia | Tipo | O que trafega |
|---|---|---|---|---|
| 1 | Navegador / CLI → `usuario-interface` | HTTP/REST (JSON) | Síncrona | Login, cadastro, animais, telas. Cabeçalho `Authorization: Bearer <JWT>` e `X-Request-ID`. |
| 2 | `usuario-interface` → `usuario-service` | **Socket TCP** | Síncrona | Um JSON por linha (`action`, `data`, `token`, `request_id`) com resposta JSON. Conexões persistentes num pool. Servidor com até 32 *threads*; acima disso responde 503. |
| 3 | `usuario-interface` / CLI → `agendamento-interface` | HTTP/REST | Síncrona | `/api/agendamentos`, `/api/agendamentos/horarios`, `/api/veterinarios`, `/api/servicos`. |
| 4 | `agendamento-interface` → `agendamento` | **gRPC** (Protobuf sobre HTTP/2) | Síncrona | RPCs `AgendarConsulta`, `ConsultarStatus`, `ListarHorariosDisponiveis`, `CancelarConsulta`, `AtualizarStatusConsulta`, `ListarConsultas`, `ListarCatalogo`, `PublicarHorario` ([`agendamento.proto`](../servico-agendamento/src/main/proto/agendamento.proto)). O `x-request-id` vai na *metadata*. |
| 5 | `agendamento` → `usuario-interface` | HTTP/REST interno | Síncrona | `/internal/booking-context`, `/internal/users/{id}`, `/internal/veterinarios`, protegidos por `X-Service-Token`. Valida tutor, animal e veterinário antes de agendar. |
| 6 | `agendamento` (worker) → `pagamentos` | HTTP/REST interno | Síncrona, disparada pelo outbox | `POST /api/payloads` (cria o pagamento com os dados da consulta) e `POST /api/payloads/by-appointment/{id}/cancel`. |
| 7 | `usuario-interface` / CLI → `pagamentos` | HTTP/REST | Síncrona | `GET /api/payloads/{id}` e `POST /api/payloads/{id}/pay`, com JWT validado localmente. |
| 8 | `pagamentos-worker` → `agendamento-interface` | HTTP/REST interno | Síncrona, disparada pelo outbox | `PUT /api/agendamentos/{id}/status` confirma a consulta paga. Se for recusado, o worker faz a compensação (estorno). |
| 9 | `usuario-service`, `agendamento`, `pagamentos-worker` → RabbitMQ | **AMQP** (publish com *publisher confirms*) | Assíncrona | JSON `{email, assunto, mensagem, ...}` na exchange `notificacoes_exchange`, *routing key* `sd/notificacoes`. Cabeçalho `x-request-id`. |
| 10 | RabbitMQ → `notificacoes` | **AMQP** (consume com ack manual) | Assíncrona | Entrega da fila `notificacoes.veterinaria`. Uma falha vai para `.retry` (5 s); após 5 tentativas, ou se o JSON for inválido, vai para `.dead`. |
| 11 | `notificacoes` → Mailpit | SMTP | Síncrona | E-mail com o cabeçalho `X-Request-ID`. |
| 12 | Cada serviço → seu banco MySQL | SQL (TCP 3306) | Síncrona | Somente o próprio *schema*. |

### 4.2.4 Fluxo principal: agendar e pagar uma consulta

```mermaid
sequenceDiagram
    autonumber
    actor T as Tutor (navegador)
    participant UI as usuario-interface (Flask)
    participant US as usuario-service (TCP)
    participant AG as agendamento-interface (Flask)
    participant A as agendamento (Java gRPC)
    participant P as pagamentos (Laravel)
    participant PW as pagamentos-worker
    participant R as RabbitMQ
    participant N as notificacoes (Node)
    participant M as Mailpit

    T->>UI: POST /login (HTTP)
    UI->>US: {"action":"login"} (Socket TCP)
    US-->>UI: JWT RS256
    T->>UI: POST /api/agendamentos (HTTP + JWT)
    UI->>AG: proxy HTTP
    AG->>A: AgendarConsulta (gRPC)
    A->>A: valida JWT com a chave pública
    A->>UI: GET /internal/booking-context (HTTP + X-Service-Token)
    UI->>US: internal_booking_context (TCP)
    A->>A: transação: bloqueia agenda do vet, reserva vaga,<br/>grava consulta + tarefas do outbox
    A-->>T: consulta AGENDADA
    Note over A: IntegrationWorker (assíncrono)
    A->>P: POST /api/payloads (HTTP)
    A--)R: evento "consulta agendada" (AMQP)
    R--)N: entrega (AMQP)
    N->>M: e-mail (SMTP)
    T->>UI: Pagar (HTTP)
    UI->>P: POST /api/payloads/{id}/pay (HTTP)
    P->>P: transação: status = paid + outbox<br/>(notificação + confirm_appointment)
    P->>AG: PUT /api/agendamentos/{id}/status (HTTP)
    AG->>A: AtualizarStatusConsulta (gRPC)
    P-->>T: pago / consulta confirmada
    PW--)R: evento "pagamento aprovado" (AMQP)
    R--)N: entrega (AMQP)
    N->>M: e-mail (SMTP)
```

Se o agendamento estiver indisponível no passo do pagamento, o `pagamentos-worker` repete a confirmação com espera crescente. Se a consulta tiver sido cancelada nesse intervalo, o agendamento recusa e o worker **estorna** o pagamento (*compensação da saga*).

### 4.2.5 Decisões de sistema distribuído

| Problema | Solução adotada |
|---|---|
| Acoplamento por banco de dados | **Banco por serviço** com usuário MySQL próprio. Os dados de outro serviço são obtidos pela API interna e o agendamento guarda uma cópia (*snapshot*) dos nomes na consulta. |
| Gravar no banco e avisar outro serviço sem perder nada | **Transactional outbox**: o evento é gravado na mesma transação da alteração. Um worker publica depois, com status (`PENDING`/`PROCESSING`/`DONE`/`FAILED`), limite de tentativas e *backoff* exponencial. |
| Várias réplicas dos workers | Cada réplica reserva tarefas com `SELECT … FOR UPDATE SKIP LOCKED` e um prazo de posse (*lease*, `locked_until`). Se a réplica cair, outra assume. A ordem é mantida só entre tarefas da mesma consulta, então um erro numa consulta não trava as outras. |
| Transação que envolve dois serviços (pagar e confirmar) | **Saga** com compensação: o pagamento grava localmente, chama o agendamento fora da transação e, se a confirmação for recusada, estorna. |
| Ponto único de falha na autenticação | O **JWT RS256** é validado localmente com a chave pública no agendamento e nos pagamentos, sem chamar o serviço de usuários. A chave privada existe só no `usuario-service`. |
| Concorrência na reserva | Bloqueio pessimista por veterinário (`veterinario_agenda … FOR UPDATE`) mais verificação de sobreposição de 60 min na mesma transação. |
| Mensagens com falha | Retentativa com atraso via fila `.retry` (TTL) e **DLQ** `.dead`. A entrega é *at-least-once*. |
| Sobrecarga no servidor de sockets | *Pool* de *threads* limitado com resposta 503, `listen(128)` e conexões persistentes no gateway. |
| Rastrear uma ação entre serviços | `X-Request-ID` propagado por HTTP → TCP → gRPC *metadata* → HTTP → AMQP → cabeçalho do e-mail. Aparece nos logs como `rid=…`. |
| Disponibilidade e escala | Réplicas do Java e do serviço TCP; Service *headless* com balanceamento gRPC `round_robin`; *readiness* e *liveness probes*; worker com *heartbeat*. |

---

## 4.3 Tecnologias utilizadas

### Linguagens e frameworks

| Camada | Tecnologias |
|---|---|
| Usuários | Python 3.11, `socket` + `ThreadPoolExecutor`, Flask 3, SQLAlchemy 2, PyMySQL, bcrypt, PyJWT + cryptography (RS256), pika (AMQP) |
| Agendamento | Java 21, Spring Boot 3.4 (Web, Data JPA, AMQP), gRPC-Java 1.77 + Protobuf, Maven |
| Gateway de agendamento | Python, Flask, grpcio / grpcio-tools 1.76 (stubs gerados no build da imagem) |
| Pagamentos | PHP 8.4, Laravel 12, Eloquent, php-amqplib, OpenSSL (verificação RS256) |
| Notificações | Node.js 22, amqplib, nodemailer |
| Interface | HTML, CSS e JavaScript puro, servidos pelo Flask |
| Scripts | Python (`requests`): seed, cliente CLI e suíte de integração |

### Comunicação

| Tecnologia | Onde | Por que foi escolhida |
|---|---|---|
| **Sockets TCP** | Gateway Flask ↔ serviço de usuários | Mostra o protocolo de baixo nível: enquadramento por linha, *pool* de conexões, controle de concorrência no servidor. |
| **gRPC** | Gateway Python ↔ serviço Java | Contrato fortemente tipado (`.proto`), comunicação entre linguagens diferentes, HTTP/2 e balanceamento no cliente. |
| **HTTP/REST** | Clientes ↔ gateways; integrações internas (agendamento ↔ pagamentos ↔ usuários) | Padrão simples e universal para APIs e para o navegador. |
| **RabbitMQ (AMQP)** | Serviços → notificações | Desacopla quem gera o evento de quem envia o e-mail. Garante durabilidade, retentativa e DLQ. |
| SMTP | Notificações → Mailpit | Envio real de e-mail, capturado localmente para a demonstração. |

### Persistência e infraestrutura

- **MySQL 8.0:** três bancos isolados, com migrations ou criação de schema feitas por cada serviço.
- **RabbitMQ 4.1:** com painel de gerenciamento.
- **Mailpit 1.27:** SMTP e visualizador web.
- **Docker:** uma imagem por componente (7 imagens próprias).
- **Kubernetes** (Docker Desktop):
  - `Namespace`, `Deployment` (com réplicas, *probes* e *resources*), `Service` (ClusterIP e *headless*);
  - `ConfigMap`, `Secret` (credenciais e par de chaves RSA do JWT), `PersistentVolumeClaim`;
  - `Job` (`db-bootstrap` e `app-scripts-seed`).
- **Scripts PowerShell:**
  - [`iniciar-k8s.ps1`](../iniciar-k8s.ps1): build, importação das imagens, geração das chaves, deploy, escala e seed;
  - [`expor-k8s.ps1`](../expor-k8s.ps1): `port-forward` para o `localhost`.

### Testes

- **Integração ponta a ponta:** [`scripts/test_veterinary.py`](../scripts/test_veterinary.py) roda dentro do cluster, sem mocks. Cobre autorização, concorrência na reserva, pagamento, cancelamento e estorno, e-mail, DLQ, token RS256 forjado, APIs internas sem token e propagação do `X-Request-ID`.
- **Apoio:** o PHPUnit (Laravel) e o JUnit 5 (Java) estão configurados, mas só com os testes básicos dos frameworks. [`servico-notificacoes/test/enviar-teste.js`](../servico-notificacoes/test/enviar-teste.js) publica uma mensagem de teste na fila.

---

## 4.4 Repositório GitHub

**<https://github.com/lucasmt01/distributed-veterinary-system>**

O repositório contém:
- o código-fonte de todos os serviços;
- os Dockerfiles;
- os manifestos Kubernetes ([`k8s/`](../k8s));
- os scripts de implantação;
- o seed e os testes.

As instruções completas estão no [README](../README.md). Resumo da execução (Windows, Docker Desktop com Kubernetes ligado):

```powershell
git clone https://github.com/lucasmt01/distributed-veterinary-system.git
cd distributed-veterinary-system
.\iniciar-k8s.ps1      # build + deploy + seed
.\expor-k8s.ps1        # http://localhost:5000  (tutor@example.test / DemoVet123!)
```

O projeto adapta o [distributed-medical-system](https://github.com/samuellopess03/distributed-medical-system) para o domínio veterinário, preservando os créditos dos colaboradores originais.

---

## 4.5 Participação dos integrantes

| Integrante | Função | Atividades e responsabilidades |
|---|---|---|
| **Francisco Jefferson Lima de Miranda** | Qualidade e arquitetura distribuída | Validação funcional e testes manuais; identificação de inconsistências nos fluxos. Refatoração da arquitetura: banco por serviço, outbox resiliente com várias réplicas (`SKIP LOCKED` + *lease*), saga de pagamento com compensação, JWT RS256 validado localmente, *pool* do servidor de sockets e propagação de `X-Request-ID`. |
| **Lucas Eduardo Mota** | Desenvolvimento e integração | Adaptação do sistema para o domínio veterinário; implementação de funcionalidades; integração entre os serviços; infraestrutura Docker; automação de testes e correções técnicas. |
| **Lucas Lima Cavalcante** | Documentação e apresentação | Documentação, elaboração dos slides e roteiro da apresentação. |
| **Samuel Lopes de Sousa** | Arquitetura e implantação | Serviço de agendamento (gRPC/Java) e integração com RabbitMQ e pagamentos; migração da implantação para **Kubernetes**; revisão dos mecanismos de comunicação. |
| **Thiago Soares Vasconcelos** | Product Owner | Requisitos, escopo, regras de negócio e diagrama de arquitetura proposto. |

Todos os integrantes participam da revisão final, do ensaio, da apresentação e da arguição em 08/12, e conhecem a arquitetura e o funcionamento geral da solução.
