# Publica o bundle, roda um job e resume o resultado de cada tarefa (com a linha RESULTADO_*).
# Uso: .\scripts\databricks\rodar_job.ps1 -Job pipeline_dados [-Perfil passos-magicos] [-SemDeploy]
param(
    [Parameter(Mandatory = $true)][string]$Job,
    [string]$Perfil = "passos-magicos",
    [switch]$SemDeploy
)
$db = (Get-Command databricks -ErrorAction SilentlyContinue).Source
if (-not $db) {
    $db = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter databricks.exe |
        Select-Object -First 1).FullName
}
if (-not $SemDeploy) {
    & $db bundle deploy -p $Perfil 2>&1 | Select-String -Pattern "Uploading|Created|Updated|Resources|Error" |
        ForEach-Object { $_.Line }
}
$resumo = & $db bundle summary -p $Perfil -o json 2>$null | ConvertFrom-Json
$jobId = $resumo.resources.jobs.$Job.id
$inicio = Get-Date
& $db bundle run $Job -p $Perfil 2>&1 | Out-Null
"job $Job (id $jobId) terminou em $([int]((Get-Date) - $inicio).TotalSeconds) s"
$ultimo = (& $db jobs list-runs --job-id $jobId --limit 1 -p $Perfil -o json 2>$null | ConvertFrom-Json)[0]
$run = & $db jobs get-run $ultimo.run_id -p $Perfil -o json 2>$null | ConvertFrom-Json
"estado: $($run.state.life_cycle_state) / $($run.state.result_state)"
foreach ($t in $run.tasks) {
    "  tarefa $($t.task_key): $($t.state.result_state)"
    $saida = & $db jobs get-run-output $t.run_id -p $Perfil -o json 2>$null | ConvertFrom-Json
    if ($saida.error) { "    erro: $($saida.error)" }
    ($saida.logs -split "`n") | Where-Object { $_ -like 'RESULTADO_*' } | ForEach-Object { "    $_" }
}
