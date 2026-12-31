# Starts the app on Windows, for start.bat. On the first start it sets up what building the app needs, and builds it.
# Works in the PowerShell that comes with Windows. Only plain ASCII in here, or that one misreads it.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Given = @($args)
$Root = Split-Path -Parent $PSScriptRoot
$App = Join-Path $Root 'build\bsgen.exe'
$Blood = '0.0.28'
$BloodHome = "$env:LOCALAPPDATA\Programs\Blood"
$X86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
Set-Location -LiteralPath $Root

function Say($text) { Write-Host $text }

function Stop-Here($text) {
    Write-Host ''
    Write-Host $text -ForegroundColor Yellow
    exit 1
}

# Programs that were just installed aren't on the PATH of a window that was open before.
function Update-Path {
    $all = @($env:Path -split ';')
    foreach ($who in 'Machine', 'User') { $all += @([Environment]::GetEnvironmentVariable('Path', $who) -split ';') }
    $all += "$BloodHome\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links", "$env:ProgramFiles\LLVM\bin", "$env:ProgramFiles\Git\cmd", "$env:ProgramFiles\NVIDIA Corporation\NVSMI"
    $env:Path = (@($all | Where-Object { $_ } | ForEach-Object { [Environment]::ExpandEnvironmentVariables($_) } | Select-Object -Unique) -join ';')
}

function Test-Program($name) { [bool](Get-Command $name -CommandType Application -ErrorAction SilentlyContinue) }

function Read-Yes($question) {
    $answer = Read-Host "$question [Y/n]"
    return ($answer.Trim() -eq '' -or $answer.Trim() -match '^(y|yes)$')
}

# Whether the app has to be built: it isn't there, or its code is newer.
function Test-Old {
    if (-not (Test-Path -LiteralPath $App)) { return $true }
    $built = (Get-Item -LiteralPath $App).LastWriteTimeUtc
    $code = @(Get-Item 'package.blood', 'package.lock') + @(Get-ChildItem 'src' -Recurse -File)
    return [bool]($code | Where-Object { $_.LastWriteTimeUtc -gt $built } | Select-Object -First 1)
}

# The Blood that fits. One of another version may be here for other programs, so that one is left as it is.
function Find-Blood {
    $all = @(Get-Command 'blood.exe' -CommandType Application -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }) + "$BloodHome\bin\blood.exe", "$BloodHome-$Blood\bin\blood.exe"
    foreach ($p in $all) { if ((Test-Path -LiteralPath $p) -and "$(& $p --version)" -match "^blood $([regex]::Escape($Blood))\b") { return $p } }
    return $null
}

# Blood's own installer: for this user only, without administrator rights, and it checks what it downloads.
function Install-Blood {
    Say "Setting up Blood $Blood, the language the app is written in..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $file = Join-Path ([IO.Path]::GetTempPath()) "blood-install-$PID.ps1"
    try {
        Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/anomalyco/blood/v$Blood/tools/install/install.ps1" -OutFile $file
        $shell = (Get-Process -Id $PID).Path
        $where = @()
        if ((Test-Program 'blood.exe') -or (Test-Path -LiteralPath $BloodHome)) { $where = '-InstallRoot', "$BloodHome-$Blood", '-NoPathUpdate' }
        # what it says about LLVM and Visual Studio is asked for here afterwards
        & $shell -NoLogo -NoProfile -ExecutionPolicy Bypass -File $file -Version $Blood -SkipDoctor @where | Out-Host
        $ok = $LASTEXITCODE -eq 0
    } catch {
        Say $_.Exception.Message
        $ok = $false
    } finally {
        Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue
    }
    Update-Path
    if (-not $ok -or -not (Find-Blood)) { Stop-Here "Blood couldn't be set up. What went wrong is written above. Check the internet connection and start again, or see https://github.com/anomalyco/blood" }
}

function Get-VisualStudios {
    $found = @()
    $where = "$X86\Microsoft Visual Studio\Installer\vswhere.exe"
    if (Test-Path -LiteralPath $where) { $found += @(& $where -all -prerelease -products * -property installationPath) }
    foreach ($base in $X86, $env:ProgramFiles) {
        foreach ($year in '18', '2022', '2019') { foreach ($kind in 'BuildTools', 'Community', 'Professional', 'Enterprise') { $found += "$base\Microsoft Visual Studio\$year\$kind" } }
    }
    return @($found | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique)
}

