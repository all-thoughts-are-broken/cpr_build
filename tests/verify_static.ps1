# 断言消费者 exe 只导入 Windows 系统 DLL（不依赖 curl/ssl/zlib/cpr 或 VC 运行库）。
param(
    [Parameter(Mandatory = $true)][string]$Exe,
    [Parameter(Mandatory = $true)][string]$Sdk
)
$ErrorActionPreference = "Stop"

$dumpbin = Get-ChildItem -Path "${env:ProgramFiles}\Microsoft Visual Studio" `
    -Filter dumpbin.exe -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -like "*Hostx64\x64*" } | Select-Object -First 1
if (-not $dumpbin) { throw "找不到 dumpbin.exe" }

$out = (& $dumpbin.FullName /nologo /dependents $Exe) -join "`n"
Write-Host $out

$dlls = [regex]::Matches($out, '(?im)^\s*([A-Za-z0-9_.-]+\.dll)\s*$') |
    ForEach-Object { $_.Groups[1].Value.ToLowerInvariant() } | Sort-Object -Unique
if (-not $dlls) { throw "无法从 dumpbin 输出里解析出依赖" }

$forbidden = '^(vcruntime|msvcp|msvcr|concrt|ucrtbase|api-ms-win-crt)|libcurl|^curl|cpr|^zlib|libssl|libcrypto|^ssl\.dll|^crypto\.dll'
$bad = $dlls | Where-Object { $_ -match $forbidden }
if ($bad) { throw ("不是静态链接，出现了: " + ($bad -join ', ')) }
Write-Host ("OK: 只导入系统 DLL（{0}）" -f ($dlls -join ', '))

$shared = Get-ChildItem -Path $Sdk -Recurse -Include *.dll, *.so -ErrorAction SilentlyContinue
if ($shared) { throw ("SDK 里带了共享库: " + (($shared | ForEach-Object FullName) -join ', ')) }
Write-Host "OK: SDK 内没有共享库"
