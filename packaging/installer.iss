; Inno Setup 6 installer script for ElementBench (Windows x64).
;
; Builds a single clickable installer (`dist\ElementBench-<version>-Setup.exe`) that:
;   - Defaults to a per-user install (`%LOCALAPPDATA%\Programs\ElementBench`) with NO admin prompt
;     required, while still allowing an admin to pick "Install for all users" if desired.
;   - Uses custom ElementBench dark-mode wizard banners & icons (`packaging\assets\*.bmp`).
;   - Lets the user pick their install folder, optional custom NIST database folder
;     (stored in `HKCU\Environment\ELEMENTBENCH_DATA` if changed from default), and Desktop shortcut.
;   - Preserves the local NIST database across upgrades and uninstalls.
;   - Registers a clean Windows uninstaller with our custom icon.
;
; Build automatically via:
;   python scripts/build_exe.py --installer
; Or invoke Inno Setup directly (after `python scripts/build_exe.py`):
;   iscc /DAppVersion=0.2.0 packaging\installer.iss

#ifndef AppVersion
  #define AppVersion "0.2.0"
#endif

#define AppName "ElementBench"
#define AppPublisher "John Smith (University of Utah)"
#define AppURL "https://github.com/smithjt6/ElementBench"
#define AppExeName "ElementBench.exe"
#define RepoRoot ".."
#define DistDir "..\dist\ElementBench"

