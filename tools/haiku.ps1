# Haiku API anahtarını bu bilgisayarda saklar ve Haiku araçlarını onunla çalıştırır.
#
#   powershell -ExecutionPolicy Bypass -File tools\haiku.ps1 -Gir
#       Anahtarı gizli girişle alır, Anthropic'e ücretsiz bir istekle doğrular ve Windows'un kullanıcıya özel
#       şifrelemesiyle (DPAPI) saklar. Dosyayı yalnızca bu Windows hesabı bu bilgisayarda açabilir.
#
#   powershell -ExecutionPolicy Bypass -File tools\haiku.ps1 tools\haiku_degerlendir.py dist\haiku-ornekler.jsonl --kuru
#       Anahtarı yalnızca bu komutun süresince MAGNETOSPHERE_HAIKU_KEY ortam değişkenine koyar, sonra siler.
#
#   powershell -ExecutionPolicy Bypass -File tools\haiku.ps1 -Sil
#       Saklanan anahtarı siler.
#
# Anahtar hiçbir zaman ekrana, komut satırına ya da depoya yazılmaz. ANTHROPIC_API_KEY kullanılmaz: o değişken
# tanımlıysa Claude Code da onu kullanır ve kullanım API kredisinden düşer.
param(
    [switch]$Gir,
    [switch]$Sil,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Komut
)
$ErrorActionPreference = "Stop"
$klasor = Join-Path $env:APPDATA "Magnetosphere"
$dosya = Join-Path $klasor "haiku-anahtar.dat"

function Test-Anahtar([string]$anahtar) {
    # Modelleri listelemek ücretsizdir; anahtarın geçerli olduğunu gösterir.
    try {
        $null = Invoke-RestMethod -Uri "https://api.anthropic.com/v1/models?limit=1" -Method Get -Headers @{
            "x-api-key" = $anahtar; "anthropic-version" = "2023-06-01" }
        return $true
    } catch {
        Write-Host "Anthropic anahtarı kabul etmedi: $($_.Exception.Message)" -ForegroundColor Red
        return $false
    }
}

if ($Sil) {
    if (Test-Path $dosya) { Remove-Item $dosya -Force; Write-Host "Saklanan anahtar silindi." }
    else { Write-Host "Saklanan anahtar yok." }
    return
}

if ($Gir) {
    $guvenli = Read-Host "Haiku API anahtari (yazdiklarin gorunmez)" -AsSecureString
    $anahtar = [System.Net.NetworkCredential]::new("", $guvenli).Password.Trim()
    if (-not $anahtar.StartsWith("sk-ant-")) {
        Write-Host "Bu bir Anthropic API anahtarına benzemiyor (sk-ant- ile başlamalı). Kaydedilmedi." -ForegroundColor Red
        return
    }
    if (-not (Test-Anahtar $anahtar)) { Write-Host "Kaydedilmedi."; return }
    New-Item -ItemType Directory -Force -Path $klasor | Out-Null
    $guvenli | ConvertFrom-SecureString | Set-Content -Path $dosya -Encoding ascii
    $anahtar = $null
    Write-Host "Anahtar doğrulandı ve şifreli olarak saklandı: $dosya" -ForegroundColor Green
    return
}

if (-not (Test-Path $dosya)) {
    Write-Host "Saklanan anahtar yok. Önce: powershell -ExecutionPolicy Bypass -File tools\haiku.ps1 -Gir" -ForegroundColor Red
    exit 1
}
if (-not $Komut) {
    Write-Host "Kullanım: tools\haiku.ps1 -Gir | -Sil | <python betiği ve argümanları>"
    exit 1
}
$guvenli = Get-Content -Path $dosya | ConvertTo-SecureString
$env:MAGNETOSPHERE_HAIKU_KEY = [System.Net.NetworkCredential]::new("", $guvenli).Password
try {
    $env:PYTHONIOENCODING = "utf-8"
    & python @Komut
    exit $LASTEXITCODE
} finally {
    Remove-Item Env:MAGNETOSPHERE_HAIKU_KEY -ErrorAction SilentlyContinue
}
