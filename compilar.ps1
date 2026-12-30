param([switch]$SoJanela)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    $cc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    $refs = @('/nologo','/platform:x64','/r:System.Web.Extensions.dll','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:verify\Microsoft.Web.WebView2.Core.dll','/r:verify\Microsoft.Web.WebView2.WinForms.dll')
    & $cc @refs /win32icon:ui/play.ico /out:verify/VikingWindow.exe Verify.cs Shell.cs
    if ($LASTEXITCODE) {throw 'Falha ao compilar o auxiliar WebView2'}
    if ($SoJanela) {return}
    $py = if(Test-Path .\.venv\Scripts\python.exe){'.\.venv\Scripts\python.exe'}else{'python'}
    & $py -m PyInstaller --noconfirm --distpath dist --log-level WARN play.spec
    if ($LASTEXITCODE) {throw 'Falha no PyInstaller'}
    $exe='dist\PlayDownUnlocker.exe'
    $version=& $py -c 'import versao;print(versao.VERSION)'
    Compress-Archive -LiteralPath $exe,'LEIA-ME.txt','verify\LICENSE.txt','verify\NOTICE.txt','verify\UBOL-LICENSE.txt','ui\OFL-Orbitron.txt','ui\OFL-Rajdhani.txt' -DestinationPath "dist\PlayDownUnlocker-$version-Windows.zip" -Force
    Get-FileHash $exe
} finally { Pop-Location }
