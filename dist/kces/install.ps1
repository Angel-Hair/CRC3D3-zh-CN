# CRC3D3 角色编辑器 简体中文补丁 —— 安装脚本
#
#   .\install.ps1                        自动查找编辑器目录（当前目录 / 上一级）
#   .\install.ps1 -KcesDir D:\kces\kcesplg_crc3d3    指定编辑器目录
#
# 编辑器是独立程序，不必和《CRC 3D 3》放在一起；脚本只认 "CR EditSystem.exe"。

param(
    [string]$KcesDir = ''
)

$ErrorActionPreference = 'Stop'

function Test-KcesDir($p) {
    return (Test-Path (Join-Path $p 'CR EditSystem.exe'))
}

# ---- 定位编辑器
if (-not $KcesDir) {
    foreach ($cand in @($PWD.Path, (Split-Path -Parent $PWD.Path), (Join-Path $PSScriptRoot '..'), (Join-Path $PSScriptRoot '../..'))) {
        if (Test-KcesDir $cand) { $KcesDir = (Resolve-Path $cand).Path; break }
    }
}
if (-not (Test-KcesDir $KcesDir)) {
    Write-Host '没有找到角色编辑器目录（应包含 "CR EditSystem.exe"）。' -ForegroundColor Yellow
    Write-Host '  例：.\install.ps1 -KcesDir "D:\kces\kcesplg_crc3d3"'
    Write-Host '  通常它是游戏目录下的 kcesplg_crc3d3 文件夹，也可以被放在别处。'
    exit 1
}
Write-Host "编辑器目录：$KcesDir"

# ---- 检查 BepInEx
$bep = Join-Path $KcesDir 'BepInEx'
if (-not (Test-Path (Join-Path $bep 'core\BepInEx.dll'))) {
    Write-Host ''
    Write-Host '未检测到 BepInEx。请先完成这一步：' -ForegroundColor Yellow
    Write-Host '  1. 从 github.com/BepInEx/BepInEx/releases 下载 BepInEx_win_x64_5.4.x'
    Write-Host '  2. 解压到编辑器目录（与 CR EditSystem.exe 同级）'
    Write-Host '  3. 启动一次编辑器，确认生成 BepInEx 文件夹后重新运行本脚本'
    exit 1
}

# ---- 检查补丁内容
$src = Join-Path $PSScriptRoot 'BepInEx'
if (-not (Test-Path $src)) {
    throw "补丁内容缺失：找不到 $src"
}

# ---- BepInEx：防止管理器对象被场景销毁
# 与本体同源的问题：切场景时 BepInEx 的管理器 GameObject 会被一起销毁。
# 本插件的界面刷新不依赖它（只挂 Harmony 与静态事件），但这一项打开更稳妥。
$cfg = Join-Path $bep 'config\BepInEx.cfg'
if (Test-Path $cfg) {
    try {
        $txt = [System.IO.File]::ReadAllText($cfg)
        if ($txt -match '(?m)^\s*HideManagerGameObject\s*=\s*false') {
            $txt = [regex]::Replace($txt, '(?m)^\s*HideManagerGameObject\s*=\s*false', 'HideManagerGameObject = true')
            [System.IO.File]::WriteAllText($cfg, $txt, (New-Object System.Text.UTF8Encoding $false))
            Write-Host 'BepInEx.cfg：已设 HideManagerGameObject = true'
        }
    } catch {
        Write-Host "BepInEx.cfg 写入失败（不影响汉化，可手动把 HideManagerGameObject 改为 true）：$($_.Exception.Message)" -ForegroundColor Yellow
    }
}

# ---- 安装
try {
    Copy-Item (Join-Path $src '*') $bep -Recurse -Force
} catch {
    Write-Host "写入失败（编辑器装在 Program Files 之类的位置时需要管理员权限）：$($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  用管理员身份打开 PowerShell 再运行一次。'
    exit 1
}

$pluginDir = Join-Path $bep 'plugins\Crc3d3KcesZh'
$trCount = (Get-ChildItem (Join-Path $pluginDir 'translations\zh-CN') -Filter *.jsonl -ErrorAction SilentlyContinue | Measure-Object).Count
Write-Host "补丁已安装（译文 $trCount 个文件）。" -ForegroundColor Green

Write-Host ''
Write-Host '启动编辑器。第一次启动后进 配置 → 系统语言，选「简体中文」；'
Write-Host '也可以在插件配置里打开 Language/ForceOnStartup 让它自动切。'
Write-Host ''
Write-Host '确认是否生效：看 BepInEx\LogOutput.log，应有这几行：'
Write-Host '  [Info   :CRC3D3 KCES Chinese Patch] font active: ...'
Write-Host '  [Info   :CRC3D3 KCES Chinese Patch] language: 中文选项已打开'
Write-Host '  [Info   :CRC3D3 KCES Chinese Patch] TMP/UGUI hooks installed: N'
Write-Host ''
Write-Host '卸载：删除 BepInEx\plugins\Crc3d3KcesZh 即可，编辑器原文件未被改动。'
