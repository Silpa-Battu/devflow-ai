# Creates the ShopLite demo repository for DevFlow AI.
#   main                       the app as released (version 2.3.0)
#   feature/express-checkout   a pull request with the mistakes DevFlow AI should catch
# Usage (PowerShell, from anywhere):  .\demo\create-demo-repo.ps1              -> C:\devflow-demo
#                                     .\demo\create-demo-repo.ps1 D:\somewhere
param([string]$Target = "C:\devflow-demo")
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

if (Test-Path $Target) { throw "$Target already exists. Delete it or pass another folder." }

function Copy-Tree([string]$From, [string]$To) {
    Get-ChildItem -Path $From -Recurse -File -Force | ForEach-Object {
        $relative = $_.FullName.Substring($From.Length).TrimStart('\', '/')
        $dest = Join-Path $To $relative
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
    }
}

New-Item -ItemType Directory -Path $Target | Out-Null
Copy-Tree (Join-Path $here "base") $Target
Push-Location $Target
try {
    git init -q -b main
    git add -A
    git commit -q -m "ShopLite 2.3.0"
    git checkout -q -b feature/express-checkout
    Copy-Tree (Join-Path $here "pr") $Target
    git add -A
    git commit -q -m "Express checkout with card scanning"
    git checkout -q main
} finally { Pop-Location }

Write-Host ""
Write-Host "Demo repository created at $Target" -ForegroundColor Green
Write-Host "  Try it locally:  devflow check --repo $Target --base main --head feature/express-checkout"
Write-Host "  Put it on GitHub: see demo\README.md"
