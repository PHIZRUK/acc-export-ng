param(
    [string]$PlatformPath = "",
    [string[]]$Targets = @("acc-export", "rules-export", "rules-export-for-sonarqube")
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path "$PSScriptRoot\..").Path
$SrcRoot = Join-Path $RepoRoot "src"

if (-not $PlatformPath) {
    $candidates = Get-ChildItem "C:\Program Files\1cv8\8.3.*\bin\1cv8.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending
    if ($candidates) {
        $PlatformPath = $candidates[0].FullName
    } else {
        $candidates = Get-ChildItem "C:\Program Files\1cv8\*\bin\1cv8.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending
        if ($candidates) { $PlatformPath = $candidates[0].FullName }
    }
}

if (-not $PlatformPath -or -not (Test-Path $PlatformPath)) {
    throw "1cv8.exe not found. Pass -PlatformPath explicitly."
}

Write-Host "Using 1C platform: $PlatformPath"

# 1. Pack ordinary Form.bin containers from Form/form + Form/Module.bsl
python "$PSScriptRoot\formbin.py" pack "$SrcRoot"
if ($LASTEXITCODE -ne 0) { throw "formbin.py pack failed" }

# 2. Ensure tiny empty file IB for compilation (avoids locking real ACC IB)
$TmpIb = Join-Path $env:TEMP "acc-export-ng-build-ib"
if (-not (Test-Path (Join-Path $TmpIb "1Cv8.1CD"))) {
    New-Item -ItemType Directory -Force -Path $TmpIb | Out-Null
    $log = Join-Path $TmpIb "create.log"
    $proc = Start-Process -FilePath $PlatformPath -ArgumentList @(
        "CREATEINFOBASE", "File=`"$TmpIb`"",
        "/DisableStartupDialogs", "/DisableStartupMessages",
        "/Out`"$log`""
    ) -Wait -PassThru -NoNewWindow
    if ($proc.ExitCode -ne 0) {
        throw "CREATEINFOBASE failed (exit $($proc.ExitCode)): $(Get-Content $log -Raw)"
    }
}

# 3. Build each EPF from XML sources
foreach ($name in $Targets) {
    $xmlFile = Join-Path $SrcRoot "$name\$name.xml"
    $epfFile = Join-Path $RepoRoot "$name.epf"
    $logFile = Join-Path $TmpIb "$name.build.log"
    if (-not (Test-Path $xmlFile)) {
        throw "Source XML not found: $xmlFile"
    }
    Write-Host "Building $name.epf ..."
    $proc = Start-Process -FilePath $PlatformPath -ArgumentList @(
        "DESIGNER",
        "/F`"$TmpIb`"",
        "/DisableStartupDialogs", "/DisableStartupMessages",
        "/LoadExternalDataProcessorOrReportFromFiles", "`"$xmlFile`"", "`"$epfFile`"",
        "/Out`"$logFile`""
    ) -Wait -PassThru -NoNewWindow
    if ($proc.ExitCode -ne 0) {
        $err = if (Test-Path $logFile) { Get-Content $logFile -Raw } else { "" }
        throw "Failed to build $name.epf (exit $($proc.ExitCode)): $err"
    }
    Write-Host "  OK -> $epfFile ($((Get-Item $epfFile).Length) bytes)"
}
