param([string]$Compiler = "$PSScriptRoot\..\build\Inno\ISCC.exe")
$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot\.."
$old = $env:PYTHONPATH
function Invoke-ReleaseStep {
    & .\.venv\Scripts\python.exe @args
    if ($LASTEXITCODE -ne 0) { throw "Release step failed $args" }
}
try {
    if (!(Test-Path $Compiler)) { throw 'Supply -Compiler with the full ISCC.exe path for Inno Setup 6.7.3' }
    Invoke-ReleaseStep -m pip check
    if (!(Test-Path .build-tools)) {
        Invoke-ReleaseStep -m pip install --target .build-tools -r packaging/build_requirements.txt
    }
    $env:PYTHONPATH = (Resolve-Path .build-tools).Path
    Invoke-ReleaseStep -m PyInstaller --distpath dist-final --workpath build/final --noconfirm packaging/GhaziX.spec
    Invoke-ReleaseStep packaging/notices.py
    Invoke-ReleaseStep packaging/bundle.py portable
    & $Compiler /Q packaging/GhaziX.iss
    if ($LASTEXITCODE -ne 0) { throw 'Setup compilation failed' }
    Invoke-ReleaseStep packaging/bundle.py source
} finally {
    $env:PYTHONPATH = $old
    Pop-Location
}
