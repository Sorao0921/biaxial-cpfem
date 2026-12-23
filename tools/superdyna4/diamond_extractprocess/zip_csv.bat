@echo off
setlocal
set "DIAMOND_BATCH=%~f0"
powershell.exe -NoProfile -Command "$text = [IO.File]::ReadAllText($env:DIAMOND_BATCH); & ([ScriptBlock]::Create(($text -split '(?m)^# PowerShell\r?$',2)[1]))"
exit /b %errorlevel%
# PowerShell
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$root = Split-Path -LiteralPath $env:DIAMOND_BATCH
$runs = Get-ChildItem -Path (Join-Path ([WildcardPattern]::Escape($root)) 'seed_*/deg_*/*/run') -Directory
$log = Join-Path $root 'zip_csv_log.txt'
$failed = 0
foreach ($run in $runs) {
    $case = $run.Parent
    $model = '{0}_{1}_{2}' -f $case.Name, $case.Parent.Name, $case.Parent.Parent.Name
    foreach ($field in 'coordinates', 'bunge_euler', 'shear_strain') {
        $stem = "${field}_$model"
        $zip = Join-Path $root "$stem.zip"
        $files = @(Get-ChildItem -LiteralPath $run.FullName -Filter "${stem}_state*.csv" -File)
        if (!$files.Count) { continue }
        if (Test-Path -LiteralPath $zip) {
            $archive = $null
            try {
                $archive = [IO.Compression.ZipFile]::OpenRead($zip)
                $matches = $archive.Entries.Count -eq $files.Count
                foreach ($file in $files) {
                    $entry = $archive.GetEntry($file.Name)
                    if ($null -eq $entry -or $entry.Length -ne $file.Length -or $file.LastWriteTimeUtc -gt (Get-Item -LiteralPath $zip).LastWriteTimeUtc) {
                        $matches = $false
                        break
                    }
                }
                if ($matches) { continue }
            } catch {
                Write-Warning "Existing ZIP could not be verified: $zip"
            } finally {
                if ($null -ne $archive) { $archive.Dispose() }
            }
        }
        for ($attempt = 1; $attempt -le 3; $attempt++) {
            $tmp = Join-Path $root (([guid]::NewGuid()).ToString() + '.zip')
            try {
                Compress-Archive -LiteralPath $files.FullName -DestinationPath $tmp -ErrorAction Stop
                if (Test-Path -LiteralPath $zip) {
                    [IO.File]::Replace($tmp, $zip, $null)
                } else {
                    [IO.File]::Move($tmp, $zip)
                }
                Write-Host "Created $zip"
                break
            } catch {
                $message = $_.Exception.Message
                if ($attempt -lt 3) {
                    Write-Warning "$stem (attempt $attempt/3): $message; retrying in 5 seconds"
                } else {
                    $failed++
                    $line = '{0:yyyy-MM-dd HH:mm:ss} FAILED {1} : {2}' -f (Get-Date), $stem, $message
                    Write-Warning $line
                    Add-Content -LiteralPath $log -Value $line -Encoding UTF8 -ErrorAction Continue
                }
            } finally {
                if (Test-Path -LiteralPath $tmp) {
                    Remove-Item -LiteralPath $tmp -ErrorAction Continue
                }
            }
            if ($attempt -lt 3) { Start-Sleep -Seconds 5 }
        }
    }
}

Write-Host "Finished: $failed failed archive(s)."
if ($failed -gt 0) { Write-Host "See $log"; exit 1 }
exit 0
