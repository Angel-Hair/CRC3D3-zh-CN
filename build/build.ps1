# 构建汉化插件
#
#   .\build\build.ps1                      自动查找游戏目录（见下）
#   .\build\build.ps1 -GameDir D:\crc3d3   指定游戏目录
#   .\build\build.ps1 -GameDir D:\crc3d3 -SaveGameDir   记住路径（写入仓库根 .gamepath）
#   .\build\build.ps1 -Pack                编译并生成 crc3d3-zh-<version>.zip
#   .\build\build.ps1 -NoBuild             不编译，只用现有 dist 产物打包
#
# 游戏目录解析顺序（与 tools/l10n_lib/paths.py、src/Crc3d3Zh.csproj 一致）：
#   -GameDir → 环境变量 CRC3D3_GAME_DIR → 仓库根 .gamepath → .\game → 同级目录
param(
    [string]$GameDir = '',
    [switch]$Pack,
    [switch]$NoBuild,
    [switch]$SaveGameDir
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$exe = 'CRC 3D 3.exe'
$gamepathFile = Join-Path $repo '.gamepath'

function Test-GameDir([string]$Path) {
    if (-not $Path) { return $false }
    return (Test-Path (Join-Path $Path $exe) -PathType Leaf)
}

function Add-Candidate([string]$Path, [string]$Source) {
    if (-not $Path) { return }
    $p = $Path.Trim()
    if (-not $p) { return }
    if (-not [System.IO.Path]::IsPathRooted($p)) {
        $p = Join-Path (Get-Location).Path $p
    }
    try { $p = [System.IO.Path]::GetFullPath($p) } catch { }
    foreach ($c in $script:candidates) {
        if ($c.Path -ieq $p) { return }
    }
    [void]$script:candidates.Add([pscustomobject]@{ Path = $p; Source = $Source })
}

function Resolve-GameDir {
    $script:candidates = New-Object System.Collections.ArrayList
    Add-Candidate $GameDir '-GameDir'
    Add-Candidate $env:CRC3D3_GAME_DIR 'env:CRC3D3_GAME_DIR'

    if (Test-Path $gamepathFile) {
        $line = Get-Content $gamepathFile -Encoding UTF8 -ErrorAction SilentlyContinue |
            Where-Object { $_.Trim() -and -not $_.Trim().StartsWith('#') } |
            Select-Object -First 1
        if ($line) {
            $p = $line.Trim()
            if (-not [System.IO.Path]::IsPathRooted($p)) { $p = Join-Path $repo $p }
            Add-Candidate $p '.gamepath'
        }
    }

    Add-Candidate (Join-Path $repo 'game') 'game\'
    $parent = Split-Path -Parent $repo
    foreach ($name in @('crc3d3', 'CRC3D3', 'CRC 3D 3')) {
        Add-Candidate (Join-Path $parent $name) 'sibling'
    }
    Get-ChildItem $parent -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        Add-Candidate $_.FullName 'sibling'
    }

    # 1~3 是用户明确指定的：无效就报错，不悄悄退回自动发现
    $authoritative = @('-GameDir', 'env:CRC3D3_GAME_DIR', '.gamepath')
    $tried = New-Object System.Collections.ArrayList
    foreach ($c in $script:candidates) {
        if (Test-GameDir $c.Path) {
            return $c
        }
        if ($authoritative -contains $c.Source) {
            Write-Host ("指定的游戏目录无效：{0}（来源：{1}）" -f $c.Path, $c.Source) -ForegroundColor Yellow
            exit 1
        }
        [void]$tried.Add($c)
    }

    Write-Host '找不到游戏目录：以下位置都没有 "CRC 3D 3.exe"' -ForegroundColor Yellow
    foreach ($c in $tried) {
        Write-Host ("  [{0}] {1}" -f $c.Source, $c.Path)
    }
    Write-Host ''
    Write-Host '三种指定方式（任选其一）：'
    Write-Host '  1) .\build\build.ps1 -GameDir "D:\games\crc3d3" -SaveGameDir'
    Write-Host '  2) $env:CRC3D3_GAME_DIR = "D:\games\crc3d3"'
    Write-Host '  3) 在仓库根建 .gamepath，写入游戏目录（一行；已加入 .gitignore）'
    exit 1
}

if (-not $NoBuild) {
    $resolved = Resolve-GameDir
    $GameDir = $resolved.Path
    Write-Host ("游戏目录: {0}  （来源：{1}）" -f $GameDir, $resolved.Source)

    if ($SaveGameDir) {
        $text = $GameDir + [Environment]::NewLine
        [System.IO.File]::WriteAllText($gamepathFile, $text, (New-Object System.Text.UTF8Encoding $false))
        Write-Host (".gamepath 已写入：{0}" -f $GameDir)
    }

    $env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
    $env:DOTNET_NOLOGO = '1'
    dotnet build (Join-Path $repo 'src\Crc3d3Zh.csproj') -c Release `
        "/p:GameDir=$GameDir" "/p:BepInExDir=$(Join-Path $GameDir 'BepInEx')"
    if ($LASTEXITCODE -ne 0) { throw "编译失败 (exit $LASTEXITCODE)" }
}

# 界面贴图：把 textures/ui-textures-zh.zip 解到 dist（没有发货包就跳过）
& python (Join-Path $repo 'tools\l10n.py') textures deploy
if ($LASTEXITCODE -ne 0) { throw "贴图部署失败 (exit $LASTEXITCODE)" }

# 记录源码哈希：CI 无游戏编不了 DLL，用它可以发现"改了 src 忘了提交 dist"
& python (Join-Path $repo 'build\package.py') --write-build-info
if ($LASTEXITCODE -ne 0) { throw "写入 build-info 失败 (exit $LASTEXITCODE)" }

Write-Host ''
Write-Host '产物：'
Get-ChildItem (Join-Path $repo 'dist') -Recurse -File | ForEach-Object {
    Write-Host ("  {0,10}  {1}" -f $_.Length, $_.FullName.Replace("$repo\", ''))
}

if ($Pack) {
    & python (Join-Path $repo 'build\package.py') --out $repo
    if ($LASTEXITCODE -ne 0) { throw "打包失败 (exit $LASTEXITCODE)" }
}

exit 0
