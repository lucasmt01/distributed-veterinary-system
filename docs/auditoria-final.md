# Auditoria final — Clínica Viva

Data: 05/12/2026 (Fortaleza). Branch: `feature/veterinary-system`. Referência vigente: **Projeto Final**, professor Anderson Almada, fornecido pelo usuário como orientação de 2026. Documento veterinário do grupo e JPEG de arquitetura usados como fontes de domínio. PDFs permanecem locais e ignorados; este relatório não reproduz matrículas ou segredos.

## Resultado executivo

**Preparado com ressalvas para entrega; fluxos locais preparados para demonstração.** A implantação, quatro tecnologias exigíveis, funcionalidades veterinárias, autorização, concorrência, pagamentos e recuperação foram exercitados em serviços reais. Foram corrigidos os dois bugs visuais informados, a contagem administrativa, textos por perfil, entradas JSON que causavam 500, navegação na restauração da sessão, conteúdo dos e-mails e atomicidade do outbox de usuários.

As ressalvas de entrega são humanas: revisar o documento e finalizar os slides/ensaio, revisar/versionar/publicar o trabalho no GitHub e providenciar revogação de uma credencial SMTP herdada exposta em commits antigos. No fechamento, o grupo informou que a validação manual já foi concluída. Não foi feito commit/push, envio de e-mail externo ou reescrita de histórico. SMTP externo, carga, produção e múltiplas réplicas não foram validados.

## Escopo e estado inicial

Lidos README, progresso, diagnóstico, arquitetura, adaptação, testes, roteiro, os três PDFs e o JPEG. A orientação nova foi lida nas quatro páginas, renderizada e conferida nas páginas de requisitos/entregas. Comparados branch, remoto, diff contra `main`, índice, alterações locais e arquivos novos. Grande parte da implementação ainda está apenas no working tree; comparação entre commits seria insuficiente.

No início havia nove serviços ativos, sem comprovação independente de funcionamento nesta auditoria. As suítes preexistentes foram reexecutadas: 18 integrações e 11 verificações de navegador passaram. A reprodução independente registrou saudação `Olá, Marina,.`, contador 7 para tutor e admin, `Animal #10` em consulta administrativa e respostas 500/HTML para listas JSON em edição de animal/publicação de vaga (`test-results/auditoria/baseline.json`). Alterações prévias do usuário, inclusive `.vscode/settings.json`, imagem e exclusão preparada do PDF antigo do índice, foram preservadas.

## Fontes acadêmicas e interpretação

| Origem | Evidência relevante | Efeito na auditoria |
|---|---|---|
| `Projeto Final.pdf`, seção 3, p. 2 | “pelo menos três das seguintes tecnologias”; lista Sockets, gRPC, HTTP/REST, RMI e RabbitMQ | Quatro implementadas; RMI separado é opcional |
| Mesmo PDF, p. 2 | “O uso de Docker Compose será aceito normalmente, sem penalização” | Compose atende; Kubernetes vale bônus de 0,5 e não será acrescentado por suposição |
| Mesmo PDF, seções 4/5, pp. 2–4 | Documento descritivo, diagrama, tecnologias, GitHub, participação individual; entrega 07/12 e apresentação 08/12 | Documentação técnica disponível; divisão de atividades informada pelo grupo; revisão final e publicação pendentes |
| `Trabalho_Sistemas_Distribuidos_UFC.pdf`, seções 2–4, p. 1 | Tema veterinário e cadastro de tutores/animais, catálogo/horários, agendar/visualizar/cancelar, integração | Define o domínio e os fluxos obrigatórios |
| PDF médico de 2025.2, pp. 1–3 | Enumera Sockets, RPC/RMI, gRPC e REST; “Não pode haver repetição de mecanismo!” | Referência histórica, substituída pela orientação vigente informada pelo usuário |
| PDF médico de 2025.2, p. 2 | Cliente e notificações como “Subscriber e Publisher, respectivamente” | Exigia cliente assinante externo naquele desenho histórico; Node consumidor não equivale a esse papel |

