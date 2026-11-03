param([switch]$OfflineData)

$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskUv = Get-Command uv -ErrorAction SilentlyContinue
if ($null -eq $taskUv) {
    throw 'Instale uv conforme https://docs.astral.sh/uv/getting-started/installation/ e abra outro PowerShell.'
}

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Comando falhou (exit $LASTEXITCODE): $Executable" }
}

Push-Location -LiteralPath $taskRoot
try {
    $taskPython = Join-Path $taskRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $taskPython)) {
        Invoke-Checked -Executable $taskUv.Source -Arguments @('venv', '--python', '3.11.15', '.venv')
    }
    Invoke-Checked -Executable $taskPython -Arguments @('-c', 'import sys; assert sys.version_info[:2] == (3,11), "O ambiente GPU deve usar Python 3.11"')
    Invoke-Checked -Executable $taskUv.Source -Arguments @('pip','install','--python',$taskPython,'--link-mode','copy','torch==2.9.1','--index-url','https://download.pytorch.org/whl/cu128')
    Invoke-Checked -Executable $taskUv.Source -Arguments @('pip','install','--python',$taskPython,'--link-mode','copy','-r','requirements/student-windows-py311.lock')
    $taskBootstrap = @('-m','cladder_lab.bootstrap')
    if ($OfflineData) { $taskBootstrap += '--offline' }
    Invoke-Checked -Executable $taskPython -Arguments $taskBootstrap
    Invoke-Checked -Executable $taskPython -Arguments @('-m','cladder_lab.distillation','prepare')
    Invoke-Checked -Executable $taskPython -Arguments @('-m','cladder_lab.distillation','resources')
    Write-Output 'Ambiente preparado. Nenhum treino ou chamada paga foi iniciado. Consulte README.md para o teste curto.'
} finally {
    Pop-Location
}
