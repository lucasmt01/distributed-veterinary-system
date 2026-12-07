# Projeto Final Clínica Viva

Universidade Federal do Ceará, Campus de Crateús. Disciplina: Sistemas Distribuídos. Professor: Anderson Almada. Orientação de 2026. **Versão para revisão final do grupo antes da entrega de 07/12.** Apresentação e arguição em 08/12.

## Descrição da aplicação

### Objetivos

Organizar o cadastro de tutores e animais e o ciclo das consultas veterinárias. Demonstrar serviços com responsabilidades distintas, comunicação em rede por diferentes tecnologias, persistência e integração assíncrona.

### Usuários e funcionalidades

A Clínica Viva organiza o atendimento veterinário por meio de serviços distribuídos. Tutores cadastram seus animais, consultam profissionais, serviços e horários, agendam atendimentos e acompanham o histórico. A recepção gerencia os atendimentos dos tutores; a administração mantém as contas e publica vagas. Veterinários integram o catálogo e acessam o próprio perfil. A confirmação financeira é simulada para fins acadêmicos.

O fluxo começa no cadastro e autenticação do tutor. Cada animal pertence a um tutor e pode ter consultas com veterinário, serviço e horário publicado. A reserva bloqueia a vaga para impedir duplicidade. Um pagamento pendente é criado por integração HTTP; sua confirmação atualiza a consulta. Cancelar mantém o histórico e libera a vaga, com cancelamento ou estorno simulado do pagamento. Eventos do cadastro, da consulta e do pagamento produzem notificações por e-mail.

## Arquitetura da solução

```mermaid
flowchart LR
    C[Web e cliente Python] -->|HTTP REST| U[Gateway Flask 5000: interface e usuários]
    U -->|TCP JSON 5001| US[Python: tutores, animais e autenticação]
    C -->|HTTP REST| G[Gateway Python 8080: API de agenda]
    U -->|HTTP REST: proxy da web| G
    G -->|gRPC e protobuf 9090| A[Java: vagas, consultas e concorrência]
    A -->|HTTP REST: validar JWT em users/verify-token| U
    C -->|HTTP REST| P[Laravel 8000: pagamento simulado]
    P -->|HTTP REST: validar JWT em users/verify-token| U
    U -->|HTTP REST: proxy da web| P
    A -->|HTTP REST: criar ou cancelar pagamento| P
    P -->|HTTP: callback de confirmação| G
    US -->|SQL| DB[(MySQL 3306 compartilhado)]
    A -->|SQL| DB
    P -->|SQL| DB
    US -->|AMQP: eventos de usuário| R[RabbitMQ 5672: filas e retry]
    A -->|AMQP: eventos de consulta| R
    P -->|AMQP: eventos de pagamento| R
    R -->|AMQP: entrega| N[Node.js: notificações]
    N -->|AMQP: ACK e retry| R
    N -->|SMTP 1025| M[Mailpit: captura web 8025]
    S[Job Python: seed e testes] -->|HTTP REST| U
    S -->|HTTP REST| G
    S -->|HTTP REST| P
    S -->|SQL: seed de vagas e verificações| DB
```

Os quatro serviços de domínio executam em containers independentes, com responsabilidades e contratos próprios. Os gateways oferecem HTTP ao navegador e cliente Python. A web encaminha chamadas pela mesma origem. Java e Laravel validam o JWT por HTTP na API de usuários, que consulta o serviço TCP. O gateway Java REST legado permanece interno; o caminho público de agendamento usa cliente Python e servidor Java por gRPC. O banco compartilhado é uma escolha acadêmica compatível com a proposta veterinária, e exige coordenação do schema entre os serviços.

HTTP, TCP e gRPC transportam requisições síncronas. Eventos AMQP são assíncronos e ficam em tabelas de saída persistentes antes da publicação. RabbitMQ encaminha as mensagens ao consumidor Node.js, que envia SMTP. O Mailpit captura os e-mails localmente; nenhum e-mail externo é necessário à apresentação. Os números do diagrama são portas internas/padrão; a instalação isolada de apresentação publica portas próprias no host, descritas no README.

## Tecnologias utilizadas

