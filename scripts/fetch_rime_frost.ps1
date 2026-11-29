param(
    [string]$Commit = "7c8a908a92fa67fe1be9279b523b3cf95366e27d"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$vendorDir = Join-Path $repoRoot "vendor\rime-frost"
New-Item -ItemType Directory -Force -Path (Join-Path $vendorDir "cn_dicts") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $vendorDir "cn_dicts_cell") | Out-Null

$rawBase = "https://raw.githubusercontent.com/gaboolic/rime-frost/$Commit"
Write-Host "Fetching rime-frost LICENSE and dictionary list at $Commit..."
Invoke-WebRequest -Uri "$rawBase/LICENSE" -OutFile (Join-Path $vendorDir "LICENSE") -TimeoutSec 30

$headers = @{ 'User-Agent' = 'OfflineVoiceIme-PackBuilder'; 'Accept' = 'application/vnd.github+json' }
foreach ($sub in @("cn_dicts", "cn_dicts_cell")) {
    $items = Invoke-RestMethod -Uri "https://api.github.com/repos/gaboolic/rime-frost/contents/${sub}?ref=${Commit}" -Headers $headers
    foreach ($item in $items) {
        if ($item.name -like "*.dict.yaml") {
            $dst = Join-Path (Join-Path $vendorDir $sub) $item.name
            Write-Host "  Downloading $sub/$($item.name)..."
            Invoke-WebRequest -Uri $item.download_url -OutFile $dst -TimeoutSec 60
        }
    }
}
Write-Host "Fetched gaboolic/rime-frost dictionaries into $vendorDir"
