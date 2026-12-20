; Licensed customer installer. Build from the repository root with ISCC.exe.
[Setup]
AppId={{A249D48C-7C3D-4F77-91F8-425AA63AB140}
AppName=TransCore
AppVersion=0.2.0
AppPublisher=TransCore
DefaultDirName={localappdata}\Programs\TransCore
DefaultGroupName=TransCore
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
OutputDir=..\dist\installers
OutputBaseFilename=TransCore-Client-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\TransCore.exe
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\licensed\TransCore\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\TransCore"; Filename: "{app}\TransCore.exe"
Name: "{autodesktop}\TransCore"; Filename: "{app}\TransCore.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\WebView2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Checking Microsoft Edge WebView2 Runtime..."; Flags: waituntilterminated skipifsilent; Check: not IsWebView2Installed
Filename: "{app}\TransCore.exe"; Description: "Launch TransCore"; Flags: postinstall nowait skipifsilent runasoriginaluser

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
