$ErrorActionPreference = "Stop"

$repo = "itsPredzop/EchoDownloadManager"
$apiUrl = "https://api.github.com/repos/$repo/releases/latest"

Write-Host "Fetching latest Echo Download Manager release..." -ForegroundColor Cyan
try {
    $release = Invoke-RestMethod -Uri $apiUrl -Headers @{ "User-Agent" = "EchoInstaller" }
} catch {
    Write-Host "No published release found yet at https://github.com/$repo/releases" -ForegroundColor Yellow
    exit 1
}

$asset = $release.assets | Where-Object { $_.name -like "*Setup*.exe" } | Select-Object -First 1
if (-not $asset) {
    $asset = $release.assets | Where-Object { $_.name -like "*.exe" } | Select-Object -First 1
}
if (-not $asset) {
    Write-Host "No installer (.exe) asset attached to release $($release.tag_name)." -ForegroundColor Yellow
    exit 1
}

$dest = Join-Path $env:TEMP $asset.name
Write-Host "Downloading $($asset.name) ($($release.tag_name))..." -ForegroundColor Cyan
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $dest -UseBasicParsing

Write-Host "Launching setup wizard..." -ForegroundColor Green
Start-Process -FilePath $dest
