#ifndef AppVersion
  #error AppVersion required
#endif
[Setup]
AppId={{BA56B499-6CD7-42C7-B65C-BAFB4EE4FBCE}
AppName=Insignia Diagnostics
AppVersion={#AppVersion}
AppPublisher=dotbzk
AppSupportURL=https://github.com/dotbzk/car_scanner
DefaultDirName={localappdata}\Programs\Insignia Diagnostics
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
DisableDirPage=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Insignia.exe
SetupIconFile=Insignia.ico
OutputDir=..\dist
OutputBaseFilename=Insignia-Diagnostics-Setup-{#AppVersion}
Compression=lzma2/fast
SolidCompression=no
RestartApplications=no
CloseApplications=yes

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Ярлыки"

[Files]
Source: "..\dist\Insignia.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\examples\*.csv"; DestDir: "{app}\examples"; Flags: ignoreversion
Source: "WebView2.exe"; Flags: dontcopy nocompression

[INI]
Filename: "{app}\installed.ini"; Section: "Application"; Key: "Version"; String: "{#AppVersion}"; Flags: uninsdeleteentry uninsdeletesectionifempty

[Icons]
Name: "{userprograms}\Insignia Diagnostics"; Filename: "{app}\Insignia.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Insignia Diagnostics"; Filename: "{app}\Insignia.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Insignia.exe"; Description: "Запустить Insignia Diagnostics"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\installed.ini"

[Code]
function HasRuntime: Boolean;
var
  Version: String;
  Key: String;
begin
  Key := 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result := (RegQueryStringValue(HKLM32, Key, 'pv', Version) and
             (Version <> '') and (Version <> '0.0.0.0')) or
            (RegQueryStringValue(HKCU, Key, 'pv', Version) and
             (Version <> '') and (Version <> '0.0.0.0'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if WizardSilent then Sleep(2500);
  if not HasRuntime then begin
    ExtractTemporaryFile('WebView2.exe');
    if not Exec(ExpandConstant('{tmp}\WebView2.exe'), '/silent /install', '',
                SW_HIDE, ewWaitUntilTerminated, Code) or not HasRuntime then
      Result := 'Не удалось установить Microsoft Edge WebView2. Установите WebView2 Runtime и повторите попытку.';
  end;
end;
