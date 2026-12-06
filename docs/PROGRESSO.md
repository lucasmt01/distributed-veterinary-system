# Progresso — Sistema Distribuído de Consultas Veterinárias

Atualizado em 05/12/2026, horário de Fortaleza. Branch `feature/veterinary-system`. Implementação e auditoria final concluídas para a arquitetura veterinária e orientação acadêmica de 2026. Sem commit, merge ou push automáticos. As seções iniciais registram a adaptação anterior; prevalecem a consolidação da auditoria abaixo e `auditoria-final.md` para o estado atual.

## Objetivo e arquitetura
Adaptar o projeto médico existente, preservando serviços e tecnologias, para tutores, animais, veterinários, serviços, horários, consultas, pagamento simulado e notificações. Implementação final: web/cliente Python → HTTP; gateway de usuários Flask → TCP Python; gateway de agendamento Flask → gRPC Java/Spring; integração HTTP com Laravel; três produtores AMQP → RabbitMQ → Node.js → SMTP/Mailpit; MySQL `clinica_veterinaria` compartilhado.

## Etapas concluídas
1. Análise do código, scripts, entidades, contratos, configurações e documentos. Diagrama JPEG inspecionado. PDF de seis páginas lido; páginas 2/3 renderizadas e inspecionadas. Diagnóstico em `diagnostico-inicial.md`.
2. Validação original tentada: configuração falhou por `.env` ausente; build falhou por PHP 8.6 incompatível com lockfile. Execução funcional original não validada. Docker Desktop reiniciado após indisponibilidade.
3. Estabilização e domínio veterinário implementados; PHP 8.4 compatível, Node 22, MySQL/RabbitMQ, credenciais fictícias no ambiente, Mailpit, volumes isolados e healthchecks. Sem remoção de recursos de outros projetos.
4. Tutores/animais e controle de acesso, catálogo, publicação de vagas pela equipe, agendamento concorrente, consulta/cancelamento, pagamentos idempotentes e cancelamento/estorno simulados, eventos persistidos, retry/DLQ e reconexão.
5. Interface Clínica Viva HTML/CSS/JS responsiva, perfil, equipe, cadastro de profissionais, vagas, animais, consultas e pagamento. Cliente interativo e seed idempotente disponíveis.
6. Integrações e navegador validados; falhas SMTP/AMQP e persistência comprovadas; documentação e roteiro concluídos.

## Reutilização e decisões
- Mantidos Python/Flask/SQLAlchemy/bcrypt/JWT, Java/Spring/JPA/gRPC/protobuf, PHP/Laravel, Node/amqplib/nodemailer, MySQL, RabbitMQ e Docker. Não introduzido framework frontend.
- Gateway Python gRPC adicionado para comunicação real entre duas linguagens e containers, exigida no PDF. Gateway REST Java original continua interno.
- Nomes técnicos úteis (`app_users`, `payloads`, `crm`, enums `PATIENT`/`DOCTOR`) preservados; semântica e contratos de aplicação são veterinários.
- Banco e volumes veterinários novos, sem migrar ou apagar dados médicos anteriores. Consulta/horário mudou para muitos-para-um para preservar histórico e permitir reabrir vaga.
- Concorrência protegida por locks no veterinário/horário e transações. Vagas e reservas respeitam 60 minutos; horários arbitrários são rejeitados.
- Pagamentos/consultas convergem por tarefas persistidas; mensagens têm entrega ao menos uma vez. Workers assumem uma instância. Há pequena janela entre commit do usuário e registro da notificação.
- PDF histórico cita RPC/RMI adicional e cliente assinante AMQP, divergindo do diagrama veterinário e pedido detalhado. Priorizada arquitetura explicitamente solicitada: TCP/gRPC/REST/AMQP/SMTP. Essa diferença está nos relatórios; não alegar aderência integral ao PDF histórico.

## Funcionalidades implementadas e comprovadas
Cadastro/login de tutor, senha inválida, múltiplos animais, edição e validação, isolamento de acesso, perfis da equipe, revogação por desativação, veterinários/serviços/vagas, publicação de horários, reserva concorrente, histórico, pagamento, callback, cancelamento, estorno e nova reserva. Eventos reais, captura SMTP, JSON inválido em DLQ, reconexão AMQP e retry SMTP.

