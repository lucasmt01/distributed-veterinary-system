# Clientes e validação veterinária

Todos os comandos abaixo são executados da raiz do projeto com Docker Compose. Requerem os serviços iniciados. Dados fictícios e senha padrão estão no README principal.

| Ação | Comando |
|---|---|
| Popular demonstração/renovar vagas futuras | `docker compose run --rm app-scripts python init_system.py` |
| Cliente interativo REST | `docker compose run --rm app-scripts python veterinaria.py` |
| Validar fluxos reais de integração | `docker compose run --rm app-scripts python test_veterinary.py` |
| Guardar snapshot de persistência | `docker compose run --rm app-scripts python failure_probe.py snapshot` |
| Comparar após reiniciar | `docker compose run --rm app-scripts python failure_probe.py compare` |

No cliente interativo, faça login e escolha: 1 listar animais; 2 cadastrar animal; 3 catálogo; 4 horários; 5 agendar; 6 listar consultas; 7 cancelar; 8 consultar/quitar pagamento simulado. Cadastro inicial e edição de animais/perfil também estão na interface web.

`test_veterinary.py` cria contas isoladas com identificador aleatório, usa REST real, testa TCP fragmentado, concorrência e captura SMTP. Os dados permanecem para auditoria; não há limpeza destrutiva. Resultado em `test-results/integration.json`. `failure_probe.py` é uma sonda auxiliar: parar/iniciar os serviços é feito explicitamente no Compose. Consulte `docs/relatorio-testes.md` para procedimentos de falha.

As contas únicas não isolam a base por si só. **Prefira executar testes no projeto `veterinaria-teste`**, conforme [README principal](../README.md#testes-e-cliente), usando `.env.test.example` e `compose.test.yml`; resultados em `test-results/auditoria/`. Nunca execute suites na base `veterinaria-apresentacao`. Os comandos simples da tabela usam a instalação principal e acrescentam registros nela.

| Ferramenta atual | Finalidade |
|---|---|
| `audit_retest.py` | Validação independente de autorização, entradas, SQL, concorrência, e-mails e atomicidade do outbox; exige ambiente isolado |
| `audit_ui.cjs` / `test_ui.cjs` | Playwright real; instalar com `npm ci` na pasta scripts, usar Chromium ou `CHROME_PATH` opcional |
| `audit_failures.ps1` | Falhas SMTP/broker/pagamentos e persistência, somente no projeto de testes; restaura serviços |
| `audit_payment_probe.py` | Sonda de reserva/cancelamento enquanto pagamentos está indisponível e sua recuperação |
| `audit_state.py` | Conferência somente leitura de referências, duplicidade e outboxes |
| `verify_demo.py` | Conferência somente leitura da base inicial limpa e idempotência do seed |

Não executar as suites simultaneamente na mesma base. Para apresentação limpa, usar `preparar-apresentacao.ps1` na raiz. Os arquivos necessários estão no repositório e nas imagens; `tmp/` e evidências locais de resultados não são dependências de execução.

O Dockerfile gera a imagem cliente. Para execução interativa fora da rede Compose, adapte `API_USUARIOS` para o gateway HTTP acessível. Não é realizado push automático para Docker Hub.

Scripts individuais médicos herdados e `testar-sistema-completo.py` são históricos e usam contratos/credenciais anteriores; não use como validação do domínio veterinário. A versão atual é `veterinaria.py` + `test_veterinary.py`.