# Clang and its linker, which Blood calls.
function Test-Clang {
    if ((Test-Program 'clang.exe') -and (Test-Program 'lld-link.exe')) { return $true }
    foreach ($vs in Get-VisualStudios) {
        $bin = "$vs\VC\Tools\Llvm\x64\bin"
        if ((Test-Path -LiteralPath "$bin\clang.exe") -and (Test-Path -LiteralPath "$bin\lld-link.exe")) { return $true }
    }
    return $false
}

# The newest first: folders are named after versions here.
function Get-Versions($folder) {
    return @(Get-ChildItem -LiteralPath $folder -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -as [version] } | Sort-Object { [version]$_.Name } -Descending | ForEach-Object { $_.FullName })
}

# The folders with Windows' own libraries and those of its C compiler, the way the LIB variable wants them.
function Find-Libraries {
    $sdk = Get-Versions "$X86\Windows Kits\10\Lib" | Where-Object { (Test-Path -LiteralPath "$_\um\x64\kernel32.lib") -and (Test-Path -LiteralPath "$_\ucrt\x64\ucrt.lib") } | Select-Object -First 1
    if (-not $sdk) { return $null }
    foreach ($vs in Get-VisualStudios) {
        foreach ($d in Get-Versions "$vs\VC\Tools\MSVC") { if (Test-Path -LiteralPath "$d\lib\x64\msvcrt.lib") { return "$d\lib\x64;$sdk\ucrt\x64;$sdk\um\x64" } }
    }
    return $null
}

function Install-Tools {
    $clang = Test-Clang
    $libraries = Find-Libraries
    $git = Test-Program 'git.exe'
    if ($git -and $clang -and $libraries) { return }
    $byHand = @('To install them yourself:')
    if (-not $git) { $byHand += '  Git: https://git-scm.com/download/win' }
    if (-not $clang) { $byHand += '  LLVM: https://github.com/llvm/llvm-project/releases/latest (the file that ends in win64.exe)' }
    if (-not $libraries) { $byHand += '  Visual Studio Build Tools: https://aka.ms/vs/17/release/vs_BuildTools.exe (tick "Desktop development with C++")' }
    $byHand = ($byHand + 'Then start this again.') -join "`r`n"
    Say ''
    Say 'Blood is there. To build programs on Windows it also needs, only once:'
    if (-not $git) { Say '  - Git, with which it gets its libraries (about 70 MB to download)' }
    if (-not $clang) { Say '  - LLVM, a free compiler (about 400 MB to download)' }
    if (-not $libraries) { Say '  - Visual Studio Build Tools with C++, free from Microsoft (several GB, this can take half an hour)' }
    if (-not (Test-Program 'winget.exe')) { Stop-Here $byHand }
    Say 'Windows will ask for permission for each.'
    if (-not (Read-Yes 'Install now?')) { Stop-Here $byHand }
    if (-not $git) {
        & winget.exe install --exact --id Git.Git --source winget --accept-package-agreements --accept-source-agreements | Out-Host
    }
    if (-not $clang) {
        & winget.exe install --exact --id LLVM.LLVM --source winget --accept-package-agreements --accept-source-agreements | Out-Host
    }
    if (-not $libraries) {
        & winget.exe install --exact --id Microsoft.VisualStudio.2022.BuildTools --source winget --accept-package-agreements --accept-source-agreements --force --override '--passive --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended' | Out-Host
    }
    Update-Path
    if (-not (Test-Program 'git.exe') -or -not (Test-Clang) -or -not (Find-Libraries)) { Stop-Here "Something is still missing, so the app can't be built yet. If Windows asks for a restart, do that first.`r`n$byHand" }
}

