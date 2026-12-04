param([Parameter(Mandatory=$true)][string]$Archive,
      [Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference = 'Stop'
$Destination = [System.IO.Path]::GetFullPath($Destination)
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
Expand-Archive -LiteralPath $Archive -DestinationPath $Destination
$exe = Join-Path $Destination 'meshBuilder/meshBuilder.exe'
$report = Join-Path $Destination 'smoke.json'
$work = Join-Path $Destination 'Рабочая папка'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$previousPath = $env:PATH
try {
    # The frozen process must not find the build interpreter or Java on PATH.
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    Remove-Item Env:PYTHONPATH, Env:PYTHONHOME, Env:PYTHONUTF8, Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
    $process = Start-Process -FilePath $exe -ArgumentList @('--smoke-test', "`"$report`"") -WorkingDirectory $work -PassThru
    if (-not $process.WaitForExit(120000)) {
        Stop-Process -Id $process.Id -Force
        throw 'Packaged smoke test exceeded 120 seconds'
    }
    if (Test-Path $report) { Get-Content -LiteralPath $report -Raw }
    if ($process.ExitCode -ne 0) { throw "Packaged smoke test failed: $($process.ExitCode)" }
    $result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
    if (-not $result.ok -or -not $result.frozen -or $result.qt_platform -ne 'windows') {
        throw 'Expected a successful frozen native Windows GUI smoke test'
    }
    # Also exercise the ordinary double-click entry point, without the test flag.
    $gui = Start-Process -FilePath $exe -WorkingDirectory $work -PassThru
    try {
        $end = [DateTime]::UtcNow.AddSeconds(30)
        do {
            Start-Sleep -Milliseconds 200
            $gui.Refresh()
            if ($gui.HasExited) { throw "GUI exited unexpectedly: $($gui.ExitCode)" }
        } while ($gui.MainWindowHandle -eq 0 -and [DateTime]::UtcNow -lt $end)
        if ($gui.MainWindowHandle -eq 0) { throw 'Main GUI window was not created' }
        if ($gui.MainWindowTitle -notlike 'meshBuilder*') { throw "Unexpected window: $($gui.MainWindowTitle)" }
        if (-not $gui.CloseMainWindow()) { throw 'Could not request normal GUI close' }
        if (-not $gui.WaitForExit(15000)) { throw 'GUI did not close normally' }
        if ($gui.ExitCode -ne 0) { throw "GUI closed with error: $($gui.ExitCode)" }
    } finally {
        if (-not $gui.HasExited) { Stop-Process -Id $gui.Id -Force }
    }
    'PASS: portable EXE launched, built/exported a mesh, and closed without external Python on PATH'
} finally {
    $env:PATH = $previousPath
}
