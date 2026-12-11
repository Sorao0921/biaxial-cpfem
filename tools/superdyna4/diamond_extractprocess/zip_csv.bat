@echo off
setlocal
set "DIAMOND_BATCH=%~f0"
powershell.exe -NoProfile -Command "$text = [IO.File]::ReadAllText($env:DIAMOND_BATCH); & ([ScriptBlock]::Create(($text -split '(?m)^# PowerShell\r?$',2)[1]))"
exit /b %errorlevel%
# PowerShell
$ErrorActionPreference = 'Stop'
$root = Split-Path -LiteralPath $env:DIAMOND_BATCH
$runs = Get-ChildItem -Path (Join-Path ([WildcardPattern]::Escape($root)) 'seed_*/deg_*/*/run') -Directory
foreach ($run in $runs) {
    $case = $run.Parent
    $model = '{0}_{1}_{2}' -f $case.Name, $case.Parent.Name, $case.Parent.Parent.Name
    foreach ($field in 'coordinates', 'bunge_euler', 'shear_strain') {
        $stem = "${field}_$model"
        $zip = Join-Path $root "$stem.zip"
        if (Test-Path -LiteralPath $zip) { continue }
        $files = @(Get-ChildItem -LiteralPath $run.FullName -Filter "${stem}_state*.csv" -File)
        if (!$files.Count) { continue }
        $tmp = Join-Path $root (([guid]::NewGuid()).ToString() + '.zip')
        try {
            Compress-Archive -LiteralPath $files.FullName -DestinationPath $tmp
            [IO.File]::Move($tmp, $zip)
            Write-Host "Created $zip"
        } finally {
            if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp }
        }
    }
}
