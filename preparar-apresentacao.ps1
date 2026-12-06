param([switch]$SemBuild)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
# Projeto fixo separado da instalação principal e dos testes. Não limpa dados.
$composeArgs = @('compose','--env-file','.env.apresentacao.example','-p','veterinaria-apresentacao','-f','docker-compose.yml','-f','compose.apresentacao.yml')
& docker @composeArgs config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Configuracao de apresentacao invalida.' }
$env:COMPOSE_PARALLEL_LIMIT = '1'
if (-not $SemBuild) {
    & docker @composeArgs build
    if ($LASTEXITCODE -ne 0) { throw 'Falha no build da apresentacao.' }
}
& docker @composeArgs up -d --wait --wait-timeout 240 db rabbitmq mailpit notificacoes pagamentos usuario-service usuario-interface agendamento agendamento-interface
if ($LASTEXITCODE -ne 0) { throw 'Servicos de apresentacao indisponiveis.' }
& docker @composeArgs run --rm --no-deps app-scripts python init_system.py
if ($LASTEXITCODE -ne 0) { throw 'Falha no seed da apresentacao.' }
& docker @composeArgs ps
Write-Host 'Apresentacao: http://localhost:5003 | Emails: http://localhost:8027 | RabbitMQ: http://localhost:15674'
Write-Host 'Dados preservados entre execucoes. Nao execute testes neste projeto. Senha ficticia: DemoVet123!'
