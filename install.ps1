# Installs Joe on Windows 10 or 11, or updates him. Paste this in PowerShell:
#   irm https://raw.githubusercontent.com/Nanashi101/joemascot/stable/install.ps1 | iex
# Your chats, notes and settings are kept somewhere else, so an update doesn't touch them.
& {
  $ErrorActionPreference = 'Stop'
  $joe = if ($env:JOE_HOME) { $env:JOE_HOME } else { Join-Path $HOME 'joemascot' }
  $msys = if ($env:JOE_MSYS) { $env:JOE_MSYS } else { 'C:\msys64' }
  function Must($what) { if ($LASTEXITCODE -ne 0) { throw "$what did not work. Run this again, or ask for help with the text above." } }

  if (-not [Environment]::Is64BitOperatingSystem) { throw 'Joe needs 64-bit Windows.' }
  if (-not (Test-Path "$msys\usr\bin\bash.exe")) {
    Write-Host 'Installing MSYS2, which has the parts Joe is built on...'
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'Install MSYS2 from https://www.msys2.org first (keep the folder C:\msys64), then run this again.' }
    winget install --id MSYS2.MSYS2 --exact --source winget --accept-package-agreements --accept-source-agreements
    Must 'Installing MSYS2'
  }
  $env:MSYSTEM = 'UCRT64'; $env:CHERE_INVOKING = '1'
  Write-Host "Installing Joe's parts. This can take a few minutes..."
  $p = 'mingw-w64-ucrt-x86_64-'
  $parts = 'python', 'python-gobject', 'python-cairo', 'gtk3', 'gstreamer', 'gst-plugins-base', 'gst-plugins-good', 'enchant', 'hunspell-en', 'poppler', 'tesseract-ocr', 'tesseract-data-eng', 'tesseract-data-fra', 'tesseract-data-ara', 'ca-certificates' | ForEach-Object { $p + $_ }
  # Twice, because the first time may only update the installer itself.
  & "$msys\usr\bin\bash.exe" -lc 'pacman -Syu --noconfirm'
  & "$msys\usr\bin\bash.exe" -lc 'pacman -Su --noconfirm'
  & "$msys\usr\bin\bash.exe" -lc "pacman -S --needed --noconfirm git $parts"
  Must "Installing Joe's parts"

  $before = $env:Path
  $env:Path = "$msys\usr\bin;$before"  # git needs its neighbours to reach the internet
  $git = "$msys\usr\bin\git.exe"; $python = "$msys\ucrt64\bin\python.exe"
  $from = if ($env:JOE_FROM) { $env:JOE_FROM } else { 'origin/stable' }  # the newest version that passed its tests on all three systems
  if (Test-Path "$joe\.git") { & $git -C $joe fetch --quiet origin; & $git -C $joe merge --ff-only $from; Must 'Updating Joe' }
  elseif (Test-Path $joe) { throw "There is already something else in $joe. Move it, and run this again." }
  else { & $git clone --quiet https://github.com/Nanashi101/joemascot.git $joe; Must 'Downloading Joe'; & $git -C $joe reset --quiet --hard $from; Must 'Downloading Joe' }
  $env:Path = $before

  $answers = @(if ($env:JOE_ANSWERS) { $env:JOE_ANSWERS -split ' ' })
  $brain = @(if ($env:JOE_BRAIN) { $env:JOE_BRAIN })
  Push-Location $joe
  try {
    if (-not (Test-Path "$HOME\.config\joemascot\me.json")) { & $python -X utf8 welcome.py @answers; Must 'Saving your answers' }
    & $python -X utf8 brain.py @brain
    & $python -X utf8 launcher.py; Must 'Making the shortcuts'
  } finally { Pop-Location }
  Write-Host "`nDone. Open Joe from the Start menu or the desktop. If something is wrong, run: $python -X utf8 $joe\check.py"
}
