param([switch]$SemBuild)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Inicie o Docker Desktop e aguarde o engine Linux.' }
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Configuracao Compose invalida.' }
$env:COMPOSE_PARALLEL_LIMIT = '1'
if (-not $SemBuild) {
    docker compose build
    if ($LASTEXITCODE -ne 0) { throw 'Falha na construcao das imagens. Consulte a mensagem acima.' }
}
docker compose up -d --wait --wait-timeout 240 db rabbitmq mailpit notificacoes pagamentos usuario-service usuario-interface agendamento agendamento-interface
if ($LASTEXITCODE -ne 0) { throw 'Servicos indisponiveis. Execute docker compose logs --tail 100.' }
docker compose run --rm app-scripts python init_system.py
if ($LASTEXITCODE -ne 0) { throw 'Falha ao popular os dados ficticios.' }
docker compose ps
Write-Host 'Clinica Viva: http://localhost:5000' -ForegroundColor Green
Write-Host 'E-mails: http://localhost:8025 | RabbitMQ: http://localhost:15672'
Write-Host 'Conta ficticia: tutor@example.test | Senha padrao: DemoVet123! (DEMO_PASSWORD no .env)'
