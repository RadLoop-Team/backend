param(
    [ValidateSet('check','start','status','stop','backup')]
    [string]$Action = 'start',
    [ValidateRange(1,65535)][int]$Port = 18182,
    [switch]$ApiOnly
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $HOME '.conda\envs\rad-loop\python.exe'
if ($env:CONDA_DEFAULT_ENV -eq 'rad-loop' -and $env:CONDA_PREFIX) {
    $python = Join-Path $env:CONDA_PREFIX 'python.exe'
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Activate the rad-loop Conda environment first.'
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $options = @('-B','-X','utf8','-m','scripts.dev',$Action,'--port',$Port)
    if ($ApiOnly) { $options += '--api-only' }
    & $python @options
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