gRPC implementa chamadas remotas com interface e stubs: atende ao conceito de RPC, conforme a [documentação oficial gRPC](https://grpc.io/docs/what-is-grpc/introduction/). No PDF antigo, a enumeração separada e a regra de não repetição sugeriam demonstrar mecanismos distintos; isso não precisa ser decidido para o trabalho atual. A orientação de 2026 não exige cada item da lista nem cliente AMQP independente. O consumidor Node é assinante AMQP real, adequado ao JPEG veterinário. Foram retiradas as alegações anteriores de “requisitos atuais não atendidos” por falta de RMI/cliente AMQP. Não há pendência de esclarecimento desses protocolos depois do novo PDF.

## Matriz de rastreabilidade

Abreviações: PF = Projeto Final/2026; PV = proposta veterinária; DV = diagrama veterinário; I = `test_veterinary.py`; A = `audit_retest.py`; UI = `audit_ui.cjs`.

| Requisito | Origem | Serviço | Implementação | Evidência | Teste executado | Resultado | Pendência |
|---|---|---|---|---|---|---|---|
| Microsserviços e integração | PF §3 | Todos | Quatro domínios, gateways, rede Compose | Fluxos reais e diagramas | I e A | Atendido | Banco compartilhado deliberado |
| Pelo menos três tecnologias | PF §3.2 | Usuários/agenda/pagamentos/notificações | TCP, gRPC, HTTP/REST, RabbitMQ | Socket fragmentado, protobuf Python/Java, HTTP e Mailpit | I08–14; A05–09 | Atendido (quatro) | Nenhuma |
| Implantação Compose ou Kubernetes | PF §3.3 | Infra | Dockerfiles/Compose/healthchecks/volumes | Instalação nova em projeto isolado e inicializador completo | Startup + recuperação | Atendido | Kubernetes bônus não buscado |
| Tutores, autenticação e animais | PV §4 | Python | Flask → TCP → SQLAlchemy/MySQL, bcrypt/JWT | Dois tutores e espécies distintas | I01–08,16–17; A01–03,08; UI | Atendido | Sem recuperação de senha |
| Veterinários, serviços e horários | PV §4 | Java/gateway Python | Catálogo ativo, cinco serviços, publicação de vagas | gRPC real, vagas futuras e duplicatas rejeitadas | I09,10,18; A04; UI | Atendido | Sem edição/exclusão de vagas; não essencial |
| Agendar, visualizar e cancelar | PV §4 | Java | Transação e locks por veterinário/vaga | 201/409 e cardinalidade MySQL=1; liberação e histórico | I11; A05,07; UI | Atendido | Não é teste de carga |
| Pagamento e confirmação simulados | DV | Java/Laravel | HTTP protegido, unicidade por consulta, callback e estorno | Dois pagamentos simultâneos, um registro/uma confirmação | I11–12; A05–06; sonda de falha; UI | Atendido | Consistência eventual, sem transação distribuída |
| AMQP e SMTP | DV | Três produtores/Node | Outboxes, confirms, ACK, retry/DLQ, SMTP local | E-mails com nomes/serviço/data; falhas recuperadas | I13–14; A06,11; sondas | Atendido localmente | SMTP externo não validado |
| MySQL compartilhado e persistência | DV | Python/Java/PHP | Banco `clinica_veterinaria`, FKs e unicidade parcial | `schema.json`, hashes idênticos em cinco tabelas | A07; snapshot/compare | Atendido | Referências entre domínios protegidas em aplicação |
| Descrição, diagrama e tecnologias | PF §4.1–4.3 | Documentação | README, arquitetura, relatórios e roteiro | Diagramas com responsabilidades, portas e direções | Revisão documental | Atendido tecnicamente | Grupo consolidar documento de entrega |
| Código/execução no GitHub | PF §4.4 | Repositório | Link correto; arquivos presentes localmente | Remoto `lucasmt01/distributed-veterinary-system` | Git/status + instalação do working tree | Parcialmente atendido | Mudanças desta sessão ainda não publicadas |
| Participação individual | PF §2/4.5 | Grupo | Divisão declarada pelo grupo no README e documento de entrega | Cinco integrantes, responsabilidades e entregas disponíveis/previstas padronizadas | Conferência da declaração fornecida | Atendido documentalmente | Ensaio e arguição individual ainda previstos |
| Apresentação/arguição | PF §5/6 | Grupo | Roteiro executável com provas dos protocolos | UI, e-mails, filas, concorrência e falhas | Ensaios técnicos | Parcialmente atendido | Presença e domínio individual em 08/12 |
| RMI separado / cliente AMQP externo | PDF 2025.2 | Histórico | Não implementados como mecanismos adicionais | Diferença documental explícita | Não aplicável ao PF vigente | Não atendidos no desenho antigo | Sem pendência vigente |

## Arquitetura efetivamente auditada

O Mermaid do README representa a implementação; o JPEG é a proposta. Web/CLI → HTTP → gateway Flask de usuários → TCP 5001 → Python/MySQL; web/CLI → HTTP → gateway Python 8080 → gRPC 9090 → Java/MySQL; Java → HTTP → Laravel 8000, com callback pelo gateway gRPC. Três produtores → AMQP/RabbitMQ → Node → SMTP/Mailpit. As chamadas de negócio são síncronas; outboxes e consumo AMQP são assíncronos. Não se substituiu o sistema por um monólito.

Diferenças justificadas: gateway gRPC Python explícito, proxy web para mesma origem, gateway Java legado somente interno, tabelas adicionais de outbox, Mailpit no lugar de SMTP externo durante validação e `app_users` no lugar do rótulo `users` do JPEG. O seed usa APIs para usuários/animais e SQL para vagas, sem reabrir reservas. Não há broker Mosquitto implementado ou necessário.

TCP: JSON/LF, uma requisição por conexão, limite 1 MiB, timeout e acumulação de fragmentos; respostas de erro agora também terminam com LF. Teste real de 12 KiB fragmentado, JSON inválido, bytes inválidos e formato não objeto. gRPC: `.proto` único gera stubs no build; Python/Java em containers distintos e autorização no servidor. REST: pagamentos não são públicos para alteração; criação/cancelamento/callback exigem segredo interno. SMTP é configurável por ambiente e foi validado exclusivamente com captura local.

MySQL: FKs `animais.tutor_id → app_users.id` e `consultas.horario_id → horarios.id`, índices de tutor e unicidade de email/CPF, veterinário/data e pagamento/consulta. Referências de consultas a animais/usuários e pagamentos a consultas são validadas em aplicação; SQL manual pode violá-las. Consultas independentes não encontraram órfãos, tutor incorreto, reservas ativas duplicadas ou pagamento cancelado incoerente após convergência. `information_schema` foi salvo em `schema.json`.

Outboxes: domínio e evento persistem na mesma transação nos três produtores após a correção de usuários. Confirms/mandatory detectam falha de publicação; consumidores confirmam após SMTP ou retry confirmado. Fila durável, TTL 5 s, até cinco retentativas e DLQ. Não há garantia de e-mail exatamente uma vez: queda entre envio e marcação pode duplicar. Nos fluxos normais com confirmação repetida, seis eventos esperados foram capturados, sem eventos adicionais. Não foi acrescentada deduplicação distribuída complexa. Workers são de uma instância e não usam coordenação de réplicas.

## Matriz de autorização efetiva

| Operação | Tutor | Administrador | Recepção | Veterinário |
|---|---|---|---|---|
| Editar perfil próprio | Sim | Sim | Sim | Sim |
| Listar usuários/tutores | Não | Sim | Sim | Não |
| Criar tutor pelo cadastro público | Sim | Sim | Sim, como operação pública | Sim, como operação pública |
| Criar profissional/mudar perfil/desativar conta | Não | Sim | Não | Não |
| Editar outra conta | Não | Sim | Apenas tutor | Não |
| Listar animais | Próprios | Todos / filtro por tutor | Todos / filtro por tutor | Não |
| Cadastrar/editar animal | Próprio | Para tutor válido | Para tutor válido | Não |
| Catálogo e vagas | Sim | Sim | Sim | Sim |
| Publicar vaga | Não | Sim | Sim | Não |
| Consultas e pagamentos | Próprios | Todos | Todos | Sem acesso a dados de tutores; sem reservas próprias válidas |
| Callback/status e criação/cancelamento de pagamento | Não por JWT | Não por JWT | Não por JWT | Não por JWT |

A última linha exige credencial de serviço; um JWT de admin não basta. Mudança de identificador não transfere propriedade. Desativação revoga JWT existente em usuários, agendamento e pagamentos. O backend resolve o perfil atual no banco; esconder botões é apenas apresentação. O acesso de veterinário na web foi limitado ao próprio perfil, sem ampliar privilégios para fazer indicadores aparecerem.

## Registro de problemas e retestes

| ID | Problema / causa | Severidade | Serviço | Correção / situação | Reteste |
|---|---|---|---|---|---|
| BUG-001 | Saudação extraía `Marina,` do nome armazenado | Baixa | Web | Remove pontuação final só da palavra exibida; nome armazenado preservado; atualizado após editar perfil | UI com `Clara, Andrade` → `Olá, Clara.` e troca de perfil |
| BUG-002 | Consultas globais procuravam animal só na lista do tutor selecionado | Média | Web/TCP | Lista global apenas para equipe; mapa autorizado independente do filtro; fallback histórico preservado | UI mostra Lua de outro tutor mesmo ao trocar seletor; SQL sem órfãos |
| OBS-001 | Testes anteriores gravavam na base de demonstração | Média | Testes/infra | Projetos separados de testes e apresentação; sem limpeza automática | Instalação isolada e scripts próprios; dados antigos preservados |
| OBS-002 | Contador administrativo refletia só o tutor selecionado | Média | Web/TCP | Total global autorizado para equipe, próprio para tutor | Dois tutores e UI comparada às respostas reais da API; troca de filtro não muda total |
| OBS-003 | Mensagens administrativas eram voltadas ao tutor | Baixa | Web | Textos próprios para gestão/recepção, indicadores reais, próximos atendimentos futuros | Capturas dos três dashboards |
| OBS-004 | Aba 404 sem URL de origem conhecida | Baixa | API/docs | Raiz da agenda realmente era 404; agora informa finalidade/endpoints. Raiz de pagamentos já era informativa. Rotas inexistentes seguem 404 | A10: raízes corretas 200 e rotas desconhecidas 404; navegação sem link quebrado observado |
| AUD-001 | `[]` em PUT animal/POST vaga causava 500/HTML | Média | Gateways | Exige objeto JSON e retorna 400/JSON; erros HTTP coerentes | A01 com lista/string/número/null e JSON malformado |
| AUD-002 | Erros podiam refletir exceção/SQL; campos opcionais sem limites uniformes | Alta | Python | Validação de tipos/tamanhos/perfis/senhas e mensagens genéricas para falhas internas | A02/A04, autenticação malformada, injection e token adulterado |
| AUD-003 | Commit de usuário separado do evento admitia perda de notificação | Alta | Python | Mesmo commit para domínio/outbox; falha de evento desfaz cadastro | A11: tabela de eventos temporariamente indisponível, nenhum usuário órfão, tabela restaurada |
| AUD-004 | E-mails de consulta/pagamento usavam IDs e pouco contexto | Média | Java/PHP | Tutor, animal, veterinário, serviço, data brasileira e situação em português | A06 lê seis e-mails reais e destinatário no Mailpit |
| AUD-005 | Exemplo SMTP herdado continha credencial de aparência real | Alta | Config/Git | Retirada do arquivo atual; fixture de destinatário pessoal substituída por `example.test` | Varredura redigida dos arquivos e 34 commits; histórico permanece exposto, rotação humana pendente |
| AUD-006 | Teste JUnit 5 não tinha execução garantida pelo Maven herdado | Média | Java/testes | Surefire 3.5.2 e ferramenta de teste em container separado | Um teste de contexto executado, zero erros/falhas/ignorados |
| AUD-007 | Fim da restauração da sessão forçava navegação para visão geral | Média | Web | Define visão inicial antes da carga; preserva navegação; limpa DOM/token e cancela refresh atrasado no logout | UI restaurada, navegação e alternância dos quatro perfis |
| AUD-008 | Testes UI dependiam de `tmp/` e caminho fixo de Chrome | Média | Testes | package/lockfile, Chromium instalável e `CHROME_PATH` opcional | `npm ci` executado; teste padrão com dependências em `scripts/node_modules` |

Para reproduzir BUG-001/002/OBS-002 antes da correção: entrar com tutor e admin de demonstração e comparar visão geral; animal #10 existia, mas pertencia a outro tutor que não estava na lista selecionada. Portanto não foi apenas substituição textual, nem houve correção indevida no banco. OBS-004 não permite identificar a aba original com certeza; só se confirmou a raiz de agenda sem rota. Não se afirma que toda resposta 404 seja defeito.

Para reproduzir AUD-001: enviar `[]` com Content-Type JSON e JWT válido para PUT `/animals/1` ou POST `/api/agendamentos/horarios`. Antes: 500/HTML; depois: 400/JSON. AUD-002 foi identificado por inspeção de caminhos que interpolavam exceções, seguido de teste negativo. AUD-003 foi identificado pelos dois commits separados, seguido de injeção real de falha no reteste. Nenhuma dessas verificações usa mocks como prova de integração.

## Testes, contagem e evidências

Não se somam subverificações e cenários sobrepostos como um único total de testes independentes. Resultado por suíte:

| Suíte / verificação | Resultado | Evidência local |
|---|---|---|
| Integração preexistente | 18/18 aprovados | `test-results/auditoria/integration.json` |
| Auditoria independente | 11/11 aprovados | `audit-integration.json`, `concurrency.json`, `schema.json`, `email-context.json` |
| Playwright preexistente | 11 verificações aprovadas | `ui.json` |
| Playwright adicional por perfil | 16 verificações aprovadas, zero exceções JS | `audit-ui.json`; 11 capturas em `docs/evidencias/` |
| Laravel herdado | 2 exemplos aprovados | Saída `php artisan test`; não comprovam pagamento |
| Spring/JUnit 5 | 1 teste aprovado com MySQL/RabbitMQ reais | `spring/TEST-*.xml` |
| SMTP e broker indisponíveis | Retry observado e e-mails recuperados | `resilience.json`, log da execução |
| Pagamentos indisponíveis | Duas reservas, uma cancelada durante falha; criação/cancelamento/confirmação/estorno recuperados | `payment-recovery.json` |
| Reinício MySQL/aplicação | Hashes e contagens iguais em cinco tabelas | `persistence-before.json` / `persistence-after.json` |

A disputa adicional fez duas reservas simultâneas da mesma vaga, obteve 201/409 e consultou o MySQL antes de cancelar: uma consulta ativa. Duas confirmações simultâneas de pagamento retornaram 200, com um pagamento e uma tarefa CONFIRMADA. São cenários dentro de A05, não testes adicionais para inflar contagem.

Falhas intermediárias: a primeira injeção com trigger não tinha privilégio MySQL; não se alteraram permissões para contornar isso. Foi usada renomeação temporária da tabela de eventos, exclusivamente na base de testes, restaurada em `finally`. A primeira automação adicional usou seletor de botão inadequado; corrigido. A seguinte revelou a navegação forçada durante restore; corrigida na aplicação. Uma repetição selecionou profissional antigo pelo mesmo nome fictício; o teste passou a selecionar o ID único da conta recém-criada. Rodadas finais passaram. Testes de SMTP externo, carga, TLS, várias réplicas e restauração de backup não foram executados.

## Segurança e Git

Senhas bcrypt; JWT HS256 expira em 24 h e reconsulta conta ativa/perfil atual. Logout remove sessão local; não há blacklist de tokens emitidos, e troca de senha não invalida todos os tokens automaticamente. Não usar defaults fictícios fora do desenvolvimento. Portas públicas ligadas ao loopback, TCP/gRPC/SMTP internos. As APIs usam bearer explícito, sem autenticação por cookie, e não habilitam CORS amplo. Não se acrescentou fluxo CSRF para cookies que a aplicação não utiliza.

SQL usa ORM/parâmetros; tentativa de injection não autenticou. Web usa `textContent`/Option e e-mail escapa HTML; teste real de `<img ... onerror>` foi mostrado como texto sem execução no navegador. Não há prova de auditoria de segurança completa. Limites: sem rate limit, TLS, gestão de segredos para produção, recuperação de senha ou teste de penetração abrangente. Logs de notificações podem registrar destinatários; ambiente auditado só usa dados fictícios.

Uma credencial SMTP herdada de aparência real estava em `servico-notificacoes/.env.example`; não foi testada ou utilizada. Foi removida do working tree. A mesma sequência aparece em commits antigos, inclusive em `.env` histórico. **O responsável deve revogar/rotacionar a credencial no provedor**, mesmo que a cópia atual esteja limpa. Evidência `security-redacted.json` contém somente caminhos/hashes de commits, não a credencial. Histórico preservado; eventual saneamento coordenado é decisão posterior, não operação automática desta auditoria.

Há três PDFs locais: o médico na raiz, proposta veterinária com dados pessoais e nova orientação. Todos ignorados. O médico já constava do histórico no commit `4f54766`; sua exclusão do índice já estava preparada no início desta auditoria e foi preservada. Matrículas permanecem somente no documento local ignorado encontrado. Não publicar PDFs acadêmicos ou logs privados por arraste indiscriminado. `.git/info/exclude` também protege a proposta veterinária. Não foi reescrito histórico nem alterado repositório de origem.

## Execução, demonstração e entrega

### Fechamento pontual e ocorrência gRPC em 5003

Em 05/12/2026 foi revisado o relato manual de falha de conexão no ambiente `veterinaria-apresentacao`, sem repetir as suítes completas. Os logs desse projeto registram início do Java às **22:16:31**, servidor gRPC 9090 iniciado às **22:16:50** e contexto Spring concluído às **22:16:52** (Fortaleza). O gateway registrou `/health` 503 e catálogo 503 durante essa janela; seu primeiro `/health` 200 posterior aparece às **22:17:02**, seguido de catálogo e consultas 200 às **22:17:52**.

O que está comprovado é uma indisponibilidade transitória enquanto servidor/canal ainda se tornavam disponíveis, seguida de recuperação. Não há evidência suficiente para atribuir toda a falha manual a outra causa específica, nem de uma alteração de código que a tenha eliminado definitivamente. Neste fechamento não foi implementada correção funcional, reiniciado serviço ou reconstruída imagem. O log local `grpc-auth-check.log` registra uma chamada sem token com resposta UNAUTHENTICATED; essa resposta é rejeição de autenticação e não prova falha de transporte, e o comando ali não identifica o ambiente de apresentação.

Na conferência atual, uma sonda executada **dentro do gateway do projeto de apresentação** confirmou conexão gRPC, rejeição esperada sem token, catálogo e listagem autenticados, e catálogo pelo proxy HTTP usado pela web. Foram retornados dois veterinários e cinco serviços. Isso comprova disponibilidade no momento da verificação, sem prometer ausência de recorrência em futuros reinícios. A interface `http://localhost:5003` e os endpoints de saúde foram conferidos separadamente. O ambiente permanece em execução; não foram alterados dados de demonstração.

Também foram revisados os arquivos de entrega: `/docs.zip`, PDFs, ambientes reais, logs, dependências e temporários protegidos pelo `.gitignore`; dois caches `.pyc` herdados retirados **somente do índice**, mantendo cópias locais. `.gitattributes` preserva LF para Shell e explicita tipos de arquivos Linux, sem renormalização em massa. `.vscode/settings.json` tem somente preferências Java genéricas, sem caminhos de computador; sua alteração local anterior foi preservada. A regra de ignore não remove arquivo já rastreado, portanto recomenda-se excluir essa preferência do `git add` final se não for compartilhá-la.

A comparação silenciosa com a credencial SMTP histórica não encontrou correspondência nos arquivos atuais examinados, nem senha SMTP literal preenchida nas configurações atuais. Os três exemplos de ambiente contêm apenas defaults fictícios/desenvolvimento; o histórico permanece intacto e **revogar/rotacionar a credencial depende do responsável pela conta original**. Configurações, arquivos ignorados, links locais, HTTP, RPCs reais e diff foram os únicos checks deste fechamento. As novas setas nos diagramas documentam validação JWT por HTTP em Java/Laravel e o retorno de ACK/retry AMQP; não mudam a arquitetura.

Resultado do fechamento: três configurações Compose válidas; 16 casos de ignore e seis arquivos de exemplo conferidos; nenhum PDF/ambiente real/log/cache/dependência/temporário indevido no índice atual. A exceção de preferências VS Code já rastreadas foi identificada e preservada, assim como a configuração original do Maven Wrapper, que não é cache. Dez documentos com links locais válidos; `git diff --check` e conferência do índice aprovados. HTTP 5003, health de usuários/agenda, pagamentos, Mailpit e RabbitMQ responderam 200. Evidências locais sem tokens em `test-results/fechamento/{files,ignore,http,grpc}.json`, ignoradas pelo Git. Os nove serviços de apresentação foram mantidos ativos, sem alterações funcionais ou repetição de suítes extensas.

Comandos completos e portas por ambiente estão no README. Instalação principal: `.\iniciar-sistema.ps1` (build completo validado) e `-SemBuild` (inicialização validada). API de agenda/pagamentos não são aplicações gráficas: acessar a web em `http://localhost:5000`; agenda `:8080`, pagamentos `:8000`, captura Mailpit `:8025`, painel RabbitMQ `:15672`. Desconhecidos retornam 404 legitimamente.

Ao encerrar a auditoria anterior, nove serviços principais permaneceram em execução e os seis acessos conferidos (web/health, raiz/health da agenda, raiz de pagamentos e Mailpit) responderam 200. Naquele momento, instalações de testes e apresentação foram paradas, com volumes intactos. No fechamento posterior acima, a apresentação já estava novamente em execução e foi mantida assim. Dez documentos passaram na conferência de links locais e ausência de matrículas/caracteres de substituição. Sintaxe, seis configurações Compose e diff foram conferidos; a imagem cliente foi reconstruída com os scripts finais.

Testes: projeto `veterinaria-teste`, portas próprias e SMTP forçado local. `audit_failures.ps1` só controla esse projeto e restaura serviços em `finally`; não executar paralelamente com testes que alterem dados. Exemplo Spring: `docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml run --rm --build --no-deps spring-test`.

Apresentação sem registros de testes: `preparar-apresentacao.ps1` cria `veterinaria-apresentacao` com volumes e portas próprios. Não apaga o ambiente principal nem dados de execuções anteriores. Usar a web `:5003`, Mailpit `:8027` e RabbitMQ `:15674`. Contas: `tutor@example.test`, `outro.tutor@example.test`, `admin@example.test`, `recepcao@example.test`, `helena@example.test`, `andre@example.test`; senha fictícia `DemoVet123!`. Seed inicial: Luna/cachorro, Nino/gato, Pipoca/ave, Amora/coelho, dois veterinários, cinco serviços e vagas para os sete dias seguintes. Repetir o seed não duplica nem reabre vaga reservada; nomes antigos existentes não são modificados. Não rodar testes na base da apresentação.

Reprodutibilidade validada a partir do working tree em novos projetos/volumes, com runtimes Docker e dependências Playwright por lockfile. A instalação de apresentação foi efetivamente executada com build e `-SemBuild`: 6 contas, 4 animais, 2 veterinários, 70 vagas futuras e zero consultas/pagamentos; hashes permaneceram iguais após repetir o seed (`presentation-seed.json`). Não se afirma clone limpo do remoto: as alterações ainda aguardam publicação humana. O banco principal também foi conferido sem alterações: zero órfãos, reservas ativas duplicadas, pagamentos cancelados incoerentes ou eventos pendentes nos três outboxes (`final-state.json`).

Principais arquivos desta auditoria: `servico-usuario/static/app.js` e template (saudação/escopo/textos/sessão); serviço/TCP/gateway/publisher (validação e outbox); gateway de agenda (JSON/raiz); `IntegrationWorker.java` e `PayloadController.php` (contexto dos e-mails); `pom.xml` (Surefire); exemplos SMTP/usuários; arquivos de ambientes isolados e apresentação; testes/sondas/lockfile; README e documentos técnicos. Arquivos da adaptação anterior permanecem para revisão no diff; não foram substituídos por um novo sistema.

Até **07/12**, o grupo deve revisar os arquivos, revisar a divisão de atividades já informada e consolidar o documento com descrição, diagrama, tecnologias e link GitHub; revisar/publicar o código sob seu controle. Até **08/12**, ensaiar demonstração e arguição com todos presentes. O documento `entrega-projeto.md` reúne descrição, diagrama, tecnologias, GitHub e participação declarada, preservando os créditos originais. Mensagem de commit sugerida, sem executá-la: `fix: audita fluxos veterinários e alinha entrega à orientação de 2026`.
