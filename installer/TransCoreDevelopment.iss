; Internal unlicensed development installer. Build from the repository root with ISCC.exe.
[Setup]
AppId={{46322EC0-39EE-437B-AB3E-42C2902DDA71}
AppName=TransCore Development (Unlicensed)
AppVersion=0.2.0
AppPublisher=TransCore - Internal
DefaultDirName={localappdata}\Programs\TransCore Development
DefaultGroupName=TransCore Development
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
OutputDir=..\dist\installers
OutputBaseFilename=TransCore-Development-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\TransCore.exe
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\dist\dev\TransCore\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\TransCore Development (Unlicensed)"; Filename: "{app}\TransCore.exe"

[Run]
Filename: "{app}\WebView2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Checking Microsoft Edge WebView2 Runtime..."; Flags: waituntilterminated skipifsilent; Check: not IsWebView2Installed
Filename: "{app}\TransCore.exe"; Description: "Launch TransCore Development"; Flags: postinstall nowait skipifsilent

[Code]
function IsWebView2Installed: Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(HKLM64,
    'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
    'pv', Version) or
    RegQueryStringValue(HKLM32,
    'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
    'pv', Version) or
    RegQueryStringValue(HKCU,
    'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
    'pv', Version);
end;
