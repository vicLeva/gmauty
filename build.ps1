# Construit dist\Gmauty.exe et Gmauty.zip. Utilisé tel quel par GitHub Actions.
# Lancer : powershell -ExecutionPolicy Bypass -File build.ps1 [-Version v1.4.0]
param([string]$Version = "")

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Step([string]$Name, [scriptblock]$Command) {
    Write-Host "== $Name"
    & $Command
    if ($LASTEXITCODE) { throw "Échec : $Name" }
}

Invoke-Step "Dépendances" { python -m pip install --quiet -r requirements-build.txt }
Invoke-Step "Tests" { python -m unittest discover -s tests }

# Numéro de version écrit dans l'exe, puis remis à "dev" dans les sources
$init = Join-Path $PSScriptRoot "gmauty\__init__.py"
$original = [IO.File]::ReadAllText($init)
try {
    if ($Version) {
        [IO.File]::WriteAllText($init, $original.Replace('VERSION = "dev"', "VERSION = `"$Version`""))
    }
    $icon = Join-Path $PSScriptRoot "assets\gmauty.ico"
    Invoke-Step "Construction de l'exe" {
        python -m PyInstaller --noconfirm --onefile --windowed --name Gmauty `
            --icon $icon --add-data "$icon;assets" `
            --specpath build --workpath build --distpath dist app.py
    }
} finally {
    [IO.File]::WriteAllText($init, $original)
}

Compress-Archive -Path dist\Gmauty.exe -DestinationPath Gmauty.zip -Force
Write-Host "== Prêt : dist\Gmauty.exe et Gmauty.zip"