## Testes da adaptação anteriores à auditoria
- Sete imagens da aplicação construídas. Imagem cliente conferida sem bind mount: contém cliente, testes e sondas.
- `test_veterinary.py`: **18/18 aprovados**, zero falhas/erros; evidência `test-results/integration.json` (última rodada `2b4bd38487`). Inclui TCP fragmentado de 12 KiB, gRPC Python/Java, concorrência (201/409), acesso, pagamentos e e-mail.
- Playwright 1.56.1 + Chrome local headless: **11/11 verificações aprovadas**, zero falhas e exceções JS; última rodada usa tutores únicos isolados. Evidência `test-results/ui.json`, capturas desktop/mobile revisadas.
- Laravel: **2/2 exemplos herdados aprovados**, sem avisos. Teste de contexto Spring não executado isoladamente; compilação Docker usou `-DskipTests`, serviço validado por integração real.
- SMTP: falha real ECONNREFUSED, mensagem em retry TTL, restauração e e-mail capturado. RabbitMQ: interrupção, cadastro continuou, evento persistiu, consumidor reconectou e entregou e-mail. Evidência `test-results/resilience.json`.
- Persistência: hashes e contagens idênticos após reiniciar MySQL e aplicação; snapshot de 30 usuários, 26 animais, 14 consultas, 72 horários e 14 pagamentos (ponto anterior aos últimos testes UI). Evidência `persistence-before.json`/`persistence-after.json`.
- Seed executado/repetido, job final `Exited (0)`. Inicializador `.\iniciar-sistema.ps1 -SemBuild` executado com sucesso. Três Composes locais incluem o principal e passaram em `config --quiet`. Parser PowerShell e `git diff --check` aprovados.
- Conferência final: 25 arquivos Python com AST válido, JS sem erros de sintaxe, quatro acessos HTTP 200 e zero eventos pendentes nos três produtores. `.env`, `tmp/`, `test-results/` e PDF confirmados como ignorados pelo Git.
- Houve falhas intermediárias reais: dependência PHP, versão inexistente gRPC Python, expressão SQL sem CPF, ambiente Laravel filtrado por reload, espera inicial da automação UI e intervalo de 59 minutos. Corrigidas e repetidas as verificações afetadas; consultar relatório de testes.

## Estado do ambiente
Nove serviços persistentes deixados em execução; job de seed concluído com imagem final. Web http://localhost:5000; agenda HTTP :8080; pagamentos :8000; Mailpit :8025; RabbitMQ :15672. TCP :5001, gRPC :9090 e SMTP :1025 somente internos. Contas de demonstração e senhas fictícias no README. Dados adicionais dos testes permanecem para auditoria; para apresentação limpa, o roteiro começa pelo cadastro de um novo tutor.

## Arquivos alterados
- Infraestrutura: `docker-compose.yml`, `.env.example`, `.gitignore`, Dockerfiles, Composes dos subdiretórios, `iniciar-sistema.ps1`.
- Usuários: modelos/banco/TCP/gateway, publisher persistente, bootstrap, `templates/index.html`, `static/app.css` e `static/app.js`.
- Agendamento: protobuf, gateway Python, modelos/repos/services/mapper/controlador gRPC/REST, autenticação e worker/tarefas de integração.
- Pagamentos: controlador/rotas, migration de eventos/índice único, publisher, worker e startup.
- Notificações: configuração, consumidor durável/retry/DLQ, SMTP/template escapado e saúde AMQP.
- Scripts: seed, `veterinaria.py`, `test_veterinary.py`, `test_ui.cjs`, `failure_probe.py`, dependências e documentação.
- Documentos: README e os seis documentos exigidos em `docs/`; READMEs dos serviços atualizados; documentos históricos sinalizados. Helpers temporários de análise removidos.

## Preservação e Git
Alterações prévias do usuário em `.vscode/settings.json` e imagem `docs/arquitetura-veterinaria.jpeg` preservadas. O PDF acadêmico já era rastreado: retirado **somente do índice** com `git rm --cached`, permanece local e ignorado. Exclusão do índice está preparada para revisão; histórico anterior não foi reescrito. Nenhum `.env`, log, screenshot ou documento acadêmico foi adicionado ao Git.

## Limitações e pendências
Sem impedimento operacional aberto para os fluxos veterinários testados. SMTP externo, carga, TLS, múltiplas réplicas e deduplicação global não validados/implementados. O contexto Spring foi validado na auditoria. Não há cobrança real, prontuário ou edição/exclusão de vagas publicadas. RMI separado e cliente AMQP externo não são requisitos vigentes na orientação de 2026. Pendências de fechamento e segurança estão em `auditoria-final.md`. Não há publicação automática no Docker Hub.

## Auditoria independente — 05/12/2026

Solicitação nova lida integralmente. Estado inicial: nove serviços ativos; alterações locais e exclusão já preparada do PDF preservadas. Branch/remoto/diff contra main conferidos. Bateria existente reexecutada: 18/18 aprovados. Em investigação: BUG-001 (pontuação do primeiro nome), BUG-002 (lista de animais limitada ao tutor selecionado), indicadores administrativos e conteúdo dos e-mails. Preparado Compose de testes com projeto/portas/volumes separados e SMTP obrigatoriamente local; não exclui dados existentes. Próximo passo: registrar reproduções independentes, corrigir e retestar; consolidar evidências em `docs/auditoria-final.md`.

