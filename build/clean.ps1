# 清理构建中间产物（都不入库，可重建）
#
#   .\build\clean.ps1            只列体积，不删
#   .\build\clean.ps1 -Package -Force   删 build\gen\package（打包暂存，每次打包重建）
#   .\build\clean.ps1 -Gen -Force       删整个 build\gen（提取结果/切批，需重跑）
#   .\build\clean.ps1 -Zip -Force       删仓库根 crc3d3-*.zip（两个发行包）
param(
    [switch]$Package,
    [switch]$Gen,
    [switch]$Zip,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

$targets = New-Object System.Collections.ArrayList

function Add-Target([string]$Path, [string]$Label) {
    if (Test-Path $Path) {
        $size = (Get-ChildItem $Path -Recurse -File -ErrorAction SilentlyContinue |
                 Measure-Object Length -Sum).Sum
        [void]$targets.Add([pscustomobject]@{ Path = $Path; Label = $Label; Bytes = [int64]$size })
    }
}

# 不带参数时默认预览 build\gen\package
if (-not ($Package -or $Gen -or $Zip)) { $Package = $true }

if ($Gen) {
    Add-Target (Join-Path $repo 'build\gen') 'build\gen（提取结果 / 切批）'
} elseif ($Package) {
    Add-Target (Join-Path $repo 'build\gen\package') 'build\gen\package（发行包暂存）'
}

if ($Zip) {
    Get-ChildItem $repo -Filter 'crc3d3-*.zip' -File -ErrorAction SilentlyContinue | ForEach-Object {
        [void]$targets.Add([pscustomobject]@{ Path = $_.FullName; Label = '发行 zip'; Bytes = [int64]$_.Length })
    }
}

if ($targets.Count -eq 0) {
    Write-Host '没有匹配的清理目标。'
    exit 0
}

$total = 0
foreach ($t in $targets) {
    $total += $t.Bytes
    Write-Host ("  {0,10:N1} MB  {1}" -f ($t.Bytes / 1MB), $t.Label)
    Write-Host ("              {0}" -f $t.Path)
}
Write-Host ("合计 {0:N1} MB" -f ($total / 1MB))

if (-not $Force) {
    Write-Host ''
    Write-Host '这只是预览。确认要删就加 -Force，例如：.\build\clean.ps1 -Package -Force'
    exit 0
}

foreach ($t in $targets) {
    if (Test-Path $t.Path -PathType Container) {
        Remove-Item $t.Path -Recurse -Force
    } else {
        Remove-Item $t.Path -Force
    }
    Write-Host ("已删除 {0}" -f $t.Path)
}
exit 0