# The app is built for processors with AVX2, which nearly all since 2013 have. This finds out about the others.
function Test-Avx2 {
    try {
        $k = Add-Type -Name Cpu -Namespace Bsgen -PassThru -MemberDefinition '[DllImport("kernel32.dll")] public static extern bool IsProcessorFeaturePresent(uint feature);'
        return $k::IsProcessorFeaturePresent(40)
    } catch { return $true }
}

function Build-App {
    if (-not (Find-Blood)) { Install-Blood }
    Install-Tools
    # Clang looks for them too, but doesn't always find them
    if (-not $env:LIB) { $env:LIB = Find-Libraries }
    if (-not $env:BLOOD_CPU -and -not (Test-Avx2)) { $env:BLOOD_CPU = 'x86-64' }
    Say ''
    Say 'Building the app. This takes a few minutes the first time...'
    New-Item -ItemType Directory -Force 'build' | Out-Null
    & (Find-Blood) build --release -o 'build\bsgen.new.exe' | Out-Host
    if ($LASTEXITCODE -ne 0) {
        if (-not (Test-Path -LiteralPath $App)) { Stop-Here "The app couldn't be built. What went wrong is written above." }
        Write-Host "The new version couldn't be built, so the last one is started." -ForegroundColor Yellow
        return
    }
    try { Move-Item -LiteralPath 'build\bsgen.new.exe' -Destination $App -Force }
    catch { Stop-Here 'The app is still open in another window. Close it, and start this again.' }
}

# Songs can't be read without it.
function Install-Ffmpeg {
    if (Test-Program 'ffmpeg.exe') { return }
    Say ''
    if (-not (Test-Program 'winget.exe')) { Say 'ffmpeg is missing, and the app needs it to read songs: https://ffmpeg.org/download.html'; return }
    if (-not (Read-Yes 'The app needs ffmpeg to read songs (about 200 MB). Install it now?')) { return }
    & winget.exe install --exact --id Gyan.FFmpeg --source winget --accept-package-agreements --accept-source-agreements | Out-Host
    Update-Path
}

# Only for songs from YouTube links. YouTube changes often, so an old one won't do, and it needs a program that runs JavaScript.
function Install-YtDlp {
    $new = $false
    if (Test-Program 'yt-dlp.exe') { $new = "$(& yt-dlp.exe --version)" -ge '2026.10.26' }
    $script = (Test-Program 'deno.exe') -or (Test-Program 'node.exe')
    if (($new -and $script) -or -not (Test-Program 'winget.exe')) { return }
    Say ''
    if (-not (Read-Yes 'For songs from YouTube links the app needs a current yt-dlp and Deno (about 60 MB). Install them now?')) { return }
    if (-not $new) { & winget.exe install --exact --id yt-dlp.yt-dlp --source winget --accept-package-agreements --accept-source-agreements | Out-Host }
    if (-not $script) { & winget.exe install --exact --id DenoLand.Deno --source winget --accept-package-agreements --accept-source-agreements | Out-Host }
    Update-Path
}

# The first NVIDIA card, as the tool that comes with its driver tells. $null if there is none.
function Get-Card {
    if (-not (Test-Program 'nvidia-smi.exe')) { return $null }
    # not cut short in a pipe, which would change how it seems to have ended
    try { $lines = @(& nvidia-smi.exe '--query-gpu=name,compute_cap,driver_version' '--format=csv,noheader') } catch { return $null }
    if ($LASTEXITCODE -ne 0 -or $lines.Count -eq 0) { return $null }
    $p = @("$($lines[0])" -split ',' | ForEach-Object { $_.Trim() })
    if ($p.Count -ne 3 -or -not ($p[1] -as [version])) { return $null }
    return @{ Name = $p[0]; Kind = [version]$p[1]; Driver = $p[2] }
}

# Whether the app can do its work on the card with the PyTorch in this folder. The app says why, if not.
function Test-Torch($folder) {
    if (-not (Test-Path -LiteralPath "$folder\torch_cuda.dll")) { return $false }
    $env:BSGEN_TORCH = $folder
    # what goes wrong comes as errors, which would end this script, and with a long list of places in PyTorch
    $ErrorActionPreference = 'Continue'
    $said = @(& $App device 2>&1 | ForEach-Object { "$_" })
    $ok = $LASTEXITCODE -eq 0
    foreach ($line in $said) {
        if ($line -match 'Exception in aoti_torch: (.+)') { Say "PyTorch: $($Matches[1])" }
        elseif ($line.Trim() -and $line -notmatch 'unknown symbol|unknown file|RemoteException$|^Exception raised from|^frame #') { Say $line }
    }
    return $ok
}

