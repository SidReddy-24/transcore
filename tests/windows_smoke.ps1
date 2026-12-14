param(
  [Parameter(Mandatory = $true)]
  [string]$AppDirectory,
  [string]$UnlicensedAppDirectory
)

$ErrorActionPreference = 'Stop'
$AppDirectory = (Resolve-Path $AppDirectory).Path
$exe = Join-Path $AppDirectory 'TransCore.exe'
$ffmpeg = Join-Path $AppDirectory 'ffmpeg\bin\ffmpeg.exe'
$ffprobe = Join-Path $AppDirectory 'ffmpeg\bin\ffprobe.exe'
$temp = Join-Path $env:RUNNER_TEMP 'transcore-windows-smoke'
New-Item -ItemType Directory -Path $temp -Force | Out-Null

function Assert($condition, [string]$message) {
  if (-not $condition) { throw $message }
}

function Get-WindowTitles {
  [TransCoreWindowProbe]::VisibleTitles()
}

$sourceFile = Join-Path $temp 'input-mpts.ts'
$feedLog = Join-Path $temp 'input-feeder.log'
$config = Join-Path $temp 'channels.yaml'
$uiConfig = Join-Path $temp 'ui.yaml'
$feedProcess = $null
$appProcess = $null
$uiProcess = $null

Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class TransCoreWindowProbe {
  delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumWindowsProc callback, IntPtr extra);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
  public static string[] VisibleTitles() {
    var titles = new List<string>();
    EnumWindows((hWnd, lParam) => {
      if (IsWindowVisible(hWnd)) {
        var text = new StringBuilder(512);
        GetWindowText(hWnd, text, text.Capacity);
        if (text.Length > 0) titles.Add(text.ToString());
      }
      return true;
    }, IntPtr.Zero);
    return titles.ToArray();
  }
}
'@

