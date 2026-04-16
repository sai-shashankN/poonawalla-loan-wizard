$ErrorActionPreference = "Stop"

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Label,
        [Parameter(Mandatory = $true)]
        [scriptblock]$Action
    )

    Write-Host ""
    Write-Host "==> $Label" -ForegroundColor Cyan
    & $Action
    Write-Host "PASS: $Label" -ForegroundColor Green
}

try {
    Invoke-Step "Running pytest" { python -m pytest }
    Invoke-Step "Compiling Python source" { python -m compileall src }
    Invoke-Step "Building static frontend" { npm run build }

    Write-Host ""
    Write-Host "All verification checks passed." -ForegroundColor Green
}
catch {
    Write-Host ""
    Write-Host "Verification failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
