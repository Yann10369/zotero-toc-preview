param(
    [Parameter(Mandatory=$true)][string]$Zotero,
    [string]$Python = 'python.exe'
)
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path -LiteralPath $Zotero).Path
$profileDir = & $Python -I -B (Join-Path $PSScriptRoot 'prepare.py')
if ($LASTEXITCODE -ne 0 -or (Split-Path -Leaf $profileDir) -notlike 'ztoc-shortcut-*') {
    throw 'Bad test profile'
}
$library = Join-Path $profileDir 'test-library'
if (!(Test-Path -LiteralPath $library -PathType Container)) { throw 'Missing test library' }
Write-Output $profileDir
$proc = Start-Process -FilePath $exe -WindowStyle Hidden -PassThru -ArgumentList @(
    '-no-remote','-headless','-profile', ('"'+$profileDir+'"'),'-datadir', ('"'+$library+'"')
)
$logfile = Join-Path $profileDir 'result.txt'
$lines = @()
for ($i=0; $i -lt 200; $i++) {
    Start-Sleep -Milliseconds 400
    if (Test-Path -LiteralPath $logfile) {
        $lines = @(Get-Content -LiteralPath $logfile -Encoding UTF8)
        if ($lines -match '^(ERROR|DONE)') { break }
    }
}
$lines | Select-Object -Last 9
Write-Output "PASS=$(@($lines | Where-Object {$_ -like 'PASS*'}).Count)"
if ($lines -notcontains 'DONE') { throw "Reader test did not finish. See $profileDir" }
if (!$proc.WaitForExit(12000)) { throw "Test instance still running. See $profileDir" }
