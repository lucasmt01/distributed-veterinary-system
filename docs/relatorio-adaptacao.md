# Relatório de adaptação

## Reaproveitamento
Mantidos os quatro serviços, suas linguagens/frameworks, bcrypt/JWT, SQLAlchemy/JPA, REST, sockets, stubs/protobuf, RabbitMQ/amqplib/nodemailer, migrations Laravel, scripts Python e Docker. Nenhum framework frontend novo. O sistema não foi convertido em monólito. Nomes técnicos `app_users`, `payloads`, `crm` e membros de enum `PATIENT`/`DOCTOR` foram mantidos onde úteis; valores de perfil e textos apresentados são veterinários.

## Alterações de domínio
- Usuários tutores com CPF opcional, múltiplos animais e dados validados; chave JWT no ambiente, perfil público restrito, autorização no TCP, revalidação de contas ativas e proteção contra edição de outros usuários.
- Animais com tutor, nome, espécie, raça, nascimento, sexo e peso; validação de propriedade, nascimento futuro e peso.
- Consultas com tutor, animal, veterinário, serviço, data/hora e status. Catálogo e vagas previamente publicadas. Bloqueio MySQL por veterinário e vaga, validação de sobreposição, histórico de cancelamentos e reabertura da vaga.
- Protobuf atualizado e cliente Python/gRPC Java entre containers. Campos novos foram adicionados preservando os números antigos, mas os nomes/semântica veterinários exigem atualizar clientes; não existe compatibilidade de API com scripts médicos antigos.
- Pagamentos idempotentes por consulta, consulta autenticada, quitação simulada, callback protegido e cancelamento/estorno. Removidas rotas de alteração arbitrária e exclusão física de pagamentos.

## Integrações e infraestrutura
- Corrigida a incompatibilidade de `php:latest`: PHP 8.6 excede limites do lockfile e PHP 8.3 fica abaixo de outros limites; adotado PHP 8.4.
- Gateway gRPC Python usa versão publicada 1.76.0; Java conserva versão original 1.77.0 e protocolo interoperável.
- Compose sem nomes globais de containers e com projeto/rede/volumes isolados, configuração por ambiente, healthchecks, SMTP local e credenciais fictícias. Sem bind mount que esconda o `vendor` instalado na imagem Laravel.
- MySQL `clinica_veterinaria`; banco/volumes antigos não foram removidos nem convertidos.
- Eventos de consulta transacionais e eventos de pagamentos persistidos; worker de usuários mantém notificações pendentes. Fila durável, publisher confirms, reconexão, retry SMTP com limite e DLQ para mensagens inválidas.
- Node.js 22 para o consumidor. Imagens não exigem runtimes instalados no Windows. Inicializador PowerShell verifica erros e não encerra serviços indiscriminadamente.

## Interface e demonstração
Identidade fictícia Clínica Viva, layout responsivo em português, login/cadastro, visão geral, animais, agenda, pagamentos, perfil e área da equipe. Recepção escolhe tutor, admin cadastra perfis e a equipe publica vagas futuras por HTTP/gRPC. Templates de e-mail veterinários escapam conteúdo HTML. Seed idempotente cria seis usuários fictícios, quatro animais, dois veterinários e cinco serviços, com vagas futuras. Cliente Python interativo substitui os exemplos médicos para a apresentação.

## Decisões e limites

A divisão de atividades dos cinco integrantes, informada pelo grupo, está padronizada no [README](../README.md#equipe-e-divisão-de-atividades) e no [documento de entrega](entrega-projeto.md). Implementação, testes, documentação e roteiro disponíveis são separados de revisão manual final, slides/ensaio e publicação ainda previstos. Os créditos aos desenvolvedores do projeto original permanecem nesses documentos.
A orientação vigente de 2026 foi fornecida durante a auditoria: exige pelo menos três tecnologias de comunicação e aceita Compose. Sockets, gRPC, HTTP/REST e RabbitMQ atendem a esse critério; RMI e cliente assinante independente do documento médico antigo não são pendências do trabalho atual. O gateway Python/Java permanece útil para demonstrar interoperabilidade. Não há integração bancária, prontuário, estoque ou edição/exclusão de vagas publicadas. Essas operações de vagas não são necessárias aos fluxos previstos (publicar, reservar, cancelar e liberar). Entrega ao menos uma vez pode duplicar mensagens; workers assumem uma instância. A auditoria corrigiu escopo de indicadores/nomes por perfil, pontuação da saudação, JSON inválido, mensagens de erro, outbox de usuários e conteúdo veterinário dos e-mails. Resultados reais e pendências humanas estão em `auditoria-final.md`.
