; Inno Setup Script for Echo Download Manager

#define MyAppName "Echo Download Manager"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Echo"
#define MyAppExeName "EchoDownloadManager.exe"

[Setup]
AppId={{8F5E3A2D-7C41-4A9E-B2D1-6E3F9C01A47B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppComments=Fast multi-platform media, audio, image, and direct file download manager.
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
AllowNoIcons=yes
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=no
DisableReadyPage=no
DisableFinishedPage=no
InfoBeforeFile=installer\info_before.txt
InfoAfterFile=installer\info_after.txt
OutputDir=dist
OutputBaseFilename=EchoDownloadManager_Setup_{#MyAppVersion}
SetupIconFile=ui\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
WizardImageFile=installer\wizard_side.bmp
WizardSmallImageFile=installer\wizard_small.bmp
WizardImageStretch=no
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=EchoDownloadManagerMutex
CloseApplications=yes
CloseApplicationsFilter=*.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Launch {#MyAppName} automatically when Windows starts"; GroupDescription: "Startup options:"; Flags: unchecked

[Files]
Source: "dist\EchoDownloadManager\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppName}"; ValueData: """{app}\{#MyAppExeName}"" --minimized"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; Flags: nowait; Check: ShouldRelaunchEcho

[Code]
function ExtractIconExW(lpszFile: string; nIconIndex: Integer; var phiconLarge, phiconSmall: LongWord; nIcons: LongWord): LongWord;
  external 'ExtractIconExW@shell32.dll stdcall';
function SetClassLongW(hWnd: HWND; nIndex: Integer; dwNewLong: LongWord): LongWord;
  external 'SetClassLongW@user32.dll stdcall';

function ShouldRelaunchEcho(): Boolean;
var
  i: Integer;
begin
  Result := False;
  for i := 1 to ParamCount do
  begin
    if CompareText(ParamStr(i), '/RELAUNCH_ECHO') = 0 then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

procedure InitializeWizard();
var
  hLarge, hSmall: LongWord;
begin
  hLarge := 0;
  hSmall := 0;
  if ExtractIconExW(ExpandConstant('{srcexe}'), 0, hLarge, hSmall, 1) > 0 then
  begin
    if hLarge <> 0 then
    begin
      SendMessage(WizardForm.Handle, $0080, 1, hLarge);
      SetClassLongW(WizardForm.Handle, -14, hLarge);
    end;
    if hSmall <> 0 then
    begin
      SendMessage(WizardForm.Handle, $0080, 0, hSmall);
      SetClassLongW(WizardForm.Handle, -34, hSmall);
    end;
  end;
end;
