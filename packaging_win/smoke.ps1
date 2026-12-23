# Only for disposable GitHub runners. Never uninstall a user's existing copy.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true') { throw 'CI only' }
Set-Location "$PSScriptRoot\.."
$version = (Get-Content VERSION -Raw).Trim()
$app = "$env:LOCALAPPDATA\Programs\Insignia Diagnostics"
$data = "$env:LOCALAPPDATA\Insignia Diagnostics"
if ((Test-Path $app) -or (Test-Path $data)) { throw 'Expected a clean runner' }

function Invoke-CheckedProgram([string]$File, [string[]]$Arguments) {
    $proc = Start-Process -FilePath $File -ArgumentList $Arguments -PassThru
    if (!$proc.WaitForExit(240000)) { throw "Timeout: $File" }
    if ($proc.ExitCode -ne 0) { throw "Exit $($proc.ExitCode): $File" }
}

$setup = ".\dist\Insignia-Diagnostics-Setup-$version.exe"
$flags = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-')
try {
    Invoke-CheckedProgram $setup $flags
    if (!(Test-Path "$app\installed.ini")) { throw 'Installation marker missing' }
    Invoke-CheckedProgram "$app\Insignia.exe" @('--smoke-test')
    $database = "$data\insignia.sqlite"
    $before = (Get-FileHash $database).Hash
    Invoke-CheckedProgram $setup $flags
    if ((Get-FileHash $database).Hash -ne $before) { throw 'Database changed during upgrade' }
    Invoke-CheckedProgram "$app\unins000.exe" $flags
    if ((Test-Path "$app\Insignia.exe") -or (Get-FileHash $database).Hash -ne $before) {
        throw 'Uninstall check failed'
    }
} finally {
    if (Test-Path "$data\desktop.log") { Get-Content "$data\desktop.log" -Tail 50 }
}
