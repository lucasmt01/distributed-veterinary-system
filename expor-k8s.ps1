$ErrorActionPreference = 'Stop'
kubectl config use-context docker-desktop | Out-Null

$forwards = @(
    @{ Svc = 'svc/usuario-interface';     Map = '5000:5000';   Url = 'http://localhost:5000' },
    @{ Svc = 'svc/agendamento-interface'; Map = '8080:8080';   Url = 'http://localhost:8080' },
    @{ Svc = 'svc/pagamentos';            Map = '8000:8000';   Url = 'http://localhost:8000' },
    @{ Svc = 'svc/mailpit';               Map = '8025:8025';   Url = 'http://localhost:8025' },
    @{ Svc = 'svc/rabbitmq';              Map = '15672:15672'; Url = 'http://localhost:15672' }
)

$procs = @()
try {
    foreach ($f in $forwards) {
        $p = Start-Process kubectl -ArgumentList '-n', 'veterinaria', 'port-forward', $f.Svc, $f.Map -PassThru -WindowStyle Hidden
        $procs += $p
        Write-Host ("Expondo {0} -> {1}" -f $f.Svc, $f.Url) -ForegroundColor Green
    }
    Write-Host ''
    Write-Host 'Port-forwards ativos. Pressione Ctrl+C para encerrar.' -ForegroundColor Cyan
    while ($true) {
        Start-Sleep -Seconds 2
    }
} finally {
    foreach ($p in $procs) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
