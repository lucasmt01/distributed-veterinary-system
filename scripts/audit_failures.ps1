# Somente recursos do ambiente de testes. Não remove containers nem volumes.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Join-Path $PSScriptRoot '..')
$composeArgs = @('compose','--env-file','.env.test.example','-p','veterinaria-teste','-f','docker-compose.yml','-f','compose.test.yml')
function Invoke-TestCompose([string[]]$Arguments) {
    & docker @composeArgs @Arguments
    if ($LASTEXITCODE -ne 0) { throw ('Falha no Compose de teste: ' + ($Arguments -join ' ')) }
}
function Invoke-Probe([string]$Mode) { Invoke-TestCompose @('run','--rm','--no-deps','app-scripts','python','failure_probe.py',$Mode) }
try {
    Invoke-TestCompose @('stop','mailpit')
    Invoke-Probe 'smtp-publish'
    Invoke-Probe 'wait-retry'
} finally { Invoke-TestCompose @('start','mailpit') }
Invoke-Probe 'wait-email'
try {
    Invoke-TestCompose @('stop','rabbitmq')
    Invoke-Probe 'broker-publish'
} finally { Invoke-TestCompose @('start','rabbitmq') }
Invoke-Probe 'wait-email'
try {
    Invoke-TestCompose @('stop','pagamentos')
    Invoke-TestCompose @('run','--rm','--no-deps','app-scripts','python','audit_payment_probe.py','create')
} finally { Invoke-TestCompose @('start','pagamentos') }
Invoke-TestCompose @('run','--rm','--no-deps','app-scripts','python','audit_payment_probe.py','recover')
# Nenhum outro teste deve alterar dados durante a comparação de hashes.
Invoke-Probe 'snapshot'
$services = @('db','usuario-service','usuario-interface','agendamento','agendamento-interface','pagamentos','notificacoes')
try {
    Invoke-TestCompose (@('stop') + $services)
} finally {
    Invoke-TestCompose (@('up','-d','--wait','--wait-timeout','180') + $services)
}
Invoke-Probe 'compare'
Invoke-TestCompose @('ps')
