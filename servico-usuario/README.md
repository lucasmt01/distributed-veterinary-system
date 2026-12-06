# Tutores e animais — Python/TCP

Inicie pela [raiz do projeto](../README.md). O Compose local inclui a configuração principal; não cria uma instalação divergente.

Flask em 5000 serve a interface Clínica Viva e encaminha operações de domínio ao servidor TCP em `usuario-service:5001`. SQLAlchemy persiste `app_users`, `animais` e `user_notifications` no MySQL compartilhado. bcrypt protege senhas; JWT usa `JWT_SECRET`. Mensagens TCP são JSON com terminador LF, limite de 1 MiB e timeout de 10 segundos.

| REST | Operação |
|---|---|
| `POST /users` | Cadastro público de tutor; outros perfis exigem admin autenticado |
| `POST /users/authenticate` | Login e JWT |
| `POST /users/verify-token` | Validação de token e perfil ativo |
| `GET/PUT/DELETE /users/{id}` | Consulta/edição autorizadas; desativação por admin |
| `GET /users` | Listagem da equipe |
| `GET/POST /animals` | Listagem e cadastro; equipe pode informar `tutor_id` |
| `PUT /animals/{id}` | Edição autorizada, sem transferência de tutor |
| `GET /health` | Verificação real HTTP → TCP → banco |

Membros de enum internos `PATIENT` e `DOCTOR` representam tutor e veterinário; `crm` guarda CRMV. CPF é opcional. Cadastro de animal exige nome e espécie; peso deve ser positivo, nascimento não pode ser futuro. O servidor TCP aplica autorização, mesmo se alguém contornar o gateway. Admin pode alterar `role` por `PUT /users/{id}` com valor de enum, preservando o perfil de tutores que possuem animais.

`bootstrap_demo.py` cria admin fictício somente com `SEED_DEMO=true`. O worker publica eventos pendentes com confirmação AMQP e conexão isolada. Há uma janela entre commit da operação e registro de notificação, descrita na arquitetura. Os proxies `/api/*` e `/payments/{id}` permitem à interface acessar os outros gateways na mesma origem.

Teste atual: `docker compose run --rm --no-deps app-scripts python test_veterinary.py`. `test_all.py`, `user_client.py` e `PLANILHA_ACOES.md` são exemplos históricos do domínio anterior; use `scripts/veterinaria.py` para demonstração atual.
