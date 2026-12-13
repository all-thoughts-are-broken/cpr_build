# 用生成的包编译消费者程序并跑测试（Windows）：
#   1) 本地 HTTP：确定性断言（固定大小 fixture）
#   2) 真实 HTTPS：验证 Schannel + 系统证书
#   3) dumpbin 断言：exe 只导入系统 DLL
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$PackageDir,
    [Parameter(Mandatory = $true)][string]$WorkDir,
    [switch]$SkipNetworkTests,
    [int]$Port = 18865
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$consumerSrc = Join-Path $scriptDir "..\tests\consumer"
$buildDir = Join-Path $WorkDir "consumer-build"
$fixtureDir = Join-Path $WorkDir "fixture"
$fixtureSize = 200000

if (Test-Path $buildDir) { Remove-Item -Recurse -Force $buildDir }
if (Test-Path $fixtureDir) { Remove-Item -Recurse -Force $fixtureDir }
New-Item -ItemType Directory -Force -Path $fixtureDir | Out-Null

$bytes = [byte[]]::new($fixtureSize)
for ($i = 0; $i -lt $bytes.Length; $i++) { $bytes[$i] = [byte](($i * 37 + 11) % 256) }
[System.IO.File]::WriteAllBytes((Join-Path $fixtureDir "blob.bin"), $bytes)

$python = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { "python3" }
$server = Start-Process -FilePath $python `
    -ArgumentList "-m", "http.server", "$Port", "--bind", "127.0.0.1", "--directory", $fixtureDir `
    -PassThru -WindowStyle Hidden

$ready = $false
for ($i = 0; $i -lt 50; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/blob.bin" -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) { $ready = $true; break }
    }
    catch { Start-Sleep -Milliseconds 200 }
}
if (-not $ready) { throw "本地 HTTP 服务没有起来" }

try {
    Write-Host "==> 编译消费者（CMAKE_PREFIX_PATH=$PackageDir）"
    $prefix = $PackageDir -replace '\\', '/'
    & cmake -S $consumerSrc -B $buildDir -A x64 `
        "-DCMAKE_PREFIX_PATH=$prefix" "-Dcpr_DIR=$prefix/cmake/cpr"
    if ($LASTEXITCODE -ne 0) { throw "cmake configure 失败" }
    & cmake --build $buildDir --config Release --parallel
    if ($LASTEXITCODE -ne 0) { throw "cmake build 失败" }

    $exe = Join-Path $buildDir "bin\cpr_smoke.exe"
    if (-not (Test-Path $exe)) { throw "没有生成 $exe" }

    Write-Host ""
    Write-Host "== [1/2] 本地 HTTP（断言 $fixtureSize 字节）"
    & $exe "http://127.0.0.1:$Port/blob.bin" "$fixtureSize"
    if ($LASTEXITCODE -ne 0) { throw "本地 HTTP 测试失败" }

    if (-not $SkipNetworkTests) {
        Write-Host ""
        Write-Host "== [2/2] 真实 HTTPS（Schannel + 系统证书）"
        & $exe "https://www.baidu.com/"
        if ($LASTEXITCODE -ne 0) { throw "HTTPS 测试失败" }
    }

    Write-Host ""
    Write-Host "== 静态性检查"
    & (Join-Path $scriptDir "..\tests\verify_static.ps1") -Exe $exe -Sdk $PackageDir

    Write-Host ""
    Write-Host "全部测试通过 ✅"
}
finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    }
}
