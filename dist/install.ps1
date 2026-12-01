# CRC 3D 3 简体中文补丁 —— 安装脚本
#
#   .\install.ps1                        自动查找游戏目录（当前目录 / 上一级）
#   .\install.ps1 -GameDir D:\crc3d3     指定游戏目录
#   .\install.ps1 -Editor                同时安装到角色编辑器（需管理员权限）
#
param(
    [string]$GameDir = '',
    [switch]$Editor
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Test-GameDir($p) {
    return (Test-Path (Join-Path $p 'CRC 3D 3.exe'))
}

# ---- 定位游戏
if (-not $GameDir) {
    foreach ($cand in @($PWD.Path, (Split-Path -Parent $PWD.Path), (Join-Path $PSScriptRoot '..\..'))) {
        if (Test-GameDir $cand) { $GameDir = (Resolve-Path $cand).Path; break }
    }
}
if (-not (Test-GameDir $GameDir)) {
    Write-Host '没有找到游戏目录。请把本补丁解压到游戏根目录后再运行，或用 -GameDir 指定。' -ForegroundColor Yellow
    Write-Host '  例：.\install.ps1 -GameDir "D:\games\crc3d3"'
    exit 1
}
Write-Host "游戏目录：$GameDir"

# ---- 检查 BepInEx
$bep = Join-Path $GameDir 'BepInEx'
if (-not (Test-Path (Join-Path $bep 'core\BepInEx.dll'))) {
    Write-Host ''
    Write-Host '未检测到 BepInEx。请先完成这一步：' -ForegroundColor Yellow
    Write-Host '  1. 从 github.com/BepInEx/BepInEx/releases 下载 BepInEx_win_x64_5.4.x'
    Write-Host '  2. 解压到游戏根目录（与本脚本所在位置同级）'
    Write-Host '  3. 启动游戏一次，确认生成 BepInEx 文件夹后重新运行本脚本'
    exit 1
}

# ---- 检查补丁内容
$src = Join-Path $PSScriptRoot 'BepInEx'
if (-not (Test-Path $src)) {
    throw "补丁内容缺失：找不到 $src"
}

# ---- BepInEx：防止管理器对象被游戏销毁
# 本作切场景时会连同 BepInEx 的管理器 GameObject 一起销毁，销毁后插件的
# Update / OnGUI 再也不被调用（官方 Troubleshooting 记录了这个现象）。
# 结果就是"插件加载正常，但只有第一幕生效"。打开这个开关让管理器对象藏起来。
$cfg = Join-Path $bep 'config\BepInEx.cfg'
if (Test-Path $cfg) {
    try {
        $txt = [System.IO.File]::ReadAllText($cfg)
        if ($txt -match '(?m)^\s*HideManagerGameObject\s*=\s*false') {
            $txt = [regex]::Replace($txt, '(?m)^\s*HideManagerGameObject\s*=\s*false', 'HideManagerGameObject = true')
            [System.IO.File]::WriteAllText($cfg, $txt, (New-Object System.Text.UTF8Encoding $false))
            Write-Host 'BepInEx.cfg：已设 HideManagerGameObject = true（避免管理器对象被场景销毁）' -ForegroundColor Green
        }
    } catch {
        Write-Host "BepInEx.cfg 写入失败（不影响字体与文本，但建议手动把 HideManagerGameObject 改为 true）：$($_.Exception.Message)" -ForegroundColor Yellow
    }
}

# ---- 定位译文来源
# 两种布局都要支持：
#   A. 发行包：install.ps1 与 BepInEx/ 同级，译文已放进 BepInEx\plugins\...\translations\zh-CN
#   B. 源码树：dist\install.ps1，译文在仓库的 translations\zh-CN
$pluginRel = 'plugins\Crc3d3ChineseFont'
$trBundled = Join-Path $src "$pluginRel\translations\zh-CN"
$trRepo = Join-Path (Split-Path -Parent $PSScriptRoot) 'translations\zh-CN'

$trSrc = $null
# 源码树里仓库的译文最新，优先用它；发行包里没有 ../translations，自然落到随包译文
foreach ($cand in @($trRepo, $trBundled)) {
    if ((Test-Path $cand) -and (Get-ChildItem $cand -Filter *.jsonl -ErrorAction SilentlyContinue)) {
        $trSrc = $cand; break
    }
}
if (-not $trSrc) {
    Write-Host ''
    Write-Host '未找到译文文件，现在安装只会得到字体补丁（中文不再显示方框），界面仍是日文。' -ForegroundColor Red
    Write-Host "  已查找：$trBundled"
    Write-Host "          $trRepo"
    Write-Host '  请重新下载完整的发行包，或从仓库 translations/ 目录补入。'
    Write-Host ''
    $ans = Read-Host '仍要继续安装吗？(y/N)'
    if ($ans -ne 'y') { exit 1 }
}

Copy-Item (Join-Path $src '*') $bep -Recurse -Force

if ($trSrc) {
    $dstTr = Join-Path $bep "$pluginRel\translations\zh-CN"
    New-Item -ItemType Directory -Force -Path $dstTr | Out-Null
    Copy-Item (Join-Path $trSrc '*.jsonl') $dstTr -Force
    $trCount = (Get-ChildItem $dstTr -Filter *.jsonl | Measure-Object).Count
    $trLines = (Get-ChildItem $dstTr -Filter *.jsonl | ForEach-Object { (Get-Content $_.FullName -Encoding UTF8 | Where-Object { $_.Trim() }).Count } | Measure-Object -Sum).Sum
    Write-Host "补丁已安装到主程序（译文 $trCount 个文件 / $trLines 条）。" -ForegroundColor Green
} else {
    Write-Host '补丁已安装到主程序（未包含译文）。' -ForegroundColor Yellow
}

# ---- 角色编辑器（可选）
if ($Editor) {
    $ed = Join-Path $GameDir 'kcesplg_crc3d3'
    if (-not (Test-Path (Join-Path $ed 'CR EditSystem.exe'))) {
        Write-Host '未找到角色编辑器目录，跳过。' -ForegroundColor Yellow
    } else {
        try {
            $ederoot = Join-Path $ed 'BepInEx'
            if (-not (Test-Path (Join-Path $ederoot 'core\BepInEx.dll'))) {
                Write-Host '角色编辑器未安装 BepInEx，跳过。请先在其目录下安装 BepInEx 5。' -ForegroundColor Yellow
            } else {
                Copy-Item (Join-Path $src '*') $ederoot -Recurse -Force
                Write-Host '补丁已安装到角色编辑器。' -ForegroundColor Green
            }
        } catch {
            Write-Host "角色编辑器写入失败（可能需要管理员权限）：$($_.Exception.Message)" -ForegroundColor Yellow
        }
    }
}

Write-Host ''
Write-Host '安装完成。启动游戏，若界面仍是日文，请查看 BepInEx\LogOutput.log。'
Write-Host '卸载：删除 BepInEx\plugins\Crc3d3ChineseFont 即可。'
