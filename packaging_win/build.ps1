$ErrorActionPreference = 'Stop'
Set-Location "$PSScriptRoot\.."
$version = (Get-Content VERSION -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid VERSION' }
$compiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $compiler)) { throw 'Install Inno Setup 6.3+ (including Russian language)' }
$runtime = "$PSScriptRoot\WebView2.exe"
if (!(Test-Path $runtime)) {
    Invoke-WebRequest 'https://go.microsoft.com/fwlink/?LinkId=2124701' -OutFile $runtime
}
$signature = Get-AuthenticodeSignature $runtime
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation,') {
    throw 'WebView2 installer signature check failed'
}
python -m PyInstaller --clean --noconfirm --onefile --windowed --name Insignia --icon packaging_win/Insignia.ico --add-data "web/dist:web/dist" --add-data "rules.yaml:." --add-data "VERSION:." --hidden-import sqlalchemy.dialects.sqlite --collect-submodules uvicorn --collect-data webview --collect-binaries webview --hidden-import webview.platforms.edgechromium --hidden-import webview.platforms.winforms desktop.py
if ($LASTEXITCODE) { throw 'PyInstaller failed' }
& $compiler "/DAppVersion=$version" "$PSScriptRoot\Insignia.iss"
if ($LASTEXITCODE) { throw 'Inno Setup failed' }
Compress-Archive -Path dist/Insignia.exe,start.cmd,README.md,examples -DestinationPath dist/Insignia-Windows.zip -Force
