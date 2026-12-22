# SumoServe Terminal launcher for PowerShell, for scripts. It finds a Python in a fixed order and hands over to sumoserve.py.
# It installs nothing and downloads nothing. It is NOT named sumoserve.ps1 on purpose: this folder is on the user PATH, and PowerShell runs a
# sumoserve.ps1 before sumoserve.cmd, which a default (Restricted) execution policy refuses. Typing  sumoserve  is always sumoserve.cmd.
# What it adds over sumoserve.cmd: the arguments reach Python exactly as given (cmd.exe re-reads & | < > ^ in an argument without a space).
#   1. $env:SUMOSERVE_PYTHON                  an explicit override, always wins
#   2. <root>\python\python.exe            the private runtime shipped in the terminal archive
#   3. <root>\.venv\Scripts\python.exe     a source checkout set up by SETUP.bat
#   4. py -3 / python on PATH, 3.10+       a developer convenience, never a requirement
# Run it with:  powershell -NoProfile -ExecutionPolicy Bypass -File bin\sumoserve-direct.ps1 ...
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = if (Test-Path -LiteralPath (Join-Path $here 'sumoserve.py')) { $here } else { Split-Path -Parent $here }
$app = Join-Path $root 'sumoserve.py'
if (-not (Test-Path -LiteralPath $app)) {
    [Console]::Error.WriteLine("sumoserve: cannot find sumoserve.py next to $here or its parent; the installation looks incomplete")
    exit 5
}

function Test-Python([string[]]$cmd) {
    try {
        $rest = @($cmd | Select-Object -Skip 1) + @('-c', 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)')
        & $cmd[0] @rest *> $null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

$py = $null
$bundled = Join-Path $root 'python\python.exe'
$venv = Join-Path $root '.venv\Scripts\python.exe'
if ($env:SUMOSERVE_PYTHON) {
    if (-not (Test-Path -LiteralPath $env:SUMOSERVE_PYTHON)) {
        [Console]::Error.WriteLine("sumoserve: SUMOSERVE_PYTHON=$($env:SUMOSERVE_PYTHON) does not exist")
        exit 5
    }
    $py = @($env:SUMOSERVE_PYTHON)
} elseif (Test-Path -LiteralPath $bundled) {
    # the private runtime: nothing from the user's site-packages or PYTHONHOME/PYTHONPATH may leak in
    $env:PYTHONNOUSERSITE = '1'
    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    $py = @($bundled)
} elseif (Test-Path -LiteralPath $venv) {
    $py = @($venv)
} elseif (Test-Python @('py', '-3')) {
    $py = @('py', '-3')
} elseif (Test-Python @('python')) {
    $py = @('python')
}
if (-not $py) {
    [Console]::Error.WriteLine("sumoserve: no usable Python found.")
    [Console]::Error.WriteLine("        This archive carries its own runtime in python\: it is missing from this install.")
    [Console]::Error.WriteLine("        Reinstall the archive, or set SUMOSERVE_PYTHON to a Python 3.10 or newer.")
    exit 5
}
# UTF-8 text in Python, not the Windows code page: folders with Cyrillic or other letters stay intact (#3202)
$env:PYTHONUTF8 = '1'
$rest = @($py | Select-Object -Skip 1)
& $py[0] @rest $app @args
exit $LASTEXITCODE
