# 构建汉化插件
#
#   .\build\build.ps1                      使用 ..\game 作为游戏目录
#   .\build\build.ps1 -GameDir D:\crc3d3   指定游戏目录
#   .\build\build.ps1 -Pack                编译并生成 crc3d3-zh-<version>.zip
#   .\build\build.ps1 -NoBuild             不编译，只用现有 dist 产物打包
#
param(
    [string]$GameDir = '',
    [switch]$Pack,
    [switch]$NoBuild
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

if (-not $NoBuild) {
    if (-not $GameDir) {
        $GameDir = Join-Path $repo 'game'
        if (-not (Test-Path (Join-Path $GameDir 'CRC 3D 3.exe'))) {
            Write-Host '未找到 game\ 目录，尝试使用父目录作为游戏目录…'
            $GameDir = (Resolve-Path (Join-Path $repo '..')).Path
        }
    }
    Write-Host "游戏目录: $GameDir"

    if (-not (Test-Path (Join-Path $GameDir 'CRC 3D 3.exe'))) {
        throw "游戏目录里没有 CRC 3D 3.exe：$GameDir"
    }

    $env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
    $env:DOTNET_NOLOGO = '1'
    dotnet build (Join-Path $repo 'src\Crc3d3Zh.csproj') -c Release `
        "/p:GameDir=$GameDir" "/p:BepInExDir=$(Join-Path $GameDir 'BepInEx')"
    if ($LASTEXITCODE -ne 0) { throw "编译失败 (exit $LASTEXITCODE)" }
}

# 记录源码哈希：CI 无游戏编不了 DLL，用它可以发现“改了 src 忘了提交 dist”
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
