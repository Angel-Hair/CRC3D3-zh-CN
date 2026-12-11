# CRC3D3 角色编辑器 简体中文补丁 —— 卸载脚本
#
#   .\uninstall.ps1                      自动查找编辑器目录
#   .\uninstall.ps1 -KcesDir D:\kces\kcesplg_crc3d3

param(
    [string]$KcesDir = ''
)

$ErrorActionPreference = 'Stop'

function Test-KcesDir($p) {
    return (Test-Path (Join-Path $p 'CR EditSystem.exe'))
}

if (-not $KcesDir) {
    foreach ($cand in @($PWD.Path, (Split-Path -Parent $PWD.Path), (Join-Path $PSScriptRoot '..'), (Join-Path $PSScriptRoot '../..'))) {
        if (Test-KcesDir $cand) { $KcesDir = (Resolve-Path $cand).Path; break }
    }
}
if (-not (Test-KcesDir $KcesDir)) {
    Write-Host '没有找到角色编辑器目录，请用 -KcesDir 指定。' -ForegroundColor Yellow
    exit 1
}

$pluginDir = Join-Path $KcesDir 'BepInEx\plugins\Crc3d3KcesZh'
if (-not (Test-Path $pluginDir)) {
    Write-Host "未安装：$pluginDir" -ForegroundColor Yellow
    exit 0
}

Remove-Item $pluginDir -Recurse -Force
Write-Host "已卸载：$pluginDir" -ForegroundColor Green
Write-Host '编辑器原文件未被改动过；BepInEx.cfg 的 HideManagerGameObject 保持原样，'
Write-Host '如需还原请自行改回 false（不影响编辑器正常运行）。'
