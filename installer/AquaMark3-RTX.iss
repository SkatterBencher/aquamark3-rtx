; AquaMark3 RTX setup. Built by installer\build.ps1, which stages the payload and passes the defines below.
;   offline:  ISCC /DAppVer=0.1 /DPayload=<dir> /DOutDir=<dir> AquaMark3-RTX.iss
;   online:   the same plus /DOnline /DBaseUrl=<release download URL ending in /> and the size and SHA-256 of each archive
; The player brings their own AquaMark3. Setup copies it into a new folder, replaces aquamark.exe with the
; Vista/x64-fixed one if theirs is the original 2003 file, and adds the RTX Remix runtime, the mod, the configs and
; the launcher. Their own AquaMark3 folder is not changed.

#ifndef AppVer
  #define AppVer "0.1"
#endif
#ifndef Payload
  #error Payload not defined (run installer\build.ps1)
#endif
#ifndef OutDir
  #define OutDir "."
#endif

[Setup]
AppId={{140BCDCB-A76B-476B-BD5B-0F1B9683E1EC}
AppName=AquaMark3 RTX
AppVersion={#AppVer}
AppVerName=AquaMark3 RTX {#AppVer}
AppPublisher=SkatterBencher
AppPublisherURL=https://am3rtx.skatterbencher.com
AppSupportURL=https://github.com/SkatterBencher/aquamark3-rtx
DefaultDirName={%USERPROFILE}\AquaMark3-RTX
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#Payload}\launcher\aquamark3-rtx.ico
UninstallDisplayIcon={app}\AquaMark3 RTX.exe
UninstallDisplayName=AquaMark3 RTX
InfoBeforeFile={#Payload}\docs\before-install.txt
OutputDir={#OutDir}
#ifdef Online
OutputBaseFilename=AquaMark3-RTX-{#AppVer}-setup-online
ArchiveExtraction=full
Compression=lzma2
SolidCompression=yes
#else
OutputBaseFilename=AquaMark3-RTX-{#AppVer}-setup-offline
; The textures are already block-compressed (BC) and barely shrink; fast compression keeps the build short.
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=max
#endif

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#Payload}\installer\setup-steps.ps1"; Flags: dontcopy
Source: "{#Payload}\fix\aquamark.exe"; DestDir: "{app}"; Flags: ignoreversion; Check: NeedsFix
Source: "{#Payload}\fix\direcpll.dll"; DestDir: "{app}"; Flags: ignoreversion; Check: NeedsDllFix
Source: "{#Payload}\launcher\AquaMark3 RTX.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\config\rtx.conf"; DestDir: "{app}"; DestName: "rtx.conf.template"; Flags: ignoreversion
Source: "{#Payload}\config\user.conf"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\config\BenchConfig.txt"; DestDir: "{app}"; Flags: onlyifdoesntexist
Source: "{#Payload}\docs\*"; DestDir: "{app}\AquaMark3 RTX docs"; Flags: ignoreversion
#ifdef Online
Source: "{#BaseUrl}aquamark3-rtx-runtime-{#AppVer}.7z"; DestName: "aquamark3-rtx-runtime-{#AppVer}.7z"; DestDir: "{app}"; \
  ExternalSize: {#RuntimeSize}; Hash: "{#RuntimeHash}"; Flags: external download extractarchive recursesubdirs createallsubdirs ignoreversion
Source: "{#BaseUrl}aquamark3-rtx-mod-{#AppVer}-1.7z"; DestName: "aquamark3-rtx-mod-{#AppVer}-1.7z"; DestDir: "{app}\rtx-remix\mods\am3_upscaled"; \
  ExternalSize: {#Mod1Size}; Hash: "{#Mod1Hash}"; Flags: external download extractarchive recursesubdirs createallsubdirs ignoreversion
Source: "{#BaseUrl}aquamark3-rtx-mod-{#AppVer}-2.7z"; DestName: "aquamark3-rtx-mod-{#AppVer}-2.7z"; DestDir: "{app}\rtx-remix\mods\am3_upscaled"; \
  ExternalSize: {#Mod2Size}; Hash: "{#Mod2Hash}"; Flags: external download extractarchive recursesubdirs createallsubdirs ignoreversion
#else
Source: "{#Payload}\runtime\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "{#Payload}\mod\am3_upscaled\*"; DestDir: "{app}\rtx-remix\mods\am3_upscaled"; Flags: recursesubdirs createallsubdirs ignoreversion
#endif

[Icons]
Name: "{autoprograms}\AquaMark3 RTX"; Filename: "{app}\AquaMark3 RTX.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\AquaMark3 RTX"; Filename: "{app}\AquaMark3 RTX.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\AquaMark3 RTX.exe"; Description: "Start AquaMark3 RTX"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; The install folder only holds the copy of AquaMark3 that setup made, plus what Remix writes while running.
Type: filesandordirs; Name: "{app}"

[Code]
const
  // SHA-256 of aquamark.exe: the 2003 original, and the community Vista/x64 fix (2008) setup installs instead.
  OriginalExe = 'efe75ccfac750bde9711e35e61f19a35db14fdbf34fe2e05fdd2745466af499e';
  FixedExe = '84b1fa57341dd676bbca0c731aba2b2b4bb2a5792d6e03d8db5b9bd8105164c5';
  // direcpll.dll 4.10.01.53 (EnTech) from the same fix; AquaMark3 2003 shipped 4.10.1.40.
  FixedDll = '8bc95e00d2a3a62d1ac064c20166bed74f24df694b3d4af3f5f66ae26a3cd3ed';

var
  GamePage: TInputDirWizardPage;
  LicencePage: TInputFileWizardPage;
  ExeIsOriginal, DllIsOld: Boolean;

function LicenceFile: String;
begin
  Result := ExpandConstant('{userdocs}\AquaMark3\License.txt');
end;

function FindGameDir: String;
var
  Candidates: array of String;
  I: Integer;
begin
  Candidates := [ExpandConstant('{commonpf32}\AquaMark3'), ExpandConstant('{commonpf64}\AquaMark3'), 'C:\AquaMark3', 'C:\Games\AquaMark3'];
  Result := Candidates[0];
  for I := 0 to GetArrayLength(Candidates) - 1 do
    if FileExists(Candidates[I] + '\aquamark.exe') then begin
      Result := Candidates[I];
      Exit;
    end;
end;

procedure InitializeWizard;
var
  Registered: String;
begin
  GamePage := CreateInputDirPage(wpInfoBefore, 'Your AquaMark3',
    'Where is AquaMark3 installed?',
    'AquaMark3 RTX needs your own copy of AquaMark3 (the 2003 benchmark). Setup copies it into the AquaMark3 RTX ' +
    'folder and leaves your AquaMark3 folder as it is.' + #13#10#13#10 + 'Select the folder that contains aquamark.exe:',
    False, '');
  GamePage.Add('');
  // Silent installs: setup.exe /VERYSILENT /GAMEDIR="<AquaMark3 folder>" [/LICENCE="<License.txt>"] [/DIR="<install folder>"]
  if ExpandConstant('{param:GAMEDIR|}') <> '' then
    GamePage.Values[0] := ExpandConstant('{param:GAMEDIR|}')
  else
    GamePage.Values[0] := FindGameDir;

  if FileExists(LicenceFile) then
    Registered := 'Your AquaMark3 is already registered (' + LicenceFile + '). You can skip this page.'
  else
    Registered := 'Without a licence, AquaMark3 runs from its menu at 1024x768. The benchmark run at other resolutions ' +
      'needs AquaMark3 Professional Plus or higher.';
  LicencePage := CreateInputFilePage(GamePage.ID, 'AquaMark3 licence (optional)',
    'Do you have an AquaMark3 licence?',
    Registered + #13#10#13#10 + 'If you have the License.txt file from your AquaMark3 licence e-mail, select it here. ' +
    'You can also do this later in the AquaMark3 RTX launcher, or enter your name and key in the game itself.');
  LicencePage.Add('License.txt (optional):', 'License.txt|License.txt|Text files (*.txt)|*.txt', '.txt');
  LicencePage.Values[0] := ExpandConstant('{param:LICENCE|}');
end;

function IsEmptyDir(Dir: String): Boolean;
var
  F: TFindRec;
begin
  Result := True;
  if FindFirst(AddBackslash(Dir) + '*', F) then
    try
      repeat
        if (F.Name <> '.') and (F.Name <> '..') then begin
          Result := False;
          Exit;
        end;
      until not FindNext(F);
    finally
      FindClose(F);
    end;
end;

// Checks the player's AquaMark3 folder: '' when fine, otherwise the problem. Sets ExeIsOriginal.
function CheckGameDir(Dir: String): String;
var
  Hash: String;
begin
  Result := '';
  Dir := RemoveBackslashUnlessRoot(Dir);
  if not FileExists(Dir + '\aquamark.exe') or not FileExists(Dir + '\pak\data1.pak') then begin
    Result := 'This folder doesn''t contain AquaMark3 (aquamark.exe and pak\data1.pak): ' + Dir + #13#10#13#10 +
      'Select the folder AquaMark3 is installed in.';
    Exit;
  end;
  DllIsOld := not FileExists(Dir + '\direcpll.dll') or (GetSHA256OfFile(Dir + '\direcpll.dll') <> FixedDll);
  Hash := GetSHA256OfFile(Dir + '\aquamark.exe');
  if Hash = OriginalExe then
    ExeIsOriginal := True
  else if Hash = FixedExe then
    ExeIsOriginal := False
  else
    Result := 'This aquamark.exe is not a version setup knows (SHA-256 ' + Hash + ').' + #13#10#13#10 +
      'AquaMark3 RTX supports AquaMark3 3.0 as released in 2003, with or without the Vista/x64 fix. ' +
      'Reinstall AquaMark3 from its original installer and try again.';
end;

// Runs in every mode, also silent installs where the wizard pages are skipped.
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := CheckGameDir(GamePage.Values[0]);
  if (Result = '') and (LicencePage.Values[0] <> '') and not FileExists(LicencePage.Values[0]) then
    Result := 'The licence file doesn''t exist: ' + LicencePage.Values[0];
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Dir, Problem: String;
begin
  Result := True;
  if CurPageID = GamePage.ID then begin
    Problem := CheckGameDir(GamePage.Values[0]);
    if Problem <> '' then begin
      MsgBox(Problem, mbError, MB_OK);
      Result := False;
    end;
  end else if CurPageID = LicencePage.ID then begin
    if (LicencePage.Values[0] <> '') and not FileExists(LicencePage.Values[0]) then begin
      MsgBox('The licence file doesn''t exist. Select it again, or leave the field empty.', mbError, MB_OK);
      Result := False;
    end;
  end else if CurPageID = wpSelectDir then begin
    Dir := RemoveBackslashUnlessRoot(WizardDirValue);
    if CompareText(Dir, RemoveBackslashUnlessRoot(GamePage.Values[0])) = 0 then begin
      MsgBox('Choose a different folder than your AquaMark3 folder: setup makes a separate copy.', mbError, MB_OK);
      Result := False;
    end else if DirExists(Dir) and not FileExists(Dir + '\AquaMark3 RTX.exe') and not IsEmptyDir(Dir) then begin
      MsgBox('This folder is not empty. Choose a new or empty folder (or an earlier AquaMark3 RTX install).', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function NeedsFix: Boolean;
begin
  Result := ExeIsOriginal;
end;

function NeedsDllFix: Boolean;
begin
  Result := DllIsOld;
end;

procedure RunStep(Stage, Status: String);
var
  Params: String;
  Code: Integer;
begin
  WizardForm.StatusLabel.Caption := Status;
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{tmp}\setup-steps.ps1') + '" -Stage ' + Stage +
    ' -InstallDir "' + RemoveBackslashUnlessRoot(ExpandConstant('{app}')) + '"';
  if Stage = 'copy' then
    Params := Params + ' -GameDir "' + RemoveBackslashUnlessRoot(GamePage.Values[0]) + '"';
  if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params, '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
    RaiseException('Setup step "' + Stage + '" failed. Details are in ' + ExpandConstant('{app}\AquaMark3-RTX-setup.log'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Target: String;
begin
  if CurStep = ssInstall then begin
    ExtractTemporaryFile('setup-steps.ps1');
    RunStep('copy', 'Copying your AquaMark3...');
  end else if CurStep = ssPostInstall then begin
    RunStep('finish', 'Preparing the terrain and the settings...');
    if LicencePage.Values[0] <> '' then begin
      Target := LicenceFile;
      ForceDirectories(ExtractFileDir(Target));
      if FileExists(Target) and (CompareText(Target, LicencePage.Values[0]) <> 0) then
        FileCopy(Target, Target + '.bak', False);
      if CompareText(Target, LicencePage.Values[0]) <> 0 then
        if not FileCopy(LicencePage.Values[0], Target, False) then
          MsgBox('Could not copy the licence file to ' + Target + '. You can do it later in the launcher.', mbError, MB_OK);
    end;
  end;
end;