Continuação: usuário forneceu `docs/Projeto Final.pdf` como orientação vigente de 2026. Quatro páginas lidas/renderizadas; requisito: pelo menos três tecnologias da lista Sockets/gRPC/HTTP/RMI/RabbitMQ; Compose aceito sem penalização, Kubernetes apenas bônus. Não há obrigação vigente de RMI separado ou cliente assinante AMQP. Proposta veterinária de uma página também lida (contém dados pessoais, manter ignorada). Prazos indicados: documento/GitHub 07/12, apresentação 08/12. Participações individuais ainda precisam ser informadas pelos integrantes.

Correções aplicadas em ambiente isolado: saudação, nomes de animais da equipe e total global autorizado, textos por perfil, JSON inválido com 400 e erros sem detalhes internos, outbox de usuários na mesma transação, e-mails com tutor/animal/veterinário/serviço/data, raiz informativa da API. Auditoria independente: 11/11 aprovados, com concorrência 201/409 e uma linha ativa comprovada diretamente no MySQL, pagamento/confirmacão idempotentes, isolamento, e-mails e rollback real do outbox. Primeira tentativa de injetar falha via trigger foi bloqueada pelo privilégio MySQL; substituída por renomeação temporária na base isolada com restauração em finally, sem mudar permissões de produção. Spring/JUnit 5: 1/1 aprovado com banco/broker reais, após explicitar Surefire moderno. Testes herdados de navegador: 11/11 novamente aprovados antes das correções.

Segurança: credencial SMTP de aparência real encontrada em `.env.example` herdado de notificações, removida do arquivo atual. Presente no histórico Git em múltiplos commits (varredura local de 34 commits); nenhuma credencial utilizada e histórico preservado. Requer revogação/rotação pelo responsável. Evidência somente redigida em `test-results/auditoria/security-redacted.json`. Próximo: navegador por perfil, falhas de pagamentos/broker/SMTP, atualização do ambiente principal e relatórios.

### Consolidação da auditoria

- Referência vigente confirmada pelo usuário: Projeto Final/2026. Requisitos veterinários e quatro tecnologias de comunicação atendidos; Compose aceito. Documentação anterior sobre RMI/cliente AMQP atualizada para não tratar exigências históricas como pendências atuais.
- BUG-001/BUG-002 e OBS-001–004 investigados: saudação, mapa global autorizado dos animais, contador da equipe e textos por perfil corrigidos; testes isolados e apresentação separada; raiz da API de agenda informativa, 404 desconhecido continua legítimo. Não identificada a URL exata da aba antiga.
- Corrigidos JSON inválido que gerava 500, mensagens com exceções internas, validação de tipos/campos, janela de perda do outbox de usuários, contexto dos e-mails e navegação forçada no restore/logout. Limitação de um worker e entrega ao menos uma vez documentadas.
- Rodadas finais: integrações existentes **18/18**, independentes **11/11**, navegador existente **11 verificações**, navegador adicional **16 verificações**, Laravel **2 exemplos**, Spring/JUnit 5 **1 teste**. Sem falhas nas rodadas finais; subcenários não somados como testes independentes. Dependências Playwright instaladas por `npm ci` com lockfile, eliminando dependência do `tmp/` e caminho fixo de navegador.
- Falhas reais SMTP, RabbitMQ, pagamentos e reinício de MySQL/aplicação aprovadas no projeto `veterinaria-teste`. Pagamentos indisponíveis: duas reservas persistidas, uma cancelada durante a falha; tarefas recuperaram criação/cancelamento e confirmação/estorno. Persistência: contagens e hashes iguais em cinco tabelas. Todos os componentes restaurados e dados preservados.
- Inicializador principal executado com build e `-SemBuild`. Ambiente de apresentação novo, `veterinaria-apresentacao`, validado com build e `-SemBuild`: **6 contas, 4 animais, 2 veterinários, 5 serviços, 70 vagas futuras, 0 consultas/pagamentos**; repetição do seed manteve hashes idênticos. Sem exclusão de dados ou volumes. Porta web 5003, Mailpit 8027, RabbitMQ 15674. Não executar testes nessa base.
- Estado principal conferido no banco: 39 usuários, 31 animais, 19 consultas, 73 horários, 19 pagamentos; zero órfãos, tutor incorreto, reserva ativa duplicada, pagamento cancelado incoerente ou pendências nos três outboxes. Dados de testes anteriores preservados; esses números não descrevem a base limpa de apresentação.
- Grupo informou nomes/responsabilidades; README, `entrega-projeto.md`, auditoria e roteiro atualizados sem matrículas. Entregas disponíveis distinguidas de revisão manual, slides/ensaio e publicação ainda previstos. Créditos originais preservados.
- Relatório: `docs/auditoria-final.md`. Documento acadêmico para revisão: `docs/entrega-projeto.md`. Evidências fictícias em `docs/evidencias/`; resultados completos locais ignorados em `test-results/auditoria/`.
- Classificação: **preparado com ressalvas para entrega**, pronto para os fluxos locais demonstrados. Pendências humanas: revogar/rotacionar credencial SMTP histórica, revisar/versionar/publicar no GitHub, revisão manual/slides/ensaio e apresentação de todos. Não houve commit/push/merge, envio SMTP externo ou reescrita de histórico.
- Encerramento: nove serviços do projeto principal em execução; web/health/API agenda/health/pagamentos/Mailpit respondendo 200. Projetos de testes e apresentação parados após validação, com volumes preservados. A apresentação limpa pode iniciar por `preparar-apresentacao.ps1 -SemBuild`. Capturas finais renovadas com acentuação correta; Playwright adicional novamente **16/16**, sem exceções. Corrigida também seleção de fixture repetida por nome, usando ID único da conta nova. Dez documentos com links locais conferidos, sem matrículas ou caracteres de substituição; JS, sintaxe Python/PHP/PowerShell, seis configurações Compose e `git diff --check` aprovados. Imagem cliente reconstruída com os scripts finais. Índice Git preservado: somente a exclusão do PDF que já estava preparada, sem novos stages/commits.

