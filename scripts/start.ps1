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
    $all += "$BloodHome\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links", "$env:ProgramFiles\LLVM\bin", "$env:ProgramFiles\Git\cmd"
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

Update-Path
$old = Test-Old
if ($old) { Build-App }
if (-not $env:BSGEN2_RESTARTED) {
    Install-Ffmpeg
    # It isn't needed for anything else, so this is only asked after the app was built
    if ($old) { Install-YtDlp }
}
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