| Componente | Tecnologias | Responsabilidade |
|---|---|---|
| Usuários e animais | Python 3.11, Flask, SQLAlchemy, bcrypt, JWT, sockets TCP | Cadastro, autenticação, perfis, propriedade dos animais e interface web |
| Agendamento | Java 21, Spring Boot, JPA, gRPC, protobuf; gateway Python | Catálogo, vagas, reservas, histórico, cancelamento e integração com pagamentos |
| Pagamentos | PHP 8.4, Laravel, HTTP/REST | Pagamento simulado, confirmação, cancelamento e estorno |
| Notificações | Node.js 22, amqplib, nodemailer | Consumir AMQP e enviar e-mail SMTP |
| Persistência e broker | MySQL 8, RabbitMQ | Dados compartilhados, filas duráveis, confirmações, retry e DLQ |
| Interface | HTML, CSS e JavaScript | Navegação responsiva em português, com identidade Clínica Viva |
| Implantação e testes | Docker Compose, Playwright, unittest, Maven/JUnit 5, PHPUnit | Inicialização reproduzível e verificação dos fluxos reais |

Sockets, gRPC, HTTP/REST e RabbitMQ correspondem a quatro tecnologias da lista exigida pela orientação, que pede no mínimo três. Docker Compose é a implantação adotada e aceita sem penalização; o bônus de Kubernetes não foi buscado. SMTP complementa as tecnologias exigidas para as notificações.

## Consistência e autorização

Reservar usa transação MySQL e locks por veterinário/vaga, com duração de atendimento de 60 minutos. A consulta pertence ao tutor do animal. Pagamentos são únicos por consulta e suas operações são idempotentes. Eventos persistidos permitem retomar integrações após falha temporária. O sistema converge entre consulta, pagamento e notificação; não existe uma transação distribuída única envolvendo HTTP, MySQL, RabbitMQ e SMTP.

O tutor acessa os próprios registros. Administração e recepção têm acesso global compatível com os fluxos da clínica; somente a administração altera perfis e desativa contas. Contas inativas deixam de validar tokens emitidos anteriormente. A autorização é verificada no backend TCP/gRPC/REST, além de orientar a interface. Chamadas internas de pagamento/status exigem credencial própria de serviço.

A entrega de eventos é ao menos uma vez, podendo repetir uma notificação após uma queda entre envio e confirmação. Os workers operam em uma instância. Esta versão é acadêmica e local: não oferece cobrança financeira real, prontuário, gestão de estoque, configuração de produção ou SMTP externo validado.

## Execução e demonstração

Na raiz do repositório, com Docker Desktop Linux ativo:

```powershell
.\iniciar-sistema.ps1
```

A interface principal fica em `http://localhost:5000`, Mailpit em `http://localhost:8025` e painel RabbitMQ em `http://localhost:15672`. As contas fictícias `tutor@example.test`, `admin@example.test` e `recepcao@example.test` usam `DemoVet123!` no ambiente de exemplo. Credenciais e portas são configuráveis no `.env`, que não deve ser versionado.

Para demonstrar sem os dados dos testes, executar `.\preparar-apresentacao.ps1` e acessar a interface em `http://localhost:5003`. Essa instalação preserva seus próprios volumes e usa SMTP local. O seed cria quatro animais de espécies diferentes, dois veterinários, cinco serviços e vagas futuras; repeti-lo não duplica registros nem libera vagas ocupadas.

O [roteiro de demonstração](roteiro-demonstracao.md) apresenta cadastro de tutor e dois animais, seleção de atendimento, agendamento, pagamento, mensagens, captura do e-mail, cancelamento, histórico e liberação de vaga. Também identifica os arquivos e endpoints para demonstrar cada protocolo. A [auditoria final](auditoria-final.md) registra as verificações de concorrência, autorização, recuperação de falhas e persistência. As evidências visuais estão em [evidencias](evidencias/).

## Repositório e créditos

Repositório do projeto: [lucasmt01/distributed-veterinary-system](https://github.com/lucasmt01/distributed-veterinary-system). A execução requer os arquivos da versão final revisada pelo grupo, incluindo configurações Docker, exemplos de ambiente, contratos protobuf e scripts. Comandos e pré-requisitos completos: [README](../README.md).

A aplicação adapta o projeto [samuellopess03/distributed-medical-system](https://github.com/samuellopess03/distributed-medical-system), preservando os créditos, as quatro linguagens de serviço e partes da infraestrutura e contratos. O domínio veterinário, as regras de propriedade e concorrência, a interface e as validações desta versão devem ser apresentados pelo grupo com clareza sobre esse reaproveitamento.

## Participação dos integrantes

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