## Próxima atividade

### Fechamento solicitado após validação manual — 05/12/2026

Escopo restrito a Git, documentação e verificações pontuais; nenhuma funcionalidade, redesign, build, reinício, limpeza de dados ou suíte extensa. `/docs.zip` já estava ignorado e recebeu comentário explicativo. Proteção ampliada para ambientes reais `.env.*`/`*.env`, mantendo os três exemplos compartilháveis. Dois `.pyc` herdados retirados só do índice, com arquivos locais preservados; exclusão preparada do PDF antigo mantida. LF para Shell já existia; atributos explícitos adicionados para arquivos usados em Linux sem renormalizar o repositório. VS Code sem caminhos específicos de máquina; preferências anteriores mantidas.

README e documento acadêmico agora mostram Java/Laravel → API de usuários por HTTP para validar JWT, além de Node → RabbitMQ para ACK/retry. Documento mantém universidade/disciplina/professor, objetivos explícitos, funcionalidades, usuários, tecnologias, GitHub, cinco integrantes, responsabilidades e distinção de entregas disponíveis/atividades previstas. Créditos originais preservados.

Relato gRPC em 5003 registrado em `auditoria-final.md`: logs da apresentação mostram Java iniciando às 22:16:31, gRPC disponível às 22:16:50, Spring pronto às 22:16:52 e health 200 às 22:17:02, após respostas 503. Recuperação após inicialização comprovada; **não foi alegada correção definitiva nem mudança de código específica**. Sonda atual dentro do gateway confirmou canal gRPC, UNAUTHENTICATED esperado sem token, catálogo/listagem autenticados e catálogo pelo proxy web. Sem alteração de dados.

Revisão silenciosa dos arquivos atuais: nenhuma correspondência com o segredo SMTP histórico e nenhuma senha SMTP literal preenchida nas configurações examinadas. Exemplos somente fictícios/desenvolvimento. Revogação/rotação continua dependendo do responsável original; nenhum valor exposto e histórico não reescrito. Estado final e comandos recomendados para revisão humana registrados no fechamento, sem commit/push/merge.

Conferências finais deste fechamento: três Composes válidos; 16 casos de ignore e seis exemplos compartilháveis aprovados; 197 arquivos de texto examinados sem correspondência com o segredo SMTP histórico. PDFs e caches locais preservados. Dez documentos com links locais válidos; diff e índice sem erros de whitespace. HTTP 5003/health, agenda/health, pagamentos/up, Mailpit e RabbitMQ 200. Sonda gRPC autenticada e proxy web aprovados. Nove serviços da apresentação mantidos ativos, sem reinício. Evidências ignoradas em `test-results/fechamento/`. Validação manual concluída conforme informado pelo grupo; documento/README atualizados para não apresentá-la como etapa ainda não executada. Nenhum commit, push, merge, alteração de histórico ou exclusão de dados/volumes.
Revisar o diff e os relatórios; executar o roteiro com uma conta nova. Commit sugerido, apenas após revisão humana: `feat: adapta sistema distribuído para consultas veterinárias`. Para continuar em outra sessão, partir deste documento e dos resultados reais; não repetir o diagnóstico inicial sem nova evidência.
