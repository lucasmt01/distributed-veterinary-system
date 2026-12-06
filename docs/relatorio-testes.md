# Relatório de testes

Auditoria de 05/12/2026, com orientação Projeto Final/2026 como referência vigente. Resultados detalhados, bugs, rastreabilidade e limites estão em [auditoria-final.md](auditoria-final.md).

## Resultados executados

| Suíte | Aprovados | Reprovados na rodada final | Evidência |
|---|---:|---:|---|
| Integração existente, serviços reais | 18/18 | 0 | `test-results/auditoria/integration.json` |
| Auditoria independente, serviços reais | 11/11 | 0 | `test-results/auditoria/audit-integration.json` |
| Playwright existente | 11 verificações | 0 | `test-results/auditoria/ui.json` |
| Playwright adicional, quatro perfis | 16 verificações | 0 | `test-results/auditoria/audit-ui.json` |
| Laravel, exemplos herdados | 2 testes | 0 | Saída de `php artisan test` |
| Spring, contexto real/JUnit 5 | 1 teste | 0 | `test-results/auditoria/spring/TEST-*.xml` |

Não somar esses números a subverificações de concorrência, autorização e recuperação como se fossem independentes: há sobreposição entre suítes. Laravel herdado não prova pagamento; as integrações reais e os fluxos de navegador o exercitam. Spring foi executado em container separado, com MySQL/RabbitMQ reais na rede de testes, e Surefire 3.5.2 para descobrir JUnit 5.

Integrações cobrem cadastro, duplicidade, senhas/dados inválidos, tutores distintos, animais/edição, catálogo, vagas, publicação pela equipe, sobreposição, reserva, pagamento, callback, cancelamento/estorno, reabertura de vaga, isolamento, alteração de perfis, desativação, TCP fragmentado de 12 KiB, JSON AMQP inválido em DLQ e SMTP capturado.

A auditoria adicional verifica JSON não objeto/malformado, limites de campos, erros sem SQL/stack, token adulterado, tentativa de SQL injection, totais globais autorizados, isolamento da listagem, edição de animal pela equipe sem tutor redundante, revogação nos três serviços, contratos TCP inválidos com LF e rollback do cadastro quando o outbox não pode persistir. A indisponibilidade da tabela de eventos foi injetada apenas na base isolada, por renomeação temporária revertida em finally.

Concorrência adicional: duas reservas simultâneas da mesma vaga responderam **201 e 409**; consulta SQL comprovou **uma consulta ativa** antes do cancelamento. Duas quitações simultâneas retornaram 200, com **um pagamento e uma tarefa de confirmação**. Seis e-mails esperados do ciclo completo foram capturados, sem eventos extras nesse fluxo idempotente. Evidências: `concurrency.json`, `schema.json`, `email-context.json`.

Playwright adicional executou cadastro, saudação com nome contendo vírgula, dois animais, edição, XSS exibido como texto, restauração de sessão, catálogo/vagas, reserva/pagamento, logout, indicadores tutor/admin/recepção, nome do animal de outro tutor na administração, troca de filtro sem mudar total global, cadastro de veterinária/publicação de vaga, perfil de veterinário, edição de perfil, cancelamento/estorno/histórico e mobile sem overflow. Onze capturas fictícias em `docs/evidencias/`, inspecionadas visualmente; sem redesign.

## Falhas e recuperação

Orquestração executada por `scripts/audit_failures.ps1`, exclusivamente no projeto **veterinaria-teste**, restaurando componentes em finally. Nenhum volume, registro ou container de outro projeto foi removido.

| Cenário | Evidência observada | Resultado |
|---|---|---|
| SMTP interrompido | Mensagem observada na fila retry TTL, serviço restaurado e mesma sonda no Mailpit | Aprovado |
| RabbitMQ interrompido | Cadastro continuou, evento persistido, reconexão e captura após retorno | Aprovado |
| Pagamentos interrompidos | Duas reservas aceitas, uma cancelada durante a falha, tarefas com tentativas pendentes; após retorno pagamentos pendente/cancelado e posterior confirmação/estorno | Aprovado |
| Reinício MySQL e aplicação | Contagens e hashes SHA-256 iguais em cinco tabelas | Aprovado |

Evidências: `test-results/auditoria/resilience.json`, `payment-recovery.json`, `persistence-before.json`, `persistence-after.json`. No snapshot de persistência havia 21 usuários, 16 animais, 7 consultas, 71 horários e 7 pagamentos. Esses números descrevem aquele instante; testes seguintes acrescentaram dados sem invalidar a comparação. Não se provou e-mail exatamente uma vez em todas as janelas de queda.

## Reprodução

O README contém a inicialização completa do projeto isolado, portas, seed e comandos de integração. Não executar suites simultâneas na mesma base. Exemplos:

```powershell
docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml run --rm --no-deps app-scripts python test_veterinary.py
docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml run --rm --no-deps app-scripts python audit_retest.py
docker compose --env-file .env.test.example -p veterinaria-teste -f docker-compose.yml -f compose.test.yml run --rm --build --no-deps spring-test
.\scripts\audit_failures.ps1
```

Playwright possui package e lockfile versionáveis em `scripts/`: `npm.cmd ci --prefix scripts`, depois `npx playwright install chromium` na pasta scripts. Usar `WEB_URL=http://localhost:5002`, `RESULTS_DIR=test-results/auditoria` e executar separadamente `node scripts/test_ui.cjs` e `node scripts/audit_ui.cjs`. `CHROME_PATH` é opcional. Nesta máquina foi usado Chrome headless; a rodada final do teste padrão utilizou as dependências instaladas por `npm ci` em `scripts/node_modules`, sem require de `tmp/`.

O inicializador principal foi executado com build completo e com `-SemBuild`. Instalação nova foi validada em projeto/volumes isolados, a partir do working tree. Não equivale a clone do remoto já publicado: as mudanças ainda precisam de revisão e publicação humana.

## Falhas intermediárias e limites

Antes das correções foram reproduzidos os bugs da saudação, nome do animal e contagem, e 500/HTML com JSON fora do formato. A primeira automação adicional usou seletor inadequado de botão; corrigido. A segunda encontrou navegação forçada no fim da restauração de sessão; aplicação corrigida. Uma repetição selecionou profissional antigo por nome fictício repetido; o teste usa agora o ID único recém-criado. A primeira injeção de falha por trigger foi bloqueada por privilégio MySQL; nenhuma permissão de produção foi alterada, e o teste foi refeito por falha reversível na tabela isolada. Rodadas finais passaram.

Na adaptação anterior houve falhas de PHP/lockfile, dependência gRPC inexistente, expressão SQL com CPF e ambiente filtrado pelo reload Laravel; permanecem corrigidas. SMTP externo, cobrança real, carga, múltiplas réplicas, TLS e testes de penetração completos não foram realizados. As diferenças de RPC/RMI/cliente assinante do PDF médico antigo não são lacunas na orientação vigente de 2026.
