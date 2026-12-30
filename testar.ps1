param([switch]$Completo,[switch]$Visual)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
$oldPath=$env:PYTHONPATH
$oldUtf=$env:PYTHONUTF8
try {
    $env:PYTHONPATH=$PSScriptRoot
    $env:PYTHONUTF8='1'
    $py=if(Test-Path .\.venv\Scripts\python.exe){'.\.venv\Scripts\python.exe'}else{'python'}
    $cases=@('local','compare','native','slowdown','queue','previsao','espera','validar','retoma','adaptive','juntos','painel','retry','velocidade','janela','navegar','info','update','aviso')
    foreach($case in $cases){
        Write-Host "Teste $case"
        $extra=@()
        if($case -eq 'adaptive' -and $Completo){$extra+= '--full'}
        & $py -B "testes\test_$case.py" @extra
        if($LASTEXITCODE){throw "Falha no teste $case"}
    }
    if($Visual){
        & $py -B testes\visual_test.py --queue
        if($LASTEXITCODE){throw 'Falha no teste visual'}
    }
} finally {
    $env:PYTHONPATH=$oldPath
    $env:PYTHONUTF8=$oldUtf
    Pop-Location
}
