param(
    [switch]$Install,
    [string]$Python,
    [string]$MsiPath
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (-not $Python) { $Python = Join-Path $repo '.venv/Scripts/python.exe' }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw 'Create .venv and install backend/requirements.txt first, or pass -Python <python.exe>.'
}

function Find-Office {
    $result = & $Python -X utf8 -c 'from paper_search.services.extraction import find_soffice; print(find_soffice() or "")'
    if ($LASTEXITCODE -ne 0) { throw 'LibreOffice detection failed. Check requirements and PAPER_SEARCH_SOFFICE.' }
    return $result
}

function Install-UserOfficeImage {
    $msi = (Resolve-Path -LiteralPath $MsiPath).Path
    $signature = Get-AuthenticodeSignature -FilePath $msi
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch '(^|, )CN=The Document Foundation(,|$)') {
        throw 'Use a LibreOffice MSI with a valid signature from The Document Foundation.'
    }
    $target = Join-Path $env:LOCALAPPDATA 'Programs/LibreOffice'
    if (Test-Path -LiteralPath $target) { throw "The destination already exists: $target" }
    $arguments = "/a `"$msi`" TARGETDIR=`"$target`" /qn /norestart"
    $installer = Start-Process -FilePath msiexec.exe -ArgumentList $arguments -Wait -PassThru -WindowStyle Hidden
    if ($installer.ExitCode -notin @(0, 3010)) { throw "LibreOffice extraction failed (MSI exit code $($installer.ExitCode))." }
}

$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = Join-Path $repo 'backend/src'
    $office = Find-Office
    if (-not $office) {
        if (-not $Install) {
            throw 'LibreOffice is required for DOC and PPT. Run setup_office.ps1 -Install to install it.'
        }
        if ($MsiPath) {
            Install-UserOfficeImage
        } else {
            $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
            if (-not $winget) {
                throw 'WinGet is unavailable. Download the official LibreOffice MSI and use -Install -MsiPath <file>.'
            }
            & $winget.Source install --id TheDocumentFoundation.LibreOffice --exact --source winget --silent `
                --accept-package-agreements --accept-source-agreements --disable-interactivity
            if ($LASTEXITCODE -ne 0) { throw "LibreOffice installation failed (WinGet exit code $LASTEXITCODE)." }
        }
        $office = Find-Office
        if (-not $office) { throw 'Installed package is not visible. Restart PowerShell and rerun detection.' }
    }
    Write-Output "LibreOffice: $office"
} finally {
    $env:PYTHONPATH = $previousPythonPath
}