# Gets PyTorch's libraries from pytorch.org. A download that was interrupted goes on where it stopped.
function Get-Torch($build) {
    $folder = Join-Path $Root 'torch'
    $file = "$folder\$($build.Tag).whl"
    New-Item -ItemType Directory -Force $folder | Out-Null
    if (-not (Test-Program 'curl.exe')) { Say "curl is missing, so PyTorch can't be downloaded."; return $false }
    $have = 0
    if (Test-Path -LiteralPath $file) { $have = (Get-Item -LiteralPath $file).Length }
    # the file, and what is in it
    $free = $null
    try { $free = ([IO.DriveInfo]$Root.Substring(0, 1)).AvailableFreeSpace } catch { $free = $null }
    if ($null -ne $free -and $free + $have -lt 8GB) { Say "PyTorch needs 8 GB of free disk space while it's being set up, and there are $([math]::Floor($free / 1GB)) GB. Make some room and start again."; return $false }
    Say ''
    Say "Downloading PyTorch, which runs the models on the graphics card ($([math]::Round($build.Size / 1GB, 1)) GB, only once)."
    Say 'If you close this window, it goes on from there the next time.'
    if ($have -lt $build.Size) {
        & curl.exe --location --fail --retry 5 --retry-delay 3 --continue-at - --progress-bar --output $file $build.Url | Out-Host
        if ($LASTEXITCODE -ne 0) { Say "The download stopped. Check the internet connection and start again; it goes on where it stopped."; return $false }
    }
    Say 'Checking the download...'
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $build.Sha) {
        Remove-Item -LiteralPath $file
        Say 'The download was damaged. Start again to get it once more.'
        return $false
    }
    Say 'Unpacking it...'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path -LiteralPath "$folder\new") { Remove-Item -LiteralPath "$folder\new" -Recurse -Force }
    New-Item -ItemType Directory -Force "$folder\new" | Out-Null
    $zip = [IO.Compression.ZipFile]::OpenRead($file)
    try {
        foreach ($e in $zip.Entries) {
            # torch_python.dll is only for Python
            if ($e.FullName -match '^torch/lib/[^/\\]+\.dll$' -and $e.Name -ne 'torch_python.dll') { [IO.Compression.ZipFileExtensions]::ExtractToFile($e, "$folder\new\$($e.Name)", $true) }
            if ($e.FullName -eq 'torch/version.py') { [IO.Compression.ZipFileExtensions]::ExtractToFile($e, "$folder\version.py", $true) }
        }
    } finally { $zip.Dispose() }
    if (Test-Path -LiteralPath "$folder\lib") { Remove-Item -LiteralPath "$folder\lib" -Recurse -Force }
    Move-Item -LiteralPath "$folder\new" -Destination "$folder\lib"
    Remove-Item -LiteralPath $file
    return $true
}

# PyTorch is written in C++ and needs Microsoft's libraries for that, which most computers have.
function Install-Runtime {
    $sys = [Environment]::SystemDirectory
    if (-not (@('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll') | Where-Object { -not (Test-Path -LiteralPath "$sys\$_") })) { return }
    if (-not (Test-Program 'winget.exe')) { Say "PyTorch needs Microsoft's C++ libraries: https://aka.ms/vs/17/release/vc_redist.x64.exe"; return }
    & winget.exe install --exact --id Microsoft.VCRedist.2015+.x64 --source winget --accept-package-agreements --accept-source-agreements | Out-Host
}

