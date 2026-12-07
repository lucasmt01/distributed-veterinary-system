param([switch]$SemBuild)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

kubectl config use-context docker-desktop | Out-Null
kubectl get nodes | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Cluster Kubernetes do Docker Desktop indisponivel.' }

if (-not $SemBuild) {
    $builds = @(
        @('-t', 'veterinaria-notificacoes:latest', './servico-notificacoes'),
        @('-t', 'veterinaria-usuario-service:latest', '-f', './servico-usuario/Dockerfile.service', './servico-usuario'),
        @('-t', 'veterinaria-usuario-interface:latest', '-f', './servico-usuario/Dockerfile.interface', './servico-usuario'),
        @('-t', 'veterinaria-pagamentos:latest', './servico-pagamentos'),
        @('-t', 'veterinaria-agendamento:latest', './servico-agendamento'),
        @('-t', 'veterinaria-agendamento-interface:latest', '-f', './servico-agendamento/Dockerfile.gateway', './servico-agendamento'),
        @('-t', 'veterinaria-app-scripts:latest', './scripts')
    )
    foreach ($argsList in $builds) {
        docker build @argsList
        if ($LASTEXITCODE -ne 0) { throw 'Falha no build das imagens Docker.' }
    }
}

$images = @(
    'mysql:8.0',
    'rabbitmq:4.1-management',
    'axllent/mailpit:v1.27',
    'veterinaria-notificacoes:latest',
    'veterinaria-usuario-service:latest',
    'veterinaria-usuario-interface:latest',
    'veterinaria-pagamentos:latest',
    'veterinaria-agendamento:latest',
    'veterinaria-agendamento-interface:latest',
    'veterinaria-app-scripts:latest'
)

$kindNode = (docker ps --filter "name=desktop-control-plane" --format "{{.Names}}" | Select-Object -First 1)
if ($kindNode) {
    Write-Host "Carregando imagens locais no cluster kind ($kindNode)..." -ForegroundColor Cyan
    foreach ($img in $images) {
        Write-Host " -> $img"
        cmd /c "docker save $img | docker exec -i $kindNode ctr -n k8s.io images import -" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Falha ao importar imagem $img para $kindNode." }
    }
}

kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-config.yaml
kubectl apply -f k8s/02-infra.yaml

Write-Host 'Aguardando infraestrutura (MySQL, RabbitMQ, Mailpit)...' -ForegroundColor Cyan
kubectl -n veterinaria rollout status deployment/db --timeout=180s
kubectl -n veterinaria rollout status deployment/rabbitmq --timeout=180s
kubectl -n veterinaria rollout status deployment/mailpit --timeout=120s

kubectl apply -f k8s/03-services.yaml

Write-Host 'Aguardando microsservicos...' -ForegroundColor Cyan
foreach ($dep in @('notificacoes', 'usuario-service', 'usuario-interface', 'pagamentos', 'agendamento', 'agendamento-interface')) {
    kubectl -n veterinaria rollout status "deployment/$dep" --timeout=180s
}

kubectl -n veterinaria delete job app-scripts-seed --ignore-not-found | Out-Null
kubectl apply -f k8s/04-seed-job.yaml
Write-Host 'Executando seed inicial (app-scripts-seed)...' -ForegroundColor Cyan
kubectl -n veterinaria wait --for=condition=complete job/app-scripts-seed --timeout=180s

kubectl -n veterinaria get pods,svc
Write-Host ''
Write-Host 'Stack Kubernetes pronta no namespace veterinaria!' -ForegroundColor Green
Write-Host 'Para acessar no navegador (em Docker Desktop kind, use port-forward):'
Write-Host '  kubectl -n veterinaria port-forward svc/usuario-interface 5500:5000'
Write-Host '  kubectl -n veterinaria port-forward svc/mailpit 8525:8025'
Write-Host '  kubectl -n veterinaria port-forward svc/rabbitmq 15675:15672'
Write-Host '(Se parar o Docker Compose antes com "docker compose stop", pode usar 5000:5000, 8025:8025 e 15672:15672.)'
Write-Host 'Conta ficticia: tutor@example.test | Senha padrao: DemoVet123!'
