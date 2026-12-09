param(
  [Parameter(Mandatory = $true)]
  [string]$Destination
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$tempRoot = Join-Path $env:TEMP "transcore-ffmpeg-build"
$archive = Join-Path $tempRoot "ffmpeg.zip"
$extractRoot = Join-Path $tempRoot "extract"
$sources = @(
  "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
  "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest/ffmpeg-n9.1-latest-win64-gpl-9.1.zip"
)

New-Item -ItemType Directory -Path $tempRoot -Force | Out-Null
if (Test-Path $Destination) { Remove-Item $Destination -Recurse -Force }
$downloaded = $false
foreach ($source in $sources) {
  for ($attempt = 1; $attempt -le 3; $attempt++) {
    try {
      Remove-Item $archive -Force -ErrorAction SilentlyContinue
      Invoke-WebRequest -Uri $source -OutFile $archive -TimeoutSec 300
      if ((Get-Item $archive).Length -lt 1000000) { throw "FFmpeg archive download was unexpectedly small." }
      $downloaded = $true
      break
    }
    catch {
      Write-Warning "FFmpeg download attempt $attempt failed from ${source}: $_"
      Remove-Item $archive -Force -ErrorAction SilentlyContinue
      if ($attempt -lt 3) { Start-Sleep -Seconds (10 * $attempt) }
    }
  }
  if ($downloaded) { break }
}
if (-not $downloaded) { throw "Could not download FFmpeg from either configured source." }

Remove-Item $extractRoot -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive -Path $archive -DestinationPath $extractRoot -Force
$ffmpeg = Get-ChildItem -Path $extractRoot -Filter "ffmpeg.exe" -Recurse | Select-Object -First 1
$ffprobe = Get-ChildItem -Path $extractRoot -Filter "ffprobe.exe" -Recurse | Select-Object -First 1
$ffplay = Get-ChildItem -Path $extractRoot -Filter "ffplay.exe" -Recurse | Select-Object -First 1
if (-not $ffmpeg -or -not $ffprobe -or -not $ffplay) {
  throw "Downloaded archive did not contain ffmpeg.exe, ffprobe.exe, and ffplay.exe."
}
$sourceRoot = Split-Path (Split-Path $ffmpeg.FullName -Parent) -Parent
New-Item -ItemType Directory -Path (Split-Path $Destination -Parent) -Force | Out-Null
Move-Item -Path $sourceRoot -Destination $Destination
if (-not (Test-Path (Join-Path $Destination "bin\ffmpeg.exe")) -or
    -not (Test-Path (Join-Path $Destination "bin\ffprobe.exe")) -or
    -not (Test-Path (Join-Path $Destination "bin\ffplay.exe"))) {
  throw "FFmpeg tools were not found in the expected bin folder after extraction."
}
Write-Host "FFmpeg and ffprobe installed under $Destination"
