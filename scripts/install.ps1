# ONE TRUTH installer for Windows PowerShell.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\install.ps1 [-Dev]
param(
    [switch]$Dev,
    [string]$Repo = "https://github.com/tianya066/onetruth.git"
)

$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"

function Test-Python {
    try {
        $v = & python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))" 2>$null
        if (-not $v) { return $null }
        $parts = $v.Split(".")
        if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 11)) { return $null }
        return $v
    } catch { return $null }
}

$version = Test-Python
if (-not $version) {
    Write-Host "缺少 Python 3.11+。安装建议：" -ForegroundColor Yellow
    Write-Host "  winget install Python.Python.3.12"
    Write-Host "  或 https://www.python.org/downloads/"
    exit 2
}
Write-Host "Python $version"

if ($Dev) {
    Write-Host "开发模式：克隆仓库并 editable 安装"
    if (-not (Test-Path "onetruth")) { git clone $Repo onetruth }
    Set-Location onetruth
    python -m pip install -e .
} else {
    Write-Host "从仓库直接安装"
    python -m pip install --upgrade "git+$Repo"
}

Write-Host ""
Write-Host "安装完成，开始体检：" -ForegroundColor Green
ott doctor

Write-Host ""
Write-Host "下一步："
Write-Host "  ott init demo; ott run --demo --expect-fail"
Write-Host "  ott secure --demo"
