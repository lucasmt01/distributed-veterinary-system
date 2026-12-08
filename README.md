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

A referência acadêmica vigente é a orientação **Projeto Final (2026)** fornecida pelo grupo: pelo menos três tecnologias entre Sockets, gRPC, HTTP/REST, RMI e RabbitMQ. Esta solução usa quatro delas e é orquestrada via **Kubernetes** (namespace `veterinaria`, atendendo inclusive ao bônus de orquestração). Documento e projeto no GitHub: **07/12**; apresentação e arguição: **08/12**, conforme o PDF.

## Arquitetura e tecnologias

```mermaid
flowchart LR
    C[Web / Cliente Python] -->|HTTP REST| U[Flask 5000: web e API de usuários]
    U -->|TCP JSON com newline| US[Python 5001: tutores e animais]
    C -->|HTTP REST| G[Flask 8080: API de agenda]
    U -->|HTTP REST| G
    U -->|HTTP REST: proxy web| P
    G -->|gRPC / protobuf / HTTP2| A[Java 9090: vagas e consultas]
    A -->|HTTP REST interno: dados de tutor, animal e veterinário| U
    C -->|HTTP REST| P[Laravel 8000: pagamentos simulados]
    A -->|HTTP REST| P
    P -->|HTTP callback via gateway gRPC| G
    US -->|SQL| DBU[(MySQL: vet_usuarios)]
    A -->|SQL| DBA[(MySQL: vet_agendamento)]
    P -->|SQL| DBP[(MySQL: vet_pagamentos)]
    US -->|AMQP| R[RabbitMQ 5672: filas duráveis e retry]
    A -->|AMQP| R
    P -->|AMQP| R
    R -->|AMQP: entrega| N[Node 3003: consumidor e e-mails]
    N -->|AMQP: ACK e retry| R
    N -->|SMTP| M[Mailpit 1025: SMTP / 8025: captura]
    S[Job Python: seed e testes] -->|HTTP REST| U
    S -->|HTTP REST| G
    S -->|HTTP REST| P
```

O gRPC principal atravessa pods e linguagens **Python → Java**. O JWT é assinado com RS256 pelo serviço de usuários e validado localmente (chave pública) pelo Java e pelo Laravel. O gateway REST Java original foi preservado internamente; a entrada pública de agendamento é o gateway Python. TCP (`5001`) e gRPC (`9090`) ficam disponíveis somente na rede interna do cluster Kubernetes. RabbitMQ é o broker implementado. Detalhes, mensagens, tabelas e consistência: [arquitetura.md](docs/arquitetura.md).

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
| `agendamento:9090` | gRPC interno (ClusterIP) |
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