try {
  if ($UnlicensedAppDirectory) {
    $UnlicensedAppDirectory = (Resolve-Path $UnlicensedAppDirectory).Path
    $unlicensedExe = Join-Path $UnlicensedAppDirectory 'TransCore.exe'
    Assert (Test-Path $unlicensedExe) 'The unlicensed TransCore.exe is missing from its build output.'
    Assert (-not (Test-Path (Join-Path $UnlicensedAppDirectory 'TransCore.license'))) 'The unlicensed build unexpectedly contains a license file.'
    $unlicensedCheck = Start-Process -FilePath $unlicensedExe -ArgumentList '--check' -WorkingDirectory $UnlicensedAppDirectory -PassThru -Wait
    Assert ($unlicensedCheck.ExitCode -eq 0) "The unlicensed packaged app did not pass --check (exit $($unlicensedCheck.ExitCode))."
  }

  Assert (Test-Path $exe) 'TransCore.exe is missing from the build output.'
  Assert (Test-Path (Join-Path $AppDirectory 'TransCore.license')) 'Signed demo license is missing from the build output.'
  Assert (Test-Path $ffmpeg) 'Bundled ffmpeg.exe is missing.'
  Assert (Test-Path $ffprobe) 'Bundled ffprobe.exe is missing.'

  $checkProcess = Start-Process -FilePath $exe -ArgumentList '--check' -WorkingDirectory $AppDirectory -PassThru -Wait
  Assert ($checkProcess.ExitCode -eq 0) "Packaged TransCore --check failed with exit code $($checkProcess.ExitCode)."
  & $ffmpeg -hide_banner -version
  Assert ($LASTEXITCODE -eq 0) 'Bundled FFmpeg did not start.'
  & $ffprobe -hide_banner -version
  Assert ($LASTEXITCODE -eq 0) 'Bundled ffprobe did not start.'

  # Exercise the actual Edge WebView2/Python.NET path and require a native window.
  $webviewSetup = Join-Path $AppDirectory 'WebView2Setup.exe'
  $installer = Start-Process -FilePath $webviewSetup -ArgumentList '/silent /install' -PassThru -Wait
  Assert (($installer.ExitCode -eq 0) -or ($installer.ExitCode -eq 3010)) "WebView2 Runtime installation failed with exit code $($installer.ExitCode)."
  @'
server:
  host: 127.0.0.1
  port: 18081
channels: []
'@ | Set-Content -Path $uiConfig -Encoding UTF8
  $uiProcess = Start-Process -FilePath $exe -ArgumentList @('--config', $uiConfig) -WorkingDirectory $AppDirectory -PassThru
  $windowFound = $false
  $windowFailure = $null
  for ($i = 0; $i -lt 45; $i++) {
    if ($uiProcess.HasExited) { throw "Desktop executable exited early with code $($uiProcess.ExitCode)." }
    $titles = @(Get-WindowTitles)
    if ($titles -contains 'TransCore could not open') {
      $windowFailure = 'TransCore displayed its desktop startup error dialog.'
      break
    }
    if ($titles -contains 'TransCore') { $windowFound = $true; break }
    Start-Sleep -Seconds 1
  }
  Assert $windowFound ($windowFailure ?? 'The packaged executable did not create its TransCore desktop window within 45 seconds.')
  $startupLog = Join-Path $env:LOCALAPPDATA 'TransCore/logs/startup.log'
  Assert (Test-Path $startupLog) 'The packaged app did not create its startup diagnostic log.'
  Assert ((Get-Content $startupLog -Raw).Contains('Starting TransCore')) 'The startup diagnostic log is empty.'
  $dashboard = Invoke-WebRequest 'http://127.0.0.1:18081/' -TimeoutSec 5
  Assert ($dashboard.Content.Contains('Input network interface') -and $dashboard.Content.Contains('Output network interface')) 'The packaged dashboard is missing separate input and output interface selectors.'
  $availableInterfaces = Invoke-RestMethod 'http://127.0.0.1:18081/api/interfaces' -TimeoutSec 5
  Assert (@($availableInterfaces.interfaces).Count -gt 0) 'The packaged app did not discover any configured LAN IPv4 interface.'
  Assert ($dashboard.Content.Contains('for (const [index, select] of selectors.entries())') -and -not $dashboard.Content.Contains('if (select.options.length > 1) continue;')) 'The dashboard did not populate both network interface selectors with every discovered address.'
  Stop-Process -Id $uiProcess.Id -Force -ErrorAction SilentlyContinue
  $uiProcess = $null

  # Build a synthetic two-service MPTS, probe it through the app API, transcode
  # both programs through the packaged FFmpeg, then inspect the captured output.
  & $ffmpeg -hide_banner -loglevel error -y `
    -f lavfi -i 'color=c=red:size=352x288:rate=25' -f lavfi -i 'sine=frequency=440:sample_rate=48000' `
    -f lavfi -i 'color=c=blue:size=352x288:rate=25' -f lavfi -i 'sine=frequency=880:sample_rate=48000' `
    -t 30 -map 0:v:0 -map 1:a:0 -map 2:v:0 -map 3:a:0 `
    -c:v libx264 -preset ultrafast -tune zerolatency -b:v 700k -g 25 -pix_fmt yuv420p `
    -c:a aac -b:a 64k `
    -program 'title=TestNews:program_num=101:st=0:st=1' `
    -program 'title=TestSports:program_num=102:st=2:st=3' `
    -f mpegts $sourceFile
  Assert ($LASTEXITCODE -eq 0 -and (Test-Path $sourceFile)) 'Could not generate the synthetic two-program input stream.'

  @"
server:
  host: 127.0.0.1
  port: 18080
ffmpeg: '$($ffmpeg.Replace('\', '/'))'
channels: []
"@ | Set-Content -Path $config -Encoding UTF8
  $feedProcess = Start-Process -FilePath $ffmpeg -ArgumentList @('-hide_banner', '-loglevel', 'error', '-re', '-stream_loop', '-1', '-i', $sourceFile, '-map', '0', '-c', 'copy', '-program', 'title=TestNews:program_num=101:st=0:st=1', '-program', 'title=TestSports:program_num=102:st=2:st=3', '-f', 'mpegts', 'udp://127.0.0.1:16500?pkt_size=1316') -WorkingDirectory $AppDirectory -PassThru -RedirectStandardError $feedLog
  Start-Sleep -Seconds 2
  Assert (-not $feedProcess.HasExited) "Synthetic IP feeder exited early: $(Get-Content $feedLog -Raw)"
  $appProcess = Start-Process -FilePath $exe -ArgumentList @('--config', $config, '--no-browser') -WorkingDirectory $AppDirectory -PassThru

  $baseUrl = 'http://127.0.0.1:18080'
  $ready = $false
  for ($i = 0; $i -lt 30; $i++) {
    if ($appProcess.HasExited) { throw "Packaged TransCore API process exited early with code $($appProcess.ExitCode)." }
    try { $null = Invoke-RestMethod "$baseUrl/api/status" -TimeoutSec 2; $ready = $true; break } catch { Start-Sleep -Seconds 1 }
  }
  Assert $ready 'Packaged TransCore API did not become ready.'
  $license = Invoke-RestMethod "$baseUrl/api/license" -TimeoutSec 5
  Assert ($license.valid -and $license.type -eq 'demo' -and $license.remaining_seconds -gt 0 -and $license.remaining_seconds -le 259200) 'Packaged app did not activate the signed 72-hour demo license.'
  Assert ($license.machine_id.Length -eq 32) 'Packaged app did not expose its PC ID for paid-license issuance.'
  $info = Invoke-RestMethod "$baseUrl/api/info" -TimeoutSec 5
  Assert $info.ffmpeg_ok 'TransCore API could not launch its bundled FFmpeg.'
  $probe = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/probe" -ContentType 'application/json' -Body (@{ input = 'udp://127.0.0.1:16500'; input_local_address = '127.0.0.1' } | ConvertTo-Json)
  $programs = @($probe.programs)
  Assert ($programs.Count -eq 2) "Input probe found $($programs.Count) programs; expected two."

  $entries = @()
  $serviceId = 201
  foreach ($program in $programs) {
    $entries += @{
      id = "smoke$serviceId"; name = $program.name; program_id = $program.program_id
      video_stream_index = $program.video_stream_index; audio_stream_index = $program.audio_stream_index
      service_id = $serviceId; type = 'sd'; rate_mode = 'cbr'; video_kbps = 1500
    }
    $serviceId++
  }
  $body = @{ input = 'udp://127.0.0.1:16500'; output = 'udp://127.0.0.1:16501'; input_local_address = '127.0.0.1'; output_local_address = '127.0.0.1'; programs = $entries } | ConvertTo-Json -Depth 8
  $added = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/channels/batch" -ContentType 'application/json' -Body $body
  Assert (@($added.channels).Count -eq 2) 'TransCore did not create both selected output services.'
  $outputUrls = @($added.channels | ForEach-Object { $_.output } | Select-Object -Unique)
  Assert ($outputUrls.Count -eq 2) 'Each SPTS service must receive its own output UDP port.'

  Start-Sleep -Seconds 2
  foreach ($channel in $added.channels) {
    $outputProbe = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/probe" -ContentType 'application/json' -Body (@{ input = $channel.output; input_local_address = '127.0.0.1' } | ConvertTo-Json) -TimeoutSec 35
    $outputPrograms = @($outputProbe.programs)
    Assert ($outputPrograms.Count -eq 1) "Output $($channel.output) contains $($outputPrograms.Count) services; expected one SPTS."
    Assert ($outputPrograms[0].program_id -eq $channel.service_id) "Output $($channel.output) contains service $($outputPrograms[0].program_id), expected $($channel.service_id)."
    Assert ($outputPrograms[0].video_codec -eq 'mpeg2video') "Expected MPEG-2 video in $($channel.output), found $($outputPrograms[0].video_codec)."
    Assert ($outputPrograms[0].audio_codec -eq 'mp2') "Expected MP2 audio in $($channel.output), found $($outputPrograms[0].audio_codec)."

    $expectedColor = if ([int]$channel.program_id -eq 101) { 'red' } else { 'blue' }
    $pixelPath = Join-Path $temp "service-$($channel.service_id).rgb"
    & $ffmpeg -hide_banner -loglevel error -y -i $channel.output -map '0:v:0' -frames:v 1 -vf 'scale=1:1:flags=neighbor,format=rgb24' -f rawvideo $pixelPath
    Assert ($LASTEXITCODE -eq 0 -and (Test-Path $pixelPath)) "Could not inspect video from $($channel.output)."
    $pixel = [IO.File]::ReadAllBytes($pixelPath)
    Assert ($pixel.Length -ge 3) "No decoded video pixel was captured from $($channel.output)."
    if ($expectedColor -eq 'red') {
      Assert ($pixel[0] -gt ($pixel[2] * 1.5)) "Service $($channel.program_id) should contain the red test video; RGB was $($pixel[0]),$($pixel[1]),$($pixel[2])."
    } else {
      Assert ($pixel[2] -gt ($pixel[0] * 1.5)) "Service $($channel.program_id) should contain the blue test video; RGB was $($pixel[0]),$($pixel[1]),$($pixel[2])."
    }

    $expectedFrequency = if ([int]$channel.program_id -eq 101) { 440 } else { 880 }
    $otherFrequency = if ($expectedFrequency -eq 440) { 880 } else { 440 }
    $meanVolumes = @{}
    foreach ($frequency in @($expectedFrequency, $otherFrequency)) {
      $audioLog = Join-Path $temp "service-$($channel.service_id)-$frequency-audio.log"
      $audioFilter = "bandpass=f=${frequency}:width_type=h:width=120,volumedetect"
      & $ffmpeg -hide_banner -nostats -i $channel.output -map '0:a:0' -t 1.5 -af $audioFilter -f null - 2> $audioLog
      Assert ($LASTEXITCODE -eq 0) "Could not inspect audio in $($channel.output)."
      $volumeLine = Select-String -Path $audioLog -Pattern 'mean_volume:\s*(-?\d+(\.\d+)?) dB' | Select-Object -Last 1
      Assert ($volumeLine) "Could not measure audio frequency $frequency Hz in $($channel.output)."
      $meanVolumes[$frequency] = [double]$volumeLine.Matches[0].Groups[1].Value
    }
    Assert ($meanVolumes[$expectedFrequency] -gt ($meanVolumes[$otherFrequency] + 10)) "Service $($channel.program_id) audio does not match its expected $expectedFrequency Hz source tone."
  }
  Write-Host 'PASS: packaged EXE, desktop window, two SPTS outputs, matching red/blue video, matching 440/880 Hz audio, and output probes.'
}
finally {
  foreach ($process in @($appProcess, $feedProcess, $uiProcess)) {
    if ($process -and -not $process.HasExited) { Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue }
  }
}
