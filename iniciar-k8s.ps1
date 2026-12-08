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

# Chaves RSA do JWT: geradas uma vez e guardadas apenas no cluster (fora do Git)
$jwtSecret = kubectl -n veterinaria get secret veterinaria-jwt --ignore-not-found -o name
if (-not $jwtSecret) {
    Write-Host 'Gerando par de chaves RSA do JWT...' -ForegroundColor Cyan
    docker run --rm veterinaria-usuario-service:latest python gerar_chaves_jwt.py | kubectl apply -f -
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar as chaves do JWT.' }
}

kubectl apply -f k8s/02-infra.yaml

Write-Host 'Aguardando infraestrutura (MySQL, RabbitMQ, Mailpit)...' -ForegroundColor Cyan
kubectl -n veterinaria rollout status deployment/db --timeout=180s
kubectl -n veterinaria rollout status deployment/rabbitmq --timeout=180s
kubectl -n veterinaria rollout status deployment/mailpit --timeout=120s

Write-Host 'Criando um banco e um usuario MySQL por servico...' -ForegroundColor Cyan
kubectl -n veterinaria delete job db-bootstrap --ignore-not-found | Out-Null
kubectl apply -f k8s/02b-db-bootstrap-job.yaml
kubectl -n veterinaria wait --for=condition=complete job/db-bootstrap --timeout=180s
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar os bancos por servico.' }

kubectl apply -f k8s/03-services.yaml
# Reinicia os pods para pegarem imagens novas com a mesma tag :latest
if (-not $SemBuild) {
    kubectl -n veterinaria rollout restart deployment/notificacoes deployment/usuario-service deployment/usuario-interface deployment/pagamentos deployment/pagamentos-worker deployment/agendamento deployment/agendamento-interface | Out-Null
}

Write-Host 'Aguardando microsservicos...' -ForegroundColor Cyan
foreach ($dep in @('notificacoes', 'usuario-service', 'usuario-interface', 'pagamentos', 'pagamentos-worker', 'agendamento', 'agendamento-interface')) {
    kubectl -n veterinaria rollout status "deployment/$dep" --timeout=300s
}

# Com o schema ja criado pela 1a replica, sobe a 2a (workers concorrentes com SKIP LOCKED)
Write-Host 'Escalando agendamento e usuario-service para 2 replicas...' -ForegroundColor Cyan
kubectl -n veterinaria scale deployment/agendamento deployment/usuario-service --replicas=2 | Out-Null
kubectl -n veterinaria rollout status deployment/agendamento --timeout=300s
kubectl -n veterinaria rollout status deployment/usuario-service --timeout=180s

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
