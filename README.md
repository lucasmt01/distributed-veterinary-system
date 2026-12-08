# Sistema Distribuído de Consultas Veterinárias

**Clínica Viva** é o Projeto Final da disciplina de **Sistemas Distribuídos** (UFC, Campus de Crateús, Prof. Anderson Almada). É um sistema de consultas veterinárias formado por microsserviços em Python, Java, PHP e Node.js, que se comunicam por **Sockets TCP, gRPC, HTTP/REST e RabbitMQ** e são implantados em **Kubernetes**.

> **Documento de entrega:** [docs/entrega-projeto.md](docs/entrega-projeto.md). Ele traz a descrição, o diagrama de arquitetura, as tecnologias, o repositório e a participação dos integrantes.
> **Detalhes técnicos:** [docs/arquitetura.md](docs/arquitetura.md). Ele cobre os protocolos, os dados, o outbox, a saga e a autenticação.

## Atendimento aos requisitos

| Requisito | Atendimento |
|---|---|
| Arquitetura de microsserviços | 4 serviços de domínio (Usuários, Agendamento, Pagamentos, Notificações) e 2 gateways HTTP. Cada serviço tem linguagem, imagem e **banco próprios**. |
| Pelo menos 3 tecnologias de comunicação | **4**: Sockets TCP, gRPC, HTTP/REST e RabbitMQ (mais SMTP para os e-mails). |
| Implantação | **Kubernetes**, no namespace `veterinaria` ([`k8s/`](k8s)). Vale o bônus. |
| Funcionamento integrado | Um agendamento passa por HTTP → gRPC → HTTP → AMQP → SMTP. Há uma suíte de integração sem mocks. |
| Entrega e apresentação | Documento e repositório em **07/12**; apresentação e arguição em **08/12**. |

## Descrição da aplicação

**Objetivo:** organizar o atendimento de uma clínica veterinária (tutores, animais, agenda, pagamento e avisos por e-mail). Na parte acadêmica, mostra comunicação síncrona e assíncrona, consistência eventual, tolerância a falhas e escala horizontal.

**Funcionalidades:**
- **Contas e autenticação:**
  - cadastro de tutores com senha bcrypt e login com **JWT RS256**;
  - perfis de tutor, veterinário, recepção e administração.
- **Animais:** cada tutor pode ter vários e só ele os acessa.
- **Catálogo:** veterinários, cinco serviços e horários publicados pela equipe, com vagas a pelo menos 60 minutos uma da outra.
- **Agendamento:** protegido contra reserva duplicada, inclusive com pedidos simultâneos.
- **Pagamento simulado:**
  - pagar confirma a consulta;
  - se a consulta já tiver sido cancelada, o pagamento é **estornado automaticamente** (saga).
- **Cancelamento:** libera a vaga, mantém o histórico e cancela ou estorna o pagamento.
- **Notificações:**
  - e-mails enviados via RabbitMQ e capturados no Mailpit;
  - falhas são repetidas automaticamente e mensagens inválidas vão para uma fila separada (DLQ).
- **Rastreio:** um `X-Request-ID` acompanha a requisição em todos os serviços.
- **Interfaces:** web responsiva em português e cliente CLI em Python.

**Usuários:** tutores, recepção, administração e veterinários. Também os sistemas internos: os serviços entre si, o Job de seed e o servidor SMTP.

Não é uma aplicação de produção e não faz cobrança real.

## Arquitetura

Cada seta mostra o sentido da comunicação e a tecnologia usada. As linhas tracejadas são assíncronas.

```mermaid
flowchart LR
    WEB["Navegador / CLI"] -->|HTTP/REST| UI["usuario-interface<br/>Flask :5000"]
    UI -->|"Socket TCP<br/>JSON por linha"| US["usuario-service<br/>Python TCP :5001"]
    UI -->|"HTTP/REST (proxy)"| AG["agendamento-interface<br/>Flask :8080"]
    UI -->|"HTTP/REST (proxy)"| P["pagamentos<br/>Laravel :8000"]
    AG -->|"gRPC / Protobuf"| A["agendamento<br/>Java gRPC :9090"]
    A -->|"HTTP/REST /internal/*"| UI
    A -->|"HTTP/REST criar/cancelar pagamento"| P
    PW["pagamentos-worker<br/>Laravel"] -->|"HTTP/REST confirmar consulta"| AG
    US -.->|AMQP| R{{"RabbitMQ :5672"}}
    A -.->|AMQP| R
    PW -.->|AMQP| R
    R -.->|AMQP| N["notificacoes<br/>Node.js"]
    N -->|SMTP| M["Mailpit :1025 / :8025"]
    US -->|SQL| DBU[("vet_usuarios")]
    A -->|SQL| DBA[("vet_agendamento")]
    P -->|SQL| DBP[("vet_pagamentos")]
    PW -->|SQL| DBP
```