[Setup]
; Stable GUID so future versions upgrade cleanly in-place instead of creating duplicate entries.
AppId={{8C3F4E12-9B6A-4D7E-A5C1-2F9E7B40D1A8}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases

; Per-user install by default (no admin rights needed on lab PCs), with option for all-users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes

; Architecture & minimum Windows version (Edge WebView2 is built into Windows 10/11).
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

; Show MIT license and let the user pick folder + optional shortcuts.
LicenseFile={#RepoRoot}\LICENSE
DisableDirPage=no
DisableProgramGroupPage=auto

; Branding & compression.
SetupIconFile={#RepoRoot}\src\elementbench\app\assets\icon.ico
WizardImageFile=assets\wizard_banner.bmp
WizardSmallImageFile=assets\wizard_small.bmp
WizardImageStretch=no
WizardImageBackColor=$1B140F
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

; Notify Windows if ELEMENTBENCH_DATA was set in HKCU\Environment.
ChangesEnvironment=yes

; Output location (`dist\ElementBench-<version>-Setup.exe`).
OutputDir={#RepoRoot}\dist
OutputBaseFilename=ElementBench-{#AppVersion}-Setup

; Gracefully ask to close ElementBench.exe if upgrading while the app is open.
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Remove stale _internal files (upgraded DLLs, old hashed Vite assets) before extracting a new version.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; Bundle the entire PyInstaller --onedir output (`ElementBench.exe` + `_internal\`).
Source: "{#DistDir}\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#DistDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#DistDir}\elementbench-mcp.exe"; DestDir: "{app}"; Flags: ignoreversion

[Registry]
; Only write ELEMENTBENCH_DATA when the user chooses a folder other than the default %LOCALAPPDATA%\elementbench.
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "ELEMENTBENCH_DATA"; ValueData: "{code:GetDataDir}"; Check: UseCustomDataDir

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
var
  DataDirPage: TInputDirWizardPage;
  DefaultDataDir: String;

procedure InitializeWizard;
var
  ExistingEnv: String;
begin
  DefaultDataDir := ExpandConstant('{localappdata}\elementbench');
  ExistingEnv := Trim(GetEnv('ELEMENTBENCH_DATA'));

  DataDirPage := CreateInputDirPage(
    wpSelectDir,
    'NIST Database & Data Folder',
    'Where should ElementBench keep its local NIST atomic-line database?',
    'Select the folder where ElementBench will store nist_handbook.sqlite and its raw-page cache. ' +
    'Leave the default unless you prefer another drive or shared folder.' + #13#10 + #13#10 +
    'When you first open ElementBench, a guided dialog will offer to build the NIST database for you.',
    False,
    ''
  );
  DataDirPage.Add('');

  if ExistingEnv <> '' then
    DataDirPage.Values[0] := ExistingEnv
  else
    DataDirPage.Values[0] := DefaultDataDir;
end;

function GetDataDir(Param: String): String;
begin
  Result := RemoveBackslashUnlessRoot(Trim(DataDirPage.Values[0]));
end;

function UseCustomDataDir: Boolean;
var
  Chosen: String;
begin
  Chosen := GetDataDir('');
  Result := (Chosen <> '') and (CompareText(Chosen, RemoveBackslashUnlessRoot(DefaultDataDir)) <> 0);
end;

function GetInstalledVersion: String;
var
  UninstallKey: String;
  Ver: String;
begin
  Result := '';
  UninstallKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{8C3F4E12-9B6A-4D7E-A5C1-2F9E7B40D1A8}_is1';
  if RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', Ver) then
    Result := Ver
  else if RegQueryStringValue(HKLM, UninstallKey, 'DisplayVersion', Ver) then
    Result := Ver;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
var
  S, PrevVer: String;
begin
  S := '';
  PrevVer := GetInstalledVersion;
  if PrevVer <> '' then
    S := S + 'Existing installation detected:' + NewLine +
         Space + 'Upgrading ElementBench ' + PrevVer + ' -> {#AppVersion} (NIST database preserved)' +
         NewLine + NewLine;
  if MemoDirInfo <> '' then
    S := S + MemoDirInfo + NewLine + NewLine;
  S := S + 'NIST database & data folder:' + NewLine + Space + GetDataDir('') + NewLine + NewLine;
  if MemoGroupInfo <> '' then
    S := S + MemoGroupInfo + NewLine + NewLine;
  if MemoTasksInfo <> '' then
    S := S + MemoTasksInfo + NewLine;
  Result := S;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { Going back to the default folder must also clear a previously saved custom one. }
  if (CurStep = ssPostInstall) and not UseCustomDataDir then
    RegDeleteValue(HKCU, 'Environment', 'ELEMENTBENCH_DATA');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir, EnvVal: String;
  HasData: Boolean;
begin
  if (CurUninstallStep <> usPostUninstall) or UninstallSilent then
    Exit;

  EnvVal := '';
  if RegQueryStringValue(HKCU, 'Environment', 'ELEMENTBENCH_DATA', EnvVal) and (Trim(EnvVal) <> '') then
    DataDir := RemoveBackslashUnlessRoot(Trim(EnvVal))
  else
    DataDir := ExpandConstant('{localappdata}\elementbench');

  HasData :=
    FileExists(DataDir + '\nist_handbook.sqlite') or
    FileExists(DataDir + '\nist_asd.sqlite') or
    DirExists(DataDir + '\nist_cache') or
    FileExists(DataDir + '\desktop.log');

  if not HasData then
    Exit;

  if MsgBox(
    'Do you also want to remove the local NIST database and cached pages in:' + #13#10 +
    DataDir + #13#10 + #13#10 +
    'Choose No if you plan to reinstall or upgrade ElementBench later.',
    mbConfirmation,
    MB_YESNO or MB_DEFBUTTON2
  ) = IDYES then
  begin
    DeleteFile(DataDir + '\nist_handbook.sqlite');
    DeleteFile(DataDir + '\nist_asd.sqlite');
    DeleteFile(DataDir + '\desktop.log');
    DelTree(DataDir + '\nist_cache', True, True, True);
    { Only deletes DataDir itself if empty, so user files in a shared folder are never touched. }
    RemoveDir(DataDir);
    if EnvVal <> '' then
      RegDeleteValue(HKCU, 'Environment', 'ELEMENTBENCH_DATA');
  end;
end;
