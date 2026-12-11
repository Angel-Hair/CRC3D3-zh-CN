# 构建汉化插件（主游戏 + 角色编辑器两个产物）
#
#   .\build\build.ps1                      自动查找游戏目录（见下）
#   .\build\build.ps1 -GameDir D:\games\crc3d3 -SaveGameDir   记住游戏路径（写仓库根 .gamepath）
#   .\build\build.ps1 -KcesDir D:\kces\kcesplg_crc3d3 -SaveKcesDir   指定并记住编辑器路径（.kcespath）
#   .\build\build.ps1 -Pack                编译并生成两个 zip
#   .\build\build.ps1 -NoBuild             不编译，只用现有 dist 产物打包
#   .\build\build.ps1 -OnlyCrc / -OnlyKces 只处理其中一个产物
#
# 目录解析顺序（与 tools/l10n_lib/paths.py、src/*.csproj 一致）：
#   游戏目录：  -GameDir → CRC3D3_GAME_DIR → .gamepath → .\game → 同级目录
#   编辑器目录：-KcesDir → CRC3D3_KCES_DIR → .kcespath → <游戏目录>\kcesplg_crc3d3 → 同级目录
param(
    [string]$GameDir = '',
    [string]$KcesDir = '',
    [switch]$Pack,
    [switch]$NoBuild,
    [switch]$SaveGameDir,
    [switch]$SaveKcesDir,
    [switch]$OnlyCrc,
    [switch]$OnlyKces
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$exe = 'CRC 3D 3.exe'
$kcesExe = 'CR EditSystem.exe'
$gamepathFile = Join-Path $repo '.gamepath'
$kcespathFile = Join-Path $repo '.kcespath'

function Test-GameDir([string]$Path) {
    if (-not $Path) { return $false }
    return (Test-Path (Join-Path $Path $exe) -PathType Leaf)
}

function Test-KcesDir([string]$Path) {
    if (-not $Path) { return $false }
    return (Test-Path (Join-Path $Path $kcesExe) -PathType Leaf)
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

function Resolve-KcesDir([string]$GameRoot) {
    $script:candidates = New-Object System.Collections.ArrayList
    Add-Candidate $KcesDir '-KcesDir'
    Add-Candidate $env:CRC3D3_KCES_DIR 'env:CRC3D3_KCES_DIR'

    if (Test-Path $kcespathFile) {
        $line = Get-Content $kcespathFile -Encoding UTF8 -ErrorAction SilentlyContinue |
            Where-Object { $_.Trim() -and -not $_.Trim().StartsWith('#') } |
            Select-Object -First 1
        if ($line) {
            $p = $line.Trim()
            if (-not [System.IO.Path]::IsPathRooted($p)) { $p = Join-Path $repo $p }
            Add-Candidate $p '.kcespath'
        }
    }

    if ($GameRoot) { Add-Candidate (Join-Path $GameRoot 'kcesplg_crc3d3') 'game\kcesplg_crc3d3' }
    $parent = Split-Path -Parent $repo
    foreach ($name in @('kcesplg_crc3d3', 'kces', 'KCES')) {
        Add-Candidate (Join-Path $parent $name) 'sibling'
    }

    $authoritative = @('-KcesDir', 'env:CRC3D3_KCES_DIR', '.kcespath')
    foreach ($c in $script:candidates) {
        if (Test-KcesDir $c.Path) { return $c }
        if ($authoritative -contains $c.Source) {
            Write-Host ("指定的编辑器目录无效：{0}（来源：{1}）" -f $c.Path, $c.Source) -ForegroundColor Yellow
            exit 1
        }
    }
    return $null
}

$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:DOTNET_NOLOGO = '1'

$buildCrc = -not $OnlyKces
$buildKces = -not $OnlyCrc

if (-not $NoBuild) {
    $GameRoot = ''
    if ($buildCrc -or $buildKces) {
        $resolved = Resolve-GameDir
        $GameRoot = $resolved.Path
        Write-Host ("游戏目录: {0}  （来源：{1}）" -f $GameRoot, $resolved.Source)

        if ($SaveGameDir) {
            [System.IO.File]::WriteAllText($gamepathFile, $GameRoot + [Environment]::NewLine,
                (New-Object System.Text.UTF8Encoding $false))
            Write-Host (".gamepath 已写入：{0}" -f $GameRoot)
        }
    }

    if ($buildCrc) {
        dotnet build (Join-Path $repo 'src\Crc3d3Zh.Crc.csproj') -c Release `
            "/p:GameDir=$GameRoot" "/p:BepInExDir=$(Join-Path $GameRoot 'BepInEx')"
        if ($LASTEXITCODE -ne 0) { throw "主游戏编译失败 (exit $LASTEXITCODE)" }
    }

    if ($buildKces) {
        $kces = Resolve-KcesDir $GameRoot
        if (-not $kces) {
            Write-Host '找不到角色编辑器目录，跳过它的产物。' -ForegroundColor Yellow
            Write-Host '  指定方式：.\build\build.ps1 -KcesDir "D:\kces\kcesplg_crc3d3" -SaveKcesDir'
            Write-Host '  只想编主游戏：.\build\build.ps1 -OnlyCrc'
            if ($OnlyKces) { exit 1 }
        } else {
            Write-Host ("编辑器目录: {0}  （来源：{1}）" -f $kces.Path, $kces.Source)
            if ($SaveKcesDir) {
                [System.IO.File]::WriteAllText($kcespathFile, $kces.Path + [Environment]::NewLine,
                    (New-Object System.Text.UTF8Encoding $false))
                Write-Host (".kcespath 已写入：{0}" -f $kces.Path)
            }
            dotnet build (Join-Path $repo 'src\Crc3d3Zh.Kces.csproj') -c Release `
                "/p:GameDir=$GameRoot" "/p:KcesDir=$($kces.Path)" "/p:BepInExDir=$(Join-Path $GameRoot 'BepInEx')"
            if ($LASTEXITCODE -ne 0) { throw "角色编辑器编译失败 (exit $LASTEXITCODE)" }
        }
    }
}

# 界面贴图只属于主游戏
if ($buildCrc) {
    & python (Join-Path $repo 'tools\l10n.py') textures deploy
    if ($LASTEXITCODE -ne 0) { throw "贴图部署失败 (exit $LASTEXITCODE)" }
}

& python (Join-Path $repo 'build\package.py') --write-build-info --product $(if ($buildCrc -and $buildKces) { 'all' } elseif ($buildCrc) { 'crc' } else { 'kces' })
if ($LASTEXITCODE -ne 0) { throw "写入 build-info 失败 (exit $LASTEXITCODE)" }

Write-Host ''
Write-Host '产物：'
foreach ($d in @('dist\BepInEx', 'dist\kces')) {
    $full = Join-Path $repo $d
    if (-not (Test-Path $full)) { continue }
    Get-ChildItem $full -Recurse -File | ForEach-Object {
        Write-Host ("  {0,10}  {1}" -f $_.Length, $_.FullName.Replace("$repo\", ''))
    }
}

if ($Pack) {
    & python (Join-Path $repo 'build\package.py') --out $repo --product $(if ($buildCrc -and $buildKces) { 'all' } elseif ($buildCrc) { 'crc' } else { 'kces' })
    if ($LASTEXITCODE -ne 0) { throw "打包失败 (exit $LASTEXITCODE)" }
}

exit 0