# With an NVIDIA card, the models run on it. What works is remembered in torch\ready.txt until the driver or the card changes.
function Install-Torch {
    if ($env:BSGEN_TORCH) { return }
    $card = Get-Card
    if (-not $card) {
        Say 'No NVIDIA graphics card was found, so the models run on the processor. Maps take many times longer that way.'
        return
    }
    $ready = Join-Path $Root 'torch\ready.txt'
    $now = "$($card.Name), driver $($card.Driver)"
    $last = @()
    if (Test-Path -LiteralPath $ready) { $last = @(Get-Content -LiteralPath $ready -Encoding UTF8) }
    if ($last.Count -eq 2 -and $last[0] -eq $now) {
        if ($last[1] -eq 'none') {
            Say "PyTorch couldn't use the graphics card, so the models run on the processor. Update the NVIDIA driver, or delete the folder torch, and start again to try once more."
            $env:BSGEN_TORCH = 'none'
            return
        }
        $at = Join-Path $Root $last[1]
        if (Test-Path -LiteralPath "$at\torch_cuda.dll") { $env:BSGEN_TORCH = $at; return }
    }
    Say ''
    Say "Setting up the graphics card: $now"
    Install-Runtime
    # The last ones of PyTorch for CUDA 12, whose files hold everything. Cards before the GTX 16 and RTX series need the second one.
    $new = @{ Tag = 'cu128'; Size = 2753189216; Sha = '7c78215c3af4f62e63f2b2e360f1722fc719b0853c7ac22666483d9810613a4c'; Url = 'https://download-r2.pytorch.org/whl/cu128/torch-2.11.0%2Bcu128-cp312-cp312-win_amd64.whl' }
    $older = @{ Tag = 'cu126'; Size = 2602768778; Sha = '97e3bc87ea74367518b740d912a7f5259c25a3c8115bf5916abee1d53ff115a4'; Url = 'https://download-r2.pytorch.org/whl/cu126/torch-2.14.1%2Bcu126-cp312-cp312-win_amd64.whl' }
    $works = $null
    # one that is here already, perhaps from the Python version of the app
    foreach ($p in 'torch\lib', '.venv\Lib\site-packages\torch\lib') { if (-not $works -and (Test-Torch (Join-Path $Root $p))) { $works = $p } }
    if (-not $works -and [int]($card.Driver -split '\.')[0] -lt 528) {
        Say "The NVIDIA driver is too old for PyTorch. Get a new one from https://www.nvidia.com/drivers and start again."
    } elseif (-not $works) {
        if ($card.Kind -lt [version]'7.5') { $build = $older } else { $build = $new }
        # the right one may be here and not work
        $here = ''
        if (Test-Path -LiteralPath 'torch\version.py') { $here = "$(Get-Content -LiteralPath 'torch\version.py')" }
        if (-not (Test-Path -LiteralPath 'torch\lib\torch_cuda.dll') -or -not $here.Contains($build.Tag)) {
            # nothing is remembered, so that the next start tries it again
            if (-not (Get-Torch $build)) { $env:BSGEN_TORCH = 'none'; Say 'Until then, the models run on the processor.'; return }
            if (Test-Torch (Join-Path $Root 'torch\lib')) { $works = 'torch\lib' }
        }
    }
    if ($works) { $env:BSGEN_TORCH = Join-Path $Root $works } else {
        $env:BSGEN_TORCH = 'none'
        $works = 'none'
        Say "PyTorch couldn't use the graphics card; what it said is above. Updating the NVIDIA driver usually fixes this. Going on with the processor, which is many times slower."
    }
    New-Item -ItemType Directory -Force (Join-Path $Root 'torch') | Out-Null
    Set-Content -LiteralPath $ready -Value $now, $works -Encoding UTF8
}

Update-Path
$old = Test-Old
if ($old) { Build-App }
if (-not $env:BSGEN2_RESTARTED) {
    Install-Ffmpeg
    # It isn't needed for anything else, so this is only asked after the app was built
    if ($old) { Install-YtDlp }
}
Install-Torch
$env:BSGEN2_STARTER = '1'
& $App @Given
$code = $LASTEXITCODE
if ($code -eq 75) {
    # The page asked for a new start, perhaps after an update, which may have changed this script too.
    $env:BSGEN2_RESTARTED = '1'
    if ($Given -notcontains '--no-browser') { $Given += '--no-browser' }
    & $PSCommandPath @Given
    $code = $LASTEXITCODE
}
exit $code
