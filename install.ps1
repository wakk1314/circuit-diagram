#Requires -Version 5.1
<#
.SYNOPSIS
    把 circuit-diagram 技能安装到豆包 Agent 的技能目录。
.EXAMPLE
    .\install.ps1
    .\install.ps1 -Target "D:\my\skills\circuit-diagram"
#>
param(
    [string]$Target
)

$ErrorActionPreference = "Stop"

if (-not $Target) {
    $Target = Join-Path $env:LOCALAPPDATA "Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\circuit-diagram"
}

$src = $PSScriptRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "未检测到 python，请先安装 Python 3.8 或更高版本。" -ForegroundColor Yellow
}

$srcFull = (Resolve-Path $src).Path.TrimEnd('\')
$tgtFull = $Target.TrimEnd('\')

if ($srcFull -ieq $tgtFull) {
    Write-Host "当前目录就是安装目标，无需复制。" -ForegroundColor Green
}
else {
    if (-not (Test-Path $tgtFull)) {
        New-Item -ItemType Directory -Force -Path $tgtFull | Out-Null
    }
    $exclude = @('.git', '__pycache__', 'scripts\examples\out')
    Get-ChildItem -Path $srcFull -Force | Where-Object { $exclude -notcontains $_.Name } |
        ForEach-Object {
            Copy-Item -Path $_.FullName -Destination $tgtFull -Recurse -Force
        }
    Write-Host "已安装到: $tgtFull" -ForegroundColor Green
}

Write-Host ""
Write-Host "自检命令:" -ForegroundColor Cyan
Write-Host "  python `"$tgtFull\scripts\examples\rc_lowpass.py`""
Write-Host "预期输出: 电路校验：0 个错误，0 个警告"
