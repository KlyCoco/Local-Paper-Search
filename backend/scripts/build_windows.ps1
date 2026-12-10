param([switch]$ReuseFrontendBuild)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$python = Join-Path $repo '.venv/Scripts/python.exe'
$dist = Join-Path $repo 'dist'
$tools = Join-Path $dist 'packaging-tools'

if (-not $ReuseFrontendBuild) {
    Push-Location (Join-Path $repo 'frontend')
    try {
        npm.cmd ci
        if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
        npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
    } finally {
        Pop-Location
    }
}
if (-not (Test-Path (Join-Path $repo 'frontend/dist/index.html') -PathType Leaf)) {
    throw 'The frontend production build is missing'
}
if (-not (Test-Path (Join-Path $tools 'PyInstaller/__main__.py') -PathType Leaf)) {
    & $python -m pip install --target $tools 'pyinstaller>=6.14,<7'
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller installation failed' }
}

$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = $tools
    & $python -m PyInstaller --noconfirm --onefile --name Local-Paper-Search `
        --distpath $dist --workpath (Join-Path $dist 'work') --specpath $dist `
        --paths (Join-Path $repo 'backend/src') `
        --add-data "$(Join-Path $repo 'frontend/dist'):frontend" `
        --add-data "$(Join-Path $repo 'backend/resources/synonyms.json'):backend/resources" `
        --add-data "$(Join-Path $repo 'data/generated/papers_10000.json'):data/generated" `
        --collect-data jieba --collect-data rapidocr_onnxruntime `
        --hidden-import uvicorn.logging --hidden-import uvicorn.loops.asyncio `
        --hidden-import uvicorn.protocols.http.h11_impl --hidden-import uvicorn.lifespan.on `
        (Join-Path $PSScriptRoot 'desktop_app.py')
    if ($LASTEXITCODE -ne 0) { throw 'Executable build failed' }
} finally {
    $env:PYTHONPATH = $previousPythonPath
}