O documento de entrega traz a [tabela de cada comunicação](docs/entrega-projeto.md#423-tabela-de-comunicações) e o [diagrama de sequência do fluxo principal](docs/entrega-projeto.md#424-fluxo-principal-agendar-e-pagar-uma-consulta). TCP (`5001`) e gRPC (`9090`) só ficam acessíveis dentro do cluster. O gRPC liga duas linguagens: **Python → Java**.

## Tecnologias

| Componente | Tecnologias |
|---|---|
| Usuários | Python 3.11, `socket` + `ThreadPoolExecutor`, Flask 3, SQLAlchemy 2, bcrypt, PyJWT (RS256), pika |
| Agendamento | Java 21, Spring Boot 3.4, JPA, gRPC-Java 1.77, Protobuf; gateway Python com grpcio |
| Pagamentos | PHP 8.4, Laravel 12, php-amqplib, OpenSSL |
| Notificações | Node.js 22, amqplib, nodemailer |
| Infraestrutura | MySQL 8.0 (um banco por serviço), RabbitMQ 4.1, Mailpit, Docker, Kubernetes (Deployments, Services, ConfigMap, Secret, PVC, Jobs) |

### Decisões de sistema distribuído

| Problema | Solução adotada |
|---|---|
| Serviços lendo tabelas uns dos outros | **Um banco por serviço** com usuário MySQL próprio. O agendamento obtém tutor/animal/veterinário pela API interna de usuários (`/internal/*`, protegida por `X-Service-Token`) e guarda uma cópia (snapshot) na consulta; o pagamento recebe o contexto da consulta no `POST /payloads`. |
| Uma tarefa com erro travava o outbox inteiro | Outbox com **status** (`PENDING`/`PROCESSING`/`DONE`/`FAILED`), **limite de tentativas com backoff exponencial**, erro permanente (4xx) vai direto para `FAILED`, e a ordem é mantida **só entre tarefas da mesma consulta**. |
| Workers duplicando trabalho com várias réplicas | Reserva com `SELECT ... FOR UPDATE SKIP LOCKED` + **lease** (`locked_until`): cada tarefa é processada por uma réplica; se ela morrer, o lease expira e outra assume. Agendamento, usuários e `pagamentos-worker` rodam com 2 réplicas. |
| HTTP dentro de transação no pagamento | **Saga**: o `pay()` grava "pago" + evento `confirm_appointment` numa transação local, depois tenta confirmar a consulta; se o agendamento estiver fora, o worker repete; se recusar (consulta cancelada), a **compensação** estorna o pagamento. |
| Serviço de usuários como ponto único de falha | **JWT RS256 validado localmente** (chave pública) no agendamento e nos pagamentos. Trade-off: desativar um usuário só vale nesses serviços quando o token expira (`JWT_TTL_HOURS`, 2h). |
| Worker do Laravel escondido no container da API | Deployment próprio `pagamentos-worker` com **liveness probe por heartbeat** e conexão AMQP reaproveitada. |
| Thread por conexão no servidor TCP | **Pool limitado** (`SOCKET_MAX_WORKERS`, 32) com resposta 503 em sobrecarga, `listen(128)` e **conexões persistentes** reaproveitadas pelo gateway Flask. |
| Sem rastreabilidade | **`X-Request-ID`** gerado no navegador e propagado HTTP → TCP → gRPC (metadata) → HTTP → AMQP (header) → e-mail (cabeçalho visível no Mailpit). Todos os logs mostram `rid=...`. |

Para seguir uma requisição: `kubectl -n veterinaria logs -l app=agendamento --prefix | Select-String <rid>` (o id aparece também nas mensagens de erro da interface).

## Executar com Kubernetes (Windows / PowerShell 5.1)

Pré-requisitos: Git, `kubectl` e **Docker Desktop** iniciado com **Kubernetes habilitado** (testado no modo `kind` / `desktop-control-plane`). Não é necessário instalar Python, PHP, Maven ou Node.js no host. Reserve memória para os pods; a JVM usa no máximo 384 MB de heap.

```powershell
git clone https://github.com/lucasmt01/distributed-veterinary-system.git
Set-Location distributed-veterinary-system
.\iniciar-k8s.ps1
```

O script `iniciar-k8s.ps1` constrói as 7 imagens Docker, importa-as para o nó `kind` (`desktop-control-plane`), aplica os manifestos de `k8s/` no namespace `veterinaria`, aguarda todos os `Deployment`s ficarem prontos e executa o `Job` `app-scripts-seed` para popular os dados fictícios. Após o primeiro build:

```powershell
.\iniciar-k8s.ps1 -SemBuild
```

Em seguida, para expor os serviços no `localhost` via `port-forward` e acessar no navegador:

```powershell
.\expor-k8s.ps1
```

Alternativa manual passo a passo com `kubectl`:

```powershell
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-config.yaml
kubectl apply -f k8s/02-infra.yaml
kubectl -n veterinaria rollout status deployment/db deployment/rabbitmq deployment/mailpit
kubectl apply -f k8s/03-services.yaml
kubectl apply -f k8s/04-seed-job.yaml
kubectl -n veterinaria wait --for=condition=complete job/app-scripts-seed --timeout=180s
kubectl -n veterinaria get pods,svc
```

`app-scripts-seed` é um `Job` idempotente de seed: status **Completed** indica sucesso. Para reexecutar o seed sem duplicar usuários/animais/horários ou reabrir reservas:

```powershell
kubectl -n veterinaria delete job app-scripts-seed --ignore-not-found
kubectl apply -f k8s/04-seed-job.yaml
```

O bootstrap de administrador só ocorre com `SEED_DEMO=true`. O seed usa a senha `DEMO_PASSWORD` definida em `k8s/01-config.yaml`.

## Acessos e configuração

Com `.\expor-k8s.ps1` ativo, os serviços ficam disponíveis localmente nas portas abaixo:

| Endereço padrão | Finalidade |
|---|---|
| http://localhost:5000 | Interface web e API de usuários/animais |
| http://localhost:8080 | API de agendamento Python → gRPC Java |
| http://localhost:8000 | API de pagamentos simulados |
| http://localhost:8025 | E-mails capturados pelo Mailpit |
| http://localhost:15672 | RabbitMQ Management |
| `usuario-service:5001` | TCP interno (ClusterIP) |
| `agendamento:9090` | gRPC interno (Service headless, balanceado entre réplicas) |
| `mailpit:1025` | SMTP interno |
| `db:3306` | MySQL interno (ClusterIP) |

As configurações e credenciais de demonstração ficam centralizadas em [k8s/01-config.yaml](k8s/01-config.yaml) (`ConfigMap` `veterinaria-config` e `Secret` `veterinaria-secrets`). Cada serviço tem o próprio banco (`vet_usuarios`, `vet_agendamento`, `vet_pagamentos`) e o próprio usuário MySQL, criados pelo Job `db-bootstrap`. As chaves RSA do JWT são geradas pelo `iniciar-k8s.ps1` e ficam só no cluster (Secret `veterinaria-jwt`). A persistência usa `PersistentVolumeClaim`s (`mysql-pvc`, `rabbitmq-pvc`, `mailpit-pvc`). Para manter os dados entre reinicializações de pods, não remova o namespace `veterinaria`.

SMTP externo: ajuste `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_SECURE`, `EMAIL_USER`, `EMAIL_PASS` e `EMAIL_FROM` em [k8s/01-config.yaml](k8s/01-config.yaml), reaplique com `kubectl apply -f k8s/01-config.yaml` e reinicie `notificacoes` (`kubectl -n veterinaria rollout restart deployment/notificacoes`). Deixe `EMAIL_USER`/`EMAIL_PASS` vazios para usar o Mailpit.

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

RabbitMQ: usuário `admin`, senha `rabbit_demo_123` no exemplo. MySQL: um usuário por serviço (`svc_usuarios`, `svc_agendamento`, `svc_pagamentos`), senhas em `k8s/01-config.yaml`. Use os valores do seu `.env` se diferentes.

## Testes e cliente

Com o cluster rodando e as portas expostas via `.\expor-k8s.ps1`:

```powershell
# Cliente interativo (com Python + requests no host)
python scripts/veterinaria.py

# Testes unitários do Laravel dentro do pod de pagamentos
kubectl -n veterinaria exec deploy/pagamentos -- php artisan test

# Suíte de integração rodando em um pod temporário no cluster
kubectl -n veterinaria run test-runner --rm -it --restart=Never --image=veterinaria-app-scripts:latest --image-pull-policy=IfNotPresent --env-from=configmap/veterinaria-config --env-from=secret/veterinaria-secrets -- python test_veterinary.py
```

A suíte de integração usa contas únicas `@example.test`, verifica contratos reais, autorização, concorrência, pagamento, cancelamento, e-mail e DLQ. Não utiliza mocks.

## Operação e estrutura

```powershell
kubectl -n veterinaria get pods,svc,pvc,jobs
kubectl -n veterinaria logs -f deployment/agendamento
kubectl -n veterinaria logs --tail=100 deployment/notificacoes
kubectl -n veterinaria rollout restart deployment/usuario-service deployment/agendamento deployment/notificacoes
kubectl delete namespace veterinaria  # remove toda a stack do cluster
```

No **Docker Desktop**, acesse a aba **Kubernetes** e selecione o namespace **`veterinaria`** para visualizar Pods, Deployments, Services e PVCs. Em falha de build, o PHP está fixado em 8.4 para respeitar o `composer.lock`, e o build Java usa Maven dentro da imagem sem depender de cache local do host. Filas de retry/DLQ podem ser inspecionadas no painel do RabbitMQ (`http://localhost:15672`).

| Diretório / Arquivo | Responsabilidade |
|---|---|
| `k8s/` | Manifestos Kubernetes (`Namespace`, `ConfigMap`, `Secret`, `PVC`, `Deployment`, `Service`, `Job`) |
| `iniciar-k8s.ps1` / `expor-k8s.ps1` | Automação de build/deploy no `kind` e exposição via `port-forward` |
| `servico-usuario/` | TCP Python, modelos de tutores/animais, Flask, HTML/CSS/JS |
| `servico-agendamento/` | Spring/JPA, protobuf, gRPC Java e gateway Python |
| `servico-pagamentos/` | Laravel, migrations, pagamentos e eventos persistidos |
| `servico-notificacoes/` | Consumidor AMQP e remetente SMTP |
| `scripts/` | Seed (`init_system.py`), cliente CLI (`veterinaria.py`) e suíte de integração (`test_veterinary.py`) |
| `docs/` | Arquitetura, entrega e evidências |

## Participação dos integrantes

| Integrante | Função | Atividades e responsabilidades |
|---|---|---|
| Francisco Jefferson Lima de Miranda | Qualidade e arquitetura distribuída | Validação funcional e testes manuais. Refatoração da arquitetura: banco por serviço, outbox com várias réplicas, saga de pagamento, JWT RS256, *pool* do servidor de sockets e `X-Request-ID`. |
| Lucas Eduardo Mota | Desenvolvimento e integração | Adaptação veterinária, funcionalidades, integração entre serviços, Docker, automação de testes e correções. |
| Lucas Lima Cavalcante | Documentação e apresentação | Documentação, slides e roteiro da apresentação. |
| Samuel Lopes de Sousa | Arquitetura e implantação | Serviço de agendamento (gRPC/Java), integração com RabbitMQ e pagamentos, migração para Kubernetes e revisão dos mecanismos de comunicação. |
| Thiago Soares Vasconcelos | Product Owner | Requisitos, escopo, regras de negócio e diagrama de arquitetura proposto. |

Todos os integrantes participam da revisão final, do ensaio, da apresentação e da arguição em 08/12.

## Limites e créditos

O sistema não tem prontuário, estoque, cobrança real, recuperação de senha nem TLS entre os serviços.

Os eventos são entregues *ao menos uma vez*: uma queda entre o envio e a confirmação pode duplicar uma notificação.

Desativar um usuário só vale para o agendamento e os pagamentos quando o token dele expira (2 h).

Uma vaga publicada não pode ser editada nem excluída. Ela só é reservada ou liberada pelo fluxo da consulta.

Créditos preservados ao projeto original de [samuellopess03/distributed-medical-system](https://github.com/samuellopess03/distributed-medical-system) e seus colaboradores. Este fork está em [lucasmt01/distributed-veterinary-system](https://github.com/lucasmt01/distributed-veterinary-system). Nenhum documento acadêmico com dados pessoais deve ser adicionado ao Git.
