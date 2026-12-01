# CRC 3D 3 简体中文补丁 —— 卸载脚本
#
#   .\uninstall.ps1                     自动查找游戏目录
#   .\uninstall.ps1 -GameDir D:\crc3d3  指定游戏目录
#
param([string]$GameDir = '')

$ErrorActionPreference = 'Stop'

function Test-GameDir($p) { return (Test-Path (Join-Path $p 'CRC 3D 3.exe')) }

if (-not $GameDir) {
    foreach ($cand in @($PWD.Path, (Split-Path -Parent $PWD.Path))) {
        if (Test-GameDir $cand) { $GameDir = (Resolve-Path $cand).Path; break }
    }
}
if (-not (Test-GameDir $GameDir)) {
    Write-Host '没有找到游戏目录，请用 -GameDir 指定。' -ForegroundColor Yellow
    exit 1
}

$targets = @(
    (Join-Path $GameDir 'BepInEx\plugins\Crc3d3ChineseFont'),
    (Join-Path $GameDir 'kcesplg_crc3d3\BepInEx\plugins\Crc3d3ChineseFont')
)

$removed = 0
foreach ($t in $targets) {
    if (Test-Path $t) {
        try {
            Remove-Item $t -Recurse -Force
            Write-Host "已删除：$t" -ForegroundColor Green
            $removed++
        } catch {
            Write-Host "删除失败（可能被游戏占用）：$t" -ForegroundColor Yellow
        }
    }
}

if ($removed -eq 0) {
    Write-Host '没有找到已安装的补丁。'
} else {
    Write-Host ''
    Write-Host '卸载完成。游戏原始文件未被修改，无需其它操作。'
    Write-Host '注：若曾手动安装过去码资源包，请自行处理，本脚本不会删除它。'
}
