; Sumo's Windows installer (Inno Setup 7): Sumo, and SumoServe as an option. Per-user, no administrator rights,
; unsigned for now. Copyright Efficiency Solutions LLC. This script is part of SumoServe: PolyForm Shield License 1.0.0
; (see LICENSE.md). Required Notice: Copyright Efficiency Solutions LLC (https://amplifiedarchitect.com/sumo)
;
; The installer is Sumo's. Its first page is the
; Sumo Terms of Use; choosing SumoServe adds a second page, the SumoServe Terms of Use with its license (PolyForm Shield
; 1.0.0), to accept as well, since the two have different licenses. Both texts come from the site build
; (site/build.py writes terms/terms.txt and serve/terms/terms.txt), so the installer shows the same words as
; amplifiedarchitect.com/sumo.
;
; Build (after sumorun/scripts/stage.py, sumorun/installer/make_art.py and the site build): sumorun\installer\build.cmd
;   /DAppVersion=<version>      Sumo's release version (e.g. 160.0.8195.35); the setup is Sumo-Setup-<version>.exe
;   /DServeVersion=<version>    in Sumo's setup: SumoServe's own version, for its entry in Windows' Apps list
;   /DSumoBrowserDir=<folder>   the folder with Sumo's mini_installer.exe: the Sumo checkbox. Without it the setup is
;                               SumoServe's own: SumoServe-Setup-<version>.exe (its own app id, folder and Apps entry)
;   /DSumoTerms=<file> /DSumoRunTerms=<file>   the two terms texts (default: the site build on D:)
; Silent install: Sumo-Setup-<v>.exe /VERYSILENT /COMPONENTS=browser,run [/Model=<id>] [/ModelDir=<dir>] | [/ModelFolder=<dir>]
;   [/PreparedDir=<dir>]   (a silent install accepts both terms, as Inno's own license page does)
;
; Layout: two products, each as its own updater and uninstaller expect it. Sumo is installed by its own
; mini_installer into %LOCALAPPDATA%\Sumo\Application, the folder its updates go to; copying the browser's files
; anywhere else would leave the first update beside them and the shortcuts on the old version. SumoServe goes where its
; own setup puts it ({app}, %LOCALAPPDATA%\Programs\SumoServe), under its own app id, so that setup updates it later.
; Sumo's setup has a page with the checkboxes Sumo and SumoServe. With SumoServe, the model page asks for the model and
; the folder it goes to (any drive); "No model now" leaves that to SumoServe's first start. The app's first start does the
; download and the preparing (resumable, every file checked), with no more questions, so the installer itself stays small.

#ifndef AppVersion
  ; its one home: app\sumorun\__init__.py
  #define VersionFile FileOpen(SourcePath + "..\app\sumorun\__init__.py")
  #define VersionLine ""
  #sub ReadVersionLine
    #if Pos("__version__", VersionLine) != 1
      #expr VersionLine = FileRead(VersionFile)
    #endif
  #endsub
  #define VersionI
  #for {VersionI = 0; VersionI < 40 && !FileEof(VersionFile); VersionI++} ReadVersionLine
  #expr FileClose(VersionFile)
  #define AppVersion Copy(VersionLine, Pos('"', VersionLine) + 1, RPos('"', VersionLine) - Pos('"', VersionLine) - 1)
#endif
#ifndef Dist
  #define Dist "..\..\build\dist\SumoServe"
#endif
#define Art "..\..\build\installer-art"
; the pictures: Sumo's logo in Sumo's setup, the running sumo (SumoServe's mark) in SumoServe's own setup
#ifdef SumoBrowserDir
  #define ArtSet Art
#else
  #define ArtSet Art + "\serve"
#endif
#ifndef SumoTerms
  #define SumoTerms "D:\sumo\build\site\sumo\terms\terms.txt"
#endif
#ifndef SumoRunTerms
  #define SumoRunTerms "D:\sumo\build\site\sumo\serve\terms\terms.txt"
#endif
#if !FileExists(SumoTerms) || !FileExists(SumoRunTerms)
  #error The terms texts are missing: build the site first (site/build.py in the Sumo workspace)
#endif
#if !FileExists(ArtSet + "\sumo-setup.ico")
  #error The installer's pictures are missing: python3 sumorun/installer/make_art.py
#endif
; Which product the setup is: Sumo's (with the browser) or SumoServe's own. What Inno installs is SumoServe
; in both, so both have SumoServe's app id and folder. SumoAppId is the id of the older setups that put SumoServe inside
; a "Sumo" install (RemoveSumoServeInSumo).
#ifndef SumoAppId
  #define SumoAppId "{2056FDB3-2A40-4484-8B74-AF5F7A4E960E}"
#endif
#ifdef SumoBrowserDir
  #define Product "Sumo"
  #define ProductUrl "https://amplifiedarchitect.com/sumo"
  #define OutName "Sumo-Setup-" + AppVersion
#else
  #define Product "SumoServe"
  #define ProductUrl "https://amplifiedarchitect.com/sumo/serve/"
  #define OutName "SumoServe-Setup-" + AppVersion
#endif
#define ProductId "{17C75392-61DF-484F-A555-57116AECEFB5}"
#define ServeUrl "https://amplifiedarchitect.com/sumo/serve/"
#ifndef ServeVersion
  #define ServeVersion AppVersion
#endif
#ifdef SumoBrowserDir
  #if !FileExists(SumoBrowserDir + "\mini_installer.exe")
    #error SumoBrowserDir has no mini_installer.exe: Sumo's official build makes it (scripts/fix-release.sh)
  #endif
#endif
; where Sumo's own installer puts the browser (chrome/install_static: kProductPathName "Sumo", per user)
#define SumoExe "{localappdata}\Sumo\Application\sumo.exe"
; what Sumo takes on disk once installed, for the page's size and the free-space check
#define SumoInstalledBytes "1100000000"
; the older standalone "Sumo Run" setup that this one replaces (RemoveStandaloneSumoRun); replace_check.py points
; it at a stand-in's id, so the test never touches a real install
#ifndef OldSetupId
  #define OldSetupId "{7C3F2A9E-5B1D-4E8A-9F60-53A1C0D2E4B7}"
#endif
; the engines are not in the setup (with them it is slow to show its first window): the
; install step downloads the one this PC's card needs from EngineUrl, SHA-256 checked, or takes the same file from
; beside the setup (an offline install, or a copied setup folder). sumorun/scripts/engine_pack.py writes the archives and engines.iss.
#ifndef EnginesIss
  #define EnginesIss "..\..\build\installer\engines.iss"
#endif
#if !FileExists(EnginesIss)
  #error The engine archives are missing: python3 sumorun/scripts/engine_pack.py
#endif
#include EnginesIss
#ifndef EngineUrl
  #define EngineUrl "https://amplifiedarchitect.com/sumo/serve/download/"
#endif
; a test install beside the real one (sumorun/tests/engine_check.py): its own AppId and shortcut name, so the real
; install's uninstall entry and shortcuts stay as they are
#ifndef SetupAppId
  #define SetupAppId "{" + ProductId
#endif
#ifndef IconName
  #define IconName "SumoServe"
#endif
; SumoServe's folder
#define RunDir "{app}"
; the models of the model page, from the app's own list (sumorun/scripts/stage.py writes it)
#ifndef ModelsIss
  #define ModelsIss "..\..\build\installer\models.iss"
#endif
#if !FileExists(ModelsIss)
  #error The list of models is missing: python3 sumorun/scripts/stage.py
#endif

#ifndef SetupCompression
  #define SetupCompression "lzma2/max"
#endif

[Setup]
; the product's id (Product above)
AppId={#SetupAppId}
AppName={#Product}
AppVersion={#AppVersion}
AppVerName={#Product} {#AppVersion}
AppPublisher=Efficiency Solutions LLC
AppPublisherURL={#ProductUrl}
AppSupportURL={#ProductUrl}
AppCopyright=Copyright Efficiency Solutions LLC
VersionInfoVersion={#AppVersion}
VersionInfoCompany=Efficiency Solutions LLC
VersionInfoDescription={#Product} Setup
VersionInfoProductName={#Product}
DefaultDirName={localappdata}\Programs\SumoServe
#ifdef SumoBrowserDir
; the folder page would only be about SumoServe, and Sumo's folder is fixed
DisableDirPage=yes
; Sumo has its own entry in Windows' Apps list and its own uninstaller; this one is SumoServe's
Uninstallable=WizardIsComponentSelected('run')
#endif
DefaultGroupName={#Product}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern dark
; clear ground: transparent PNGs, and "none" keeps the transparency so the page shows through
WizardImageFile={#ArtSet}\wizard-large.png
WizardSmallImageFile={#ArtSet}\wizard-small.png
WizardImageBackColor=none
WizardSmallImageBackColor=none
SetupIconFile={#ArtSet}\sumo-setup.ico
UninstallDisplayIcon={app}\SumoServe.exe
UninstallDisplayName=SumoServe
LicenseFile={#SumoTerms}
OutputDir=..\..\build\installer
OutputBaseFilename={#OutName}
Compression={#SetupCompression}
SolidCompression=yes
ArchiveExtraction=enhanced/nopassword
LZMANumBlockThreads=4
CloseApplications=no
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WizardLicense=Sumo Terms of Use
LicenseLabel3=Please read the Sumo Terms of Use. You must accept them to continue with the installation.
SelectComponentsDesc=Select the components to install.
SelectComponentsLabel2=Sumo is the browser. SumoServe runs the assistant's AI model on this PC, under its own license.
#ifndef SumoBrowserDir
SelectDirLabel3=Setup will install [name] into the following folder. The model gets its own folder on a later page.
#endif

[Types]
Name: "full"; Description: "Everything"
Name: "custom"; Description: "Choose"; Flags: iscustom

[Components]
#ifdef SumoBrowserDir
Name: "browser"; Description: "Sumo: the browser, with Shields, Tor windows and the AI assistant"; Types: full custom; ExtraDiskSpaceRequired: {#SumoInstalledBytes}
Name: "run"; Description: "SumoServe: runs the assistant's AI model on this PC (its own license)"; Types: full custom
#else
Name: "run"; Description: "SumoServe"; Types: full custom; Flags: fixed
#endif

[Tasks]
#ifdef SumoBrowserDir
Name: "browsericon"; Description: "Create a Sumo desktop shortcut"; Components: browser
#endif
Name: "desktopicon"; Description: "Create a SumoServe desktop shortcut"; Components: run
Name: "autostart"; Description: "Start SumoServe when I sign in to Windows (in the background, icon in the tray)"; Components: run; Flags: unchecked

[Files]
; the SumoServe terms page's text: its terms, then its license (read by the wizard, never installed from here). FIRST in
; the solid archive: the wizard reads them before its first window, and reading a file of a solid archive unpacks
; everything stored before it
Source: "{#SumoRunTerms}"; DestName: "sumorun-terms.txt"; Flags: dontcopy
Source: "..\..\LICENSE.md"; DestName: "sumorun-license.txt"; Flags: dontcopy
Source: "{#Dist}\*"; DestDir: "{#RunDir}"; Excludes: "\engine-cuda12\*,\engine-intel\*,\engine-amd\*,\engine\sumoserve-engine*.exe,\engine\cublas*,__pycache__,*.pyc"; Components: run; Flags: ignoreversion recursesubdirs createallsubdirs
; the engine: only the one this PC's card needs. RTX 20 and newer: CUDA 13 into engine\; GTX 10 series and Volta only
; (OldCardEngine): CUDA 12 into engine-cuda12\. An Intel Arc B-series card (IntelEngine): into engine-intel\. An AMD card (AmdEngine): into engine-amd\. The archive beside the setup when it is there, else the download.
Source: "{src}\{#Engine13Name}"; DestDir: "{#RunDir}\engine"; ExternalSize: {#Engine13Bytes}; Hash: "{#Engine13Hash}"; Components: run; Check: NewCardEngine and not EngineHere('engine', '{#Engine13Name}') and EngineBeside('{#Engine13Name}'); Flags: external extractarchive recursesubdirs ignoreversion
Source: "{param:EngineUrl|{#EngineUrl}}{#Engine13Name}"; DestName: "{#Engine13Name}"; DestDir: "{#RunDir}\engine"; ExternalSize: {#Engine13Bytes}; Hash: "{#Engine13Hash}"; Components: run; Check: NewCardEngine and not EngineHere('engine', '{#Engine13Name}') and not EngineBeside('{#Engine13Name}'); Flags: external download extractarchive recursesubdirs ignoreversion
Source: "{src}\{#Engine12Name}"; DestDir: "{#RunDir}\engine-cuda12"; ExternalSize: {#Engine12Bytes}; Hash: "{#Engine12Hash}"; Components: run; Check: OldCardEngine and not EngineHere('engine-cuda12', '{#Engine12Name}') and EngineBeside('{#Engine12Name}'); Flags: external extractarchive recursesubdirs ignoreversion
Source: "{param:EngineUrl|{#EngineUrl}}{#Engine12Name}"; DestName: "{#Engine12Name}"; DestDir: "{#RunDir}\engine-cuda12"; ExternalSize: {#Engine12Bytes}; Hash: "{#Engine12Hash}"; Components: run; Check: OldCardEngine and not EngineHere('engine-cuda12', '{#Engine12Name}') and not EngineBeside('{#Engine12Name}'); Flags: external download extractarchive recursesubdirs ignoreversion
Source: "{src}\{#EngineIntelName}"; DestDir: "{#RunDir}\engine-intel"; ExternalSize: {#EngineIntelBytes}; Hash: "{#EngineIntelHash}"; Components: run; Check: IntelEngine and not EngineHere('engine-intel', '{#EngineIntelName}') and EngineBeside('{#EngineIntelName}'); Flags: external extractarchive recursesubdirs ignoreversion
Source: "{param:EngineUrl|{#EngineUrl}}{#EngineIntelName}"; DestName: "{#EngineIntelName}"; DestDir: "{#RunDir}\engine-intel"; ExternalSize: {#EngineIntelBytes}; Hash: "{#EngineIntelHash}"; Components: run; Check: IntelEngine and not EngineHere('engine-intel', '{#EngineIntelName}') and not EngineBeside('{#EngineIntelName}'); Flags: external download extractarchive recursesubdirs ignoreversion
Source: "{src}\{#EngineAmdName}"; DestDir: "{#RunDir}\engine-amd"; ExternalSize: {#EngineAmdBytes}; Hash: "{#EngineAmdHash}"; Components: run; Check: AmdEngine and not EngineHere('engine-amd', '{#EngineAmdName}') and EngineBeside('{#EngineAmdName}'); Flags: external extractarchive recursesubdirs ignoreversion
Source: "{param:EngineUrl|{#EngineUrl}}{#EngineAmdName}"; DestName: "{#EngineAmdName}"; DestDir: "{#RunDir}\engine-amd"; ExternalSize: {#EngineAmdBytes}; Hash: "{#EngineAmdHash}"; Components: run; Check: AmdEngine and not EngineHere('engine-amd', '{#EngineAmdName}') and not EngineBeside('{#EngineAmdName}'); Flags: external download extractarchive recursesubdirs ignoreversion
Source: "{#SumoRunTerms}"; DestDir: "{#RunDir}"; DestName: "SumoServe Terms of Use.txt"; Components: run; Flags: ignoreversion
#ifdef SumoBrowserDir
; Sumo's own installer, already compressed; run by InstallSumo
Source: "{#SumoBrowserDir}\mini_installer.exe"; DestDir: "{tmp}"; Components: browser; Flags: deleteafterinstall nocompression
#endif

[Icons]
; Sumo's shortcuts are its own installer's (InstallSumo)
Name: "{autoprograms}\{#IconName}"; Filename: "{#RunDir}\SumoServe.exe"; Components: run; Comment: "Runs the assistant's AI model on this PC"
Name: "{autodesktop}\{#IconName}"; Filename: "{#RunDir}\SumoServe.exe"; Components: run; Tasks: desktopicon; Check: not IsUpdate

[Registry]
; the sign-in start: written by the app's own setting (Advanced settings > App); the uninstaller removes it
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "SumoServe"; Flags: uninsdeletevalue

[Run]
Filename: "{#RunDir}\SumoServe.exe"; Parameters: "{code:InstallChoice}"; Components: run; Check: not IsUpdate; Flags: waituntilterminated; StatusMsg: "Saving the model choice..."
Filename: "{#RunDir}\SumoServe.exe"; Parameters: "--autostart on"; Components: run; Tasks: autostart; Check: not IsUpdate; Flags: waituntilterminated
#ifdef SumoBrowserDir
Filename: "{#SumoExe}"; Description: "Start Sumo now"; Components: browser; Check: SumoIsInstalled; Flags: nowait postinstall skipifsilent
#endif
Filename: "{#RunDir}\SumoServe.exe"; Description: "Start SumoServe now"; Components: run; Flags: nowait postinstall skipifsilent

[InstallDelete]
; an install under the old name (SumoRun): its program folder and its shortcuts. Its data folder stays (paths.py)
; and its sign-in value is moved to SumoServe's name by the app's first start (autostart.migrate_legacy).
Type: filesandordirs; Name: "{app}\SumoRun"
Type: files; Name: "{autoprograms}\SumoRun.lnk"
Type: files; Name: "{autodesktop}\SumoRun.lnk"

[UninstallRun]
Filename: "{#RunDir}\SumoServe.exe"; Parameters: "--stop"; RunOnceId: "StopSumoRun"; Flags: waituntilterminated

[UninstallDelete]
; SumoServe's own folders, with what Python writes into them at run time (its caches)
Type: filesandordirs; Name: "{#RunDir}\app"
Type: filesandordirs; Name: "{#RunDir}\server"
Type: filesandordirs; Name: "{#RunDir}\runtime"
Type: filesandordirs; Name: "{#RunDir}\engine"
Type: filesandordirs; Name: "{#RunDir}\engine-cuda12"
Type: filesandordirs; Name: "{#RunDir}\engine-intel"
Type: filesandordirs; Name: "{#RunDir}\engine-amd"
Type: dirifempty; Name: "{#RunDir}"
Type: dirifempty; Name: "{app}"

[Code]
var
  RunTermsPage, ModelPage: TWizardPage;
  ModelBox: TNewComboBox;
  ModelSkip: TNewCheckBox;
  ModelButton: TNewButton;
  ModelAbout, ModelSpace: TNewStaticText;
  ModelDir: TEdit;
  ModelIds, ModelTexts, ModelFiles: TStringList;
  ModelDown, ModelPrep: array of Integer;
  RunAccept, RunDecline: TNewRadioButton;
  UpdateApp: String;

function OldCardEngine(): Boolean; forward;
function NewCardEngine(): Boolean; forward;
function IntelEngine(): Boolean; forward;
function AmdEngine(): Boolean; forward;

{ /UPDATE=1: started by the installed SumoServe (updates.py), silent. The person's icons and sign-in start stay as they
  are, an engine this PC already has is not fetched again, and SumoServe starts again at the end, also when the setup
  could not finish. }
function IsUpdate(): Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;

function EngineHere(Folder, Name: String): Boolean;
var
  S: AnsiString;
begin
  Folder := ExpandConstant('{#RunDir}\') + Folder;
  Result := IsUpdate and FileExists(Folder + '\sumoserve-engine.exe') and
            LoadStringFromFile(Folder + '\archive.txt', S) and (Trim(String(S)) = Name);
end;

procedure NoteEngine(Folder, Name: String);
begin
  SaveStringToFile(ExpandConstant('{#RunDir}\') + Folder + '\archive.txt', Name, False);
end;

procedure DeinitializeSetup();
var
  Code: Integer;
begin
  if IsUpdate and FileExists(UpdateApp) then
    Exec(UpdateApp, '--background', '', SW_HIDE, ewNoWait, Code);
end;

function DataDir(): String;
begin
  Result := GetEnv('SUMORUN_DATA_DIR');           { tests point the app at a scratch folder }
  if Result = '' then begin
    Result := ExpandConstant('{localappdata}\SumoServe');
    { an install under the old name keeps its folder, as the app does (paths.py) }
    if (not DirExists(Result)) and DirExists(ExpandConstant('{localappdata}\Sumo Run')) then
      Result := ExpandConstant('{localappdata}\Sumo Run');
  end;
end;

{ The file's text, its line ends made Windows' (LICENSE.md has bare LF, which a memo shows as one line) }
function ReadText(Name: String): String;
var
  S: AnsiString;
begin
  ExtractTemporaryFile(Name);
  if not LoadStringFromFile(ExpandConstant('{tmp}\' + Name), S) then
    RaiseException('missing ' + Name);
  Result := String(S);
  StringChangeEx(Result, #13#10, #10, True);
  StringChangeEx(Result, #10, #13#10, True);
end;

procedure RunTermsClick(Sender: TObject);
begin
  WizardForm.NextButton.Enabled := RunAccept.Checked;
end;

{ SumoServe's terms: a second license page, after the components, only when SumoServe is checked. It copies
  the built-in license page: the text, then accept / do not accept, Next only after accept. }
procedure CreateRunTermsPage();
var
  Lead: TNewStaticText;
  Memo: TNewMemo;
begin
  RunTermsPage := CreateCustomPage(wpSelectComponents, 'SumoServe Terms of Use',
    'SumoServe has its own terms and license. Please read them before continuing.');
  Lead := TNewStaticText.Create(RunTermsPage);
  Lead.Parent := RunTermsPage.Surface;
  Lead.Width := RunTermsPage.SurfaceWidth;
  Lead.AutoSize := False;
  Lead.WordWrap := True;
  Lead.Height := ScaleY(30);
  Lead.Caption := 'Please read the SumoServe Terms of Use and its license, the PolyForm Shield License 1.0.0. ' +
    'You must accept them to install SumoServe.';

  RunDecline := TNewRadioButton.Create(RunTermsPage);
  RunDecline.Parent := RunTermsPage.Surface;
  RunDecline.Caption := SetupMessage(msgLicenseNotAccepted);
  RunDecline.Width := RunTermsPage.SurfaceWidth;
  RunDecline.Height := ScaleY(17);
  RunDecline.Top := RunTermsPage.SurfaceHeight - RunDecline.Height;
  RunDecline.Checked := True;
  RunDecline.OnClick := @RunTermsClick;

  RunAccept := TNewRadioButton.Create(RunTermsPage);
  RunAccept.Parent := RunTermsPage.Surface;
  RunAccept.Caption := SetupMessage(msgLicenseAccepted);
  RunAccept.Width := RunTermsPage.SurfaceWidth;
  RunAccept.Height := ScaleY(17);
  RunAccept.Top := RunDecline.Top - RunAccept.Height - ScaleY(3);
  RunAccept.OnClick := @RunTermsClick;

  Memo := TNewMemo.Create(RunTermsPage);
  Memo.Parent := RunTermsPage.Surface;
  Memo.Top := Lead.Top + Lead.Height + ScaleY(6);
  Memo.Width := RunTermsPage.SurfaceWidth;
  Memo.Height := RunAccept.Top - Memo.Top - ScaleY(8);
  Memo.ReadOnly := True;
  Memo.ScrollBars := ssVertical;
  Memo.WordWrap := True;
  Memo.Text := ReadText('sumorun-terms.txt') + #13#10 + '----------------------------------------' + #13#10#13#10 +
    ReadText('sumorun-license.txt');
end;

procedure FillModels(); forward;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = RunTermsPage.ID then begin
    if WizardSilent then RunAccept.Checked := True;  { a silent install accepts the terms (line 17); its Next is clicked for it }
    WizardForm.NextButton.Enabled := RunAccept.Checked;
  end;
  if CurPageID = ModelPage.ID then
    FillModels();
end;

#ifdef SumoBrowserDir
procedure OpenServePage(Sender: TObject; const Link: string; LinkType: TSysLinkType);
var
  Code: Integer;
begin
  ShellExecAsOriginalUser('open', '{#ServeUrl}', '', '', SW_SHOWNORMAL, ewNoWait, Code);
end;

{ The (i) under the checkboxes: what SumoServe is, and its page (most install both; some want only the
  browser, for a cloud model or a local server of their own) }
procedure CreateServeInfo();
var
  Icon: TNewStaticText;
  Info: TNewLinkLabel;
  Top: Integer;
begin
  Top := WizardForm.ComponentsList.Top + WizardForm.ComponentsList.Height - ScaleY(48);
  WizardForm.ComponentsList.Height := Top - WizardForm.ComponentsList.Top - ScaleY(6);

  Icon := TNewStaticText.Create(WizardForm);
  Icon.Parent := WizardForm.SelectComponentsPage;
  Icon.Caption := #$24D8;
  Icon.Font.Name := 'Segoe UI Symbol';
  Icon.Font.Size := 12;
  Icon.Left := WizardForm.ComponentsList.Left;
  Icon.Top := Top - ScaleY(2);

  Info := TNewLinkLabel.Create(WizardForm);
  Info.Parent := WizardForm.SelectComponentsPage;
  Info.Left := Icon.Left + ScaleX(24);
  Info.Top := Top;
  Info.AutoSize := False;
  Info.Width := WizardForm.ComponentsList.Width - ScaleX(24);
  Info.Height := ScaleY(48);
  Info.Caption := 'SumoServe is a local AI runner: the assistant''s AI model runs on this PC, free and private. ' +
    'Clear this option if you plan to use a cloud AI provider or an existing local server. <a>About SumoServe</a>';
  Info.OnLinkClick := @OpenServePage;
end;

function SumoIsInstalled(): Boolean;
begin
  Result := FileExists(ExpandConstant('{#SumoExe}'));
end;

{ Sumo through its own installer, the same file its updates run, so an update always finds it. Its exit code: 0 done
  (InstallUtil::GetInstallReturnCode), 4 a newer Sumo is already installed. }
procedure InstallSumo();
var
  Prefs, NoIcon: String;
  Code: Integer;
begin
  if WizardIsTaskSelected('browsericon') then NoIcon := 'false' else NoIcon := 'true';
  Prefs := ExpandConstant('{tmp}\sumo-install.json');
  SaveStringToFile(Prefs, '{"distribution":{"do_not_launch_chrome":true,"do_not_create_desktop_shortcut":' + NoIcon + '}}', False);
  WizardForm.StatusLabel.Caption := 'Installing Sumo...';
  if not Exec(ExpandConstant('{tmp}\mini_installer.exe'), '--do-not-launch-chrome --installerdata="' + Prefs + '"', '',
      SW_HIDE, ewWaitUntilTerminated, Code) then
    Code := -1;
  Log('Sumo''s installer: exit ' + IntToStr(Code));
  if ((Code <> 0) and (Code <> 4)) or not SumoIsInstalled() then
    SuppressibleMsgBox('Sumo could not be installed (code ' + IntToStr(Code) + '). Close Sumo if it is open and run this ' +
      'setup again.', mbError, MB_OK, IDOK);
end;

#endif

{ Python's caches of the version before: a new file with the old one's size and time would run from its cache }
procedure DropCaches(Folder: String);
var
  F: TFindRec;
begin
  if not FindFirst(Folder + '\*', F) then
    exit;
  try
    repeat
      if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and (F.Name <> '.') and (F.Name <> '..') then
        if F.Name = '__pycache__' then
          DelTree(Folder + '\' + F.Name, True, True, True)
        else
          DropCaches(Folder + '\' + F.Name);
    until not FindNext(F);
  finally
    FindClose(F);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
#ifdef SumoBrowserDir
var
  Key: String;
#endif
begin
  if (CurStep = ssInstall) and WizardIsComponentSelected('run') then begin
    DropCaches(ExpandConstant('{#RunDir}\app'));
    DropCaches(ExpandConstant('{#RunDir}\server'));
    DropCaches(ExpandConstant('{#RunDir}\runtime\Lib'));
  end;
  { which engine archives this install was made from: an update fetches only another one (updates.py) }
  if (CurStep = ssPostInstall) and WizardIsComponentSelected('run') then begin
    if NewCardEngine then NoteEngine('engine', '{#Engine13Name}');
    if OldCardEngine then NoteEngine('engine-cuda12', '{#Engine12Name}');
    if IntelEngine then NoteEngine('engine-intel', '{#EngineIntelName}');
    if AmdEngine then NoteEngine('engine-amd', '{#EngineAmdName}');
  end;
#ifdef SumoBrowserDir
  if (CurStep = ssPostInstall) and WizardIsComponentSelected('browser') then
    InstallSumo();
  if CurStep = ssDone then begin
    { SumoServe's Apps entry shows SumoServe's version, not this setup's }
    Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#ProductId}_is1';
    if WizardIsComponentSelected('run') and RegKeyExists(HKCU, Key) then
      RegWriteStringValue(HKCU, Key, 'DisplayVersion', '{#ServeVersion}');
    RemoveDir(ExpandConstant('{app}'));             { only when it is empty: Sumo alone puts nothing there }
  end;
#endif
end;

{ The model page. Its list comes from the app's (models.iss); a card SumoServe's older engine, Intel's or AMD's runs gets the models that
  engine has. The sizes are tenths of a GB. }
function OldCardUsed(): Boolean; forward;

procedure AddModel(Id, Title, About, FirstFile: String; Download, Prepared: Integer; OldCard, Intel, Amd: Boolean);
begin
  if (OldCardUsed and not OldCard) or (IntelEngine and not Intel) or (AmdEngine and not Amd) then
    exit;
  ModelBox.Items.Add(Title);
  ModelIds.Add(Id);
  ModelTexts.Add(About);
  ModelFiles.Add(FirstFile);
  SetArrayLength(ModelDown, ModelIds.Count);
  SetArrayLength(ModelPrep, ModelIds.Count);
  ModelDown[ModelIds.Count - 1] := Download;
  ModelPrep[ModelIds.Count - 1] := Prepared;
end;

#include ModelsIss

{ A working SumoServe is here, or this is an update: its model stays, and the page is not shown }
function ModelIsSet(): Boolean;
var
  S: AnsiString;
begin
  Result := IsUpdate or (LoadStringFromFile(DataDir() + '\settings.json', S) and (Pos('"done": true', String(S)) > 0));
end;

{ The chosen model's number in the list; -1 for "No model now" and when the page was not shown }
function ModelAt(): Integer;
begin
  Result := ModelBox.ItemIndex;
  if Result >= ModelIds.Count then
    Result := -1;
end;

function Tenths(I: Integer): String;
begin
  Result := IntToStr(I div 10);
  if I mod 10 <> 0 then
    Result := Result + '.' + IntToStr(I mod 10);
end;

{ GB the chosen model needs in the chosen folder: its download (when it is not there yet) and its prepared copy }
function ModelNeeds(var Text: String): Integer;
var
  Down, Prep, At: Integer;
begin
  Result := 0;
  Text := '';
  At := ModelAt();
  if At < 0 then
    exit;
  Down := ModelDown[At];
  Prep := ModelPrep[At];
  if FileExists(AddBackslash(ModelDir.Text) + ModelFiles[At]) then begin
    Down := 0;
    Text := 'The model is already in this folder. ';
  end;
  Result := (Down + Prep + 9) div 10;
  Text := Text + 'Needs ' + Tenths(Down + Prep) + ' GB';
  if Down > 0 then
    Text := Text + ' (' + Tenths(Down) + ' GB download, ' + Tenths(Prep) + ' GB prepared copy)';
  Text := Text + '. ';
end;

{ Free GB on the drive of the chosen folder; -1 when it is no folder on a drive of this PC }
function ModelFree(): Integer;
var
  Free, Total: Int64;
  Drive: String;
begin
  Drive := ExtractFileDrive(ModelDir.Text);
  if (Drive <> '') and GetSpaceOnDisk64(AddBackslash(Drive), Free, Total) then
    Result := Free div 1000000000
  else
    Result := -1;
end;

procedure ModelChanged(Sender: TObject);
var
  Text: String;
  Need, Free: Integer;
begin
  if ModelAt() >= 0 then
    ModelAbout.Caption := ModelTexts[ModelAt()]
  else
    ModelAbout.Caption := 'SumoServe asks for a model when it first starts. It also downloads models later, in its settings.';
  ModelSkip.Checked := ModelAt() < 0;
  ModelDir.Enabled := not ModelSkip.Checked;
  ModelButton.Enabled := not ModelSkip.Checked;
  Need := ModelNeeds(Text);
  Free := ModelFree();
  if ModelSkip.Checked then
    ModelSpace.Caption := ''
  else if Free < 0 then
    ModelSpace.Caption := 'This folder is not on a drive of this PC.'
  else begin
    if Free < Need then
      Text := 'Not enough space. ' + Text;
    ModelSpace.Caption := Text + IntToStr(Free) + ' GB free on ' + ExtractFileDrive(ModelDir.Text) + '.';
  end;
end;

{ "Skip" is the list's last entry, where a person sees it }
procedure SkipClicked(Sender: TObject);
begin
  if ModelSkip.Checked = (ModelAt() < 0) then
    exit;
  if ModelSkip.Checked then
    ModelBox.ItemIndex := ModelBox.Items.Count - 1
  else
    ModelBox.ItemIndex := 0;
  ModelChanged(nil);
end;

procedure ModelBrowse(Sender: TObject);
var
  Folder: String;
begin
  Folder := ModelDir.Text;
  if BrowseForFolder('Select the folder for the model, then click OK.', Folder, True) then
    ModelDir.Text := Folder;
end;

function ModelLabel(Text: String; Top, Height: Integer): TNewStaticText;
begin
  Result := TNewStaticText.Create(ModelPage);
  Result.Parent := ModelPage.Surface;
  Result.Top := Top;
  Result.WordWrap := True;
  Result.AutoSize := False;
  Result.Width := ModelPage.SurfaceWidth;
  Result.Height := Height;
  Result.Caption := Text;
end;

procedure CreateModelPage();
begin
  ModelIds := TStringList.Create;
  ModelTexts := TStringList.Create;
  ModelFiles := TStringList.Create;
  ModelPage := CreateCustomPage(wpSelectTasks, 'The model', 'Which model should SumoServe run, and where should it go?');
  ModelLabel('Model:', 0, ScaleY(16));
  ModelBox := TNewComboBox.Create(ModelPage);
  ModelBox.Parent := ModelPage.Surface;
  ModelBox.Style := csDropDownList;
  ModelBox.Top := ScaleY(18);
  ModelBox.Width := ModelPage.SurfaceWidth;
  ModelBox.OnChange := @ModelChanged;
  ModelAbout := ModelLabel('', ScaleY(48), ScaleY(48));
  ModelLabel('Folder for the model (any drive):', ScaleY(104), ScaleY(16));
  ModelButton := TNewButton.Create(ModelPage);
  ModelButton.Parent := ModelPage.Surface;
  ModelButton.Caption := 'Browse...';
  ModelButton.Width := ScaleX(80);
  ModelButton.Height := ScaleY(25);
  ModelButton.Left := ModelPage.SurfaceWidth - ModelButton.Width;
  ModelButton.Top := ScaleY(121);
  ModelButton.OnClick := @ModelBrowse;
  ModelDir := TEdit.Create(ModelPage);
  ModelDir.Parent := ModelPage.Surface;
  ModelDir.Top := ScaleY(122);
  ModelDir.Width := ModelButton.Left - ScaleX(8);
  { a silent install takes it from the command line: /ModelDir= }
  ModelDir.Text := ExpandConstant('{param:ModelDir|' + GetPreviousData('ModelDir', DataDir() + '\models') + '}');
  ModelDir.OnChange := @ModelChanged;
  ModelSpace := ModelLabel('', ScaleY(152), ScaleY(32));
  ModelLabel('SumoServe downloads the model when it first starts and sets it up by itself.', ScaleY(192), ScaleY(18));
  ModelSkip := TNewCheckBox.Create(ModelPage);
  ModelSkip.Parent := ModelPage.Surface;
  ModelSkip.Top := ScaleY(218);
  ModelSkip.Width := ModelPage.SurfaceWidth;
  ModelSkip.Height := ScaleY(20);
  ModelSkip.Caption := 'Skip the model for now';
  ModelSkip.OnClick := @SkipClicked;
end;

{ The list is filled when the page is first shown: it depends on the card, and asking for that takes a moment }
procedure FillModels();
begin
  if ModelBox.Items.Count = 0 then begin
    AddModels();
    ModelBox.Items.Add('No model now: choose later in SumoServe');
    ModelBox.ItemIndex := 0;
  end;
  ModelChanged(nil);
end;

procedure InitializeWizard();
begin
#ifdef SumoBrowserDir
  CreateServeInfo();
#endif
  CreateRunTermsPage();
  CreateModelPage();
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if PageID = ModelPage.ID then
    Result := WizardSilent or ModelIsSet() or not WizardIsComponentSelected('run')
  else if PageID = RunTermsPage.ID then
    Result := not WizardIsComponentSelected('run');
#ifndef SumoBrowserDir
  if PageID = wpSelectComponents then            { SumoServe is all there is to select }
    Result := True;
#endif
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Text: String;
  Need, Free: Integer;
begin
  Result := True;
  if CurPageID = ModelPage.ID then begin
    if ModelAt() < 0 then
      exit;
    Free := ModelFree();
    Need := ModelNeeds(Text);
    if (Free < 0) or (Pos(':\', ModelDir.Text) <> 2) then begin
      MsgBox('Choose a folder on a drive of this PC, for example D:\Models.', mbError, MB_OK);
      Result := False;
    end else if Free < Need then
      Result := SuppressibleMsgBox(ExtractFileDrive(ModelDir.Text) + ' has ' + IntToStr(Free) + ' GB free and this model needs ' +
        IntToStr(Need) + ' GB. Choose a folder on another drive, or a smaller model.' + #13#10#13#10 + 'Continue anyway?',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDYES) = IDYES;
    exit;
  end;
  { a running SumoServe is closed to replace its files (PrepareToInstall): say so first }
  if (CurPageID = wpReady) and CheckForMutexes('Local\SumoServe.Host') and not WizardSilent and
     (SuppressibleMsgBox('SumoServe is running. Setup will close it to install.', mbInformation, MB_OKCANCEL, IDOK) = IDCANCEL) then begin
    Result := False;
    exit;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo,
  MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo;
#ifdef SumoBrowserDir
  Result := Result + NewLine + NewLine + MemoComponentsInfo;
#endif
  if WizardIsComponentSelected('run') then begin
    Result := Result + NewLine + NewLine + 'The model:' + NewLine + Space;
    if ModelIsSet() then
      Result := Result + 'the one SumoServe has on this PC'
    else if ModelAt() >= 0 then
      Result := Result + ModelBox.Items[ModelAt()] + NewLine + Space + 'downloaded at the first start to ' + ModelDir.Text
    else
      Result := Result + 'none now; SumoServe asks at its first start';
  end;
  if MemoTasksInfo <> '' then
    Result := Result + NewLine + NewLine + MemoTasksInfo;
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'ModelDir', ModelDir.Text);
end;

function Quote(S: String): String;
begin
  Result := '"' + S + '"';
end;

{ The engine for older cards (engine-cuda12, CUDA 12.9): installed when SumoServe runs on a GTX 10 series card or a V100 here
  (compute capability 6.0 to 7.4). Next to an RTX 20 or newer card that is so when the newer card is too small, or has less
  than 16 GB and less than the V100 (the app's own rule: hardware.card). nvidia-smi comes with the driver (System32).
  /OldCardEngine=yes installs it on any PC (tests). The CUDA 13 engine is installed unless the cards are older only
  (NewCardEngine), so the test switch adds the old engine and never takes the new one away. The Intel engine (IntelEngine) and
  the AMD one (AmdEngine) are installed when their card is here and no NVIDIA card can run SumoServe; the app picks between them. }
function CM_Get_Device_ID_List_Size(var Len: Cardinal; Filter: String; Flags: Cardinal): Cardinal;
  external 'CM_Get_Device_ID_List_SizeW@cfgmgr32.dll stdcall';
function CM_Get_Device_ID_List(Filter, Buffer: String; Len, Flags: Cardinal): Cardinal;
  external 'CM_Get_Device_ID_ListW@cfgmgr32.dll stdcall';

var
  OldCardChecked, OldCardResult, OldOnly, OldUsed, IntelUsed, AmdUsed: Boolean;

{ The cards Windows lists: a V100 is there when the driver does not run it }
function PciCards(): String;
var
  Len: Cardinal;
begin
  Result := '';
  if (CM_Get_Device_ID_List_Size(Len, 'PCI', $101) = 0) and (Len > 0) then begin
    SetLength(Result, Len);
    if CM_Get_Device_ID_List('PCI', Result, Len, $101) <> 0 then
      Result := '';
  end;
end;

{ An Intel Arc B-series card the engine has code for (hardware.ARC) }
function HasArc(Pci: String): Boolean;
begin
  Result := (Pos('VEN_8086&DEV_E20B', Pci) > 0) or (Pos('VEN_8086&DEV_E20C', Pci) > 0) or (Pos('VEN_8086&DEV_E211', Pci) > 0) or
            (Pos('VEN_8086&DEV_E212', Pci) > 0) or (Pos('VEN_8086&DEV_E221', Pci) > 0) or (Pos('VEN_8086&DEV_E222', Pci) > 0) or
            (Pos('VEN_8086&DEV_E223', Pci) > 0);
end;

{ An AMD card the engine has code for (hardware.RADEON) }
function HasRadeon(Pci: String): Boolean;
begin
  Result := (Pos('VEN_1002&DEV_73BF', Pci) > 0) or (Pos('VEN_1002&DEV_73AF', Pci) > 0) or (Pos('VEN_1002&DEV_73A5', Pci) > 0) or
            (Pos('VEN_1002&DEV_73DF', Pci) > 0) or (Pos('VEN_1002&DEV_73FF', Pci) > 0) or (Pos('VEN_1002&DEV_73EF', Pci) > 0) or
            (Pos('VEN_1002&DEV_744C', Pci) > 0) or (Pos('VEN_1002&DEV_7448', Pci) > 0) or (Pos('VEN_1002&DEV_745E', Pci) > 0) or
            (Pos('VEN_1002&DEV_747E', Pci) > 0) or (Pos('VEN_1002&DEV_7480', Pci) > 0) or (Pos('VEN_1002&DEV_7550', Pci) > 0) or
            (Pos('VEN_1002&DEV_7551', Pci) > 0) or (Pos('VEN_1002&DEV_7590', Pci) > 0);
end;

{ Lines: compute capability and memory in MB, one card each }
procedure ReadCards(Lines: TArrayOfString; Pci: String);
var
  Line, Mark: String;
  I, P, Cc, Mb, Id, NewMb, OldMb, VoltaMb: Integer;
  HasNew, HasOld, Arc, Radeon: Boolean;
begin
  Arc := HasArc(Pci);
  Radeon := HasRadeon(Pci);
  HasNew := False;
  HasOld := False;
  NewMb := 0;
  OldMb := 0;
  VoltaMb := 0;
  for I := 0 to GetArrayLength(Lines) - 1 do begin
    Line := Lines[I];
    P := Pos(',', Line);
    if P = 0 then
      P := Length(Line) + 1;
    Mb := StrToIntDef(Trim(Copy(Line, P + 1, 20)), 0);
    Line := Trim(Copy(Line, 1, P - 1));
    StringChangeEx(Line, '.', '', True);
    Cc := StrToIntDef(Line, 0);
    if Cc >= 75 then begin
      HasNew := True;
      if Mb > NewMb then NewMb := Mb;
    end else if Cc >= 60 then begin
      HasOld := True;
      if Mb > OldMb then OldMb := Mb;
      if (Cc >= 70) and (Mb > VoltaMb) then VoltaMb := Mb;
    end;
  end;
  if not HasOld then begin
    Mark := 'VEN_10DE&DEV_';
    P := Pos(Mark, Pci);
    while P > 0 do begin
      Pci := Copy(Pci, P + Length(Mark), Length(Pci));
      Id := StrToIntDef('$' + Copy(Pci, 1, 4), 0);
      if (Id >= $1B00) and (Id < $1E00) then begin
        HasOld := True;
        if Id >= $1D80 then VoltaMb := 16384;
      end;
      P := Pos(Mark, Pci);
    end;
    OldMb := VoltaMb;
  end;
  OldOnly := HasOld and not HasNew;
  OldUsed := OldOnly or (HasOld and (((NewMb < 5836) and (OldMb >= 5836)) or ((NewMb < 15872) and (VoltaMb > NewMb + 1024))));
  IntelUsed := Arc and (NewMb < 5836) and (OldMb < 5836);
  AmdUsed := Radeon and (NewMb < 5836) and (OldMb < 5836);
  if IntelUsed or AmdUsed then begin
    OldOnly := False;
    OldUsed := False;
  end;
end;

function OldCardEngine(): Boolean;
var
  Tmp: String;
  Lines: TArrayOfString;
  Code: Integer;
begin
  if not OldCardChecked then begin
    OldCardChecked := True;
    Tmp := ExpandConstant('{tmp}\sumorun-cards.txt');
    // sysnative: Setup is a 32-bit program, so sys and a shell it starts see SysWOW64, where nvidia-smi is not;
    // -f writes the answer without a shell
    if not (Exec(ExpandConstant('{sysnative}\nvidia-smi.exe'), '--query-gpu=compute_cap,memory.total --format=csv,noheader,nounits -f ' + Quote(Tmp),
            '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0) and LoadStringsFromFile(Tmp, Lines)) then
      SetArrayLength(Lines, 0);
#ifdef TestCard
    SetArrayLength(Lines, 0);      // engine_check.py: a setup that finds this card alone
    ReadCards(Lines, '{#TestCard}');
#else
    ReadCards(Lines, PciCards());
#endif
    OldCardResult := OldUsed or (CompareText(ExpandConstant('{param:OldCardEngine|no}'), 'yes') = 0);
    Log('SumoServe: older-card engine ' + IntToStr(Ord(OldCardResult)) + ' (older cards only ' + IntToStr(Ord(OldOnly)) +
        ', older card used ' + IntToStr(Ord(OldUsed)) + '), Intel engine ' + IntToStr(Ord(IntelUsed)) + ', AMD engine ' + IntToStr(Ord(AmdUsed)));
  end;
  Result := OldCardResult;
end;

function OldCardOnly(): Boolean;
begin
  OldCardEngine();
  Result := OldOnly;
end;

function OldCardUsed(): Boolean;
begin
  OldCardEngine();
  Result := OldUsed;
end;

function IntelEngine(): Boolean;
begin
  OldCardEngine();
  Result := IntelUsed;
end;

function AmdEngine(): Boolean;
begin
  OldCardEngine();
  Result := AmdUsed;
end;

function NewCardEngine(): Boolean;
begin
  Result := not OldCardOnly() and not IntelUsed and not AmdUsed;
end;

{ The engine archive beside the setup (copied with it, or no network): installed from there, the same SHA-256 check }
function EngineBeside(Name: String): Boolean;
begin
  Result := FileExists(ExpandConstant('{src}\') + Name);
end;

{ A folder on a command line: a backslash before the closing quote would take the quote with it (D:\) }
function QuoteFolder(S: String): String;
begin
  if (S <> '') and (S[Length(S)] = '\') then
    S := S + '\';
  Result := Quote(S);
end;

{ What the app is told of the model: the page's model and folder, or a silent install's /Model= and /ModelDir=, or
  /ModelFolder= (model files the person has). None: SumoServe's first start asks, the folder already set. }
function InstallChoice(Param: String): String;
var
  Folder, Model, Prepared: String;
begin
  Folder := ExpandConstant('{param:ModelFolder|}');
  Model := ExpandConstant('{param:Model|}');
  Prepared := ' ' + QuoteFolder(ExpandConstant('{param:PreparedDir|}')) + ' ';
  if ModelAt() >= 0 then
    Model := ModelIds[ModelAt()];
  if Folder <> '' then
    Result := '--install-choice folder ' + QuoteFolder(Folder) + Prepared + Quote(Model)
  else if Model <> '' then
    Result := '--install-choice download ' + QuoteFolder(ModelDir.Text) + Prepared + Quote(Model)
  else
    Result := '--install-choice ask ' + QuoteFolder(ModelDir.Text) + Prepared + '""';
end;

{ The older standalone "Sumo Run" setup (its own AppId and uninstaller, in Programs\Sumo Run): this setup replaces
  it, whatever is chosen (a Sumo installed by it would otherwise still belong to its uninstaller). Its uninstaller runs
  first, silently. Its data folder (%LOCALAPPDATA%\Sumo Run) stays: its "also delete" question answers No when
  suppressed, and SumoServe keeps using that folder (DataDir, paths.py). Its uninstaller deletes its sign-in value
  "Sumo Run"; with SumoServe chosen the value is put back, and SumoServe's first run below (--install-choice) moves it
  to SumoServe's name (autostart.migrate_legacy, the one home of that move). }
const
  OldSetupKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#OldSetupId}_is1';
  SignInKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  SignInApprovedKey = 'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run';
  OldName = 'Sumo Run';

{ An earlier install removed silently before this one, its sign-in value (Name) kept when SumoServe is chosen.
  Its data folder stays: its "also delete" question answers No when suppressed. '' = done or nothing to do. }
function RemoveEarlier(Key, Name, Title: String): String;
var
  Uninst, SignIn: String;
  Approved: AnsiString;
  HadSignIn, HadApproved: Boolean;
  Code, Waited: Integer;
begin
  Result := '';
  if not RegQueryStringValue(HKCU, Key, 'UninstallString', Uninst) then
    exit;
  HadSignIn := RegQueryStringValue(HKCU, SignInKey, Name, SignIn);
  HadApproved := RegQueryBinaryValue(HKCU, SignInApprovedKey, Name, Approved);
  Log('Removing the earlier ' + Title + ': ' + Uninst);
  if not Exec(RemoveQuotes(Uninst), '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Code := -1;
  { the uninstaller finishes in a second process: its entry goes last }
  Waited := 0;
  while RegKeyExists(HKCU, Key) and (Waited < 240) do begin
    Sleep(500);
    Waited := Waited + 1;
  end;
  if RegKeyExists(HKCU, Key) then begin
    Result := 'The earlier ' + Title + ' could not be removed (code ' + IntToStr(Code) + '). Remove "' + Title +
      '" in Windows Settings > Apps, then run this setup again. Its settings and model are kept.';
    exit;
  end;
  if HadSignIn and WizardIsComponentSelected('run') then begin
    RegWriteStringValue(HKCU, SignInKey, Name, SignIn);
    if HadApproved then
      RegWriteBinaryValue(HKCU, SignInApprovedKey, Name, Approved);
  end else
    RegDeleteValue(HKCU, SignInApprovedKey, Name);
  Log('The earlier ' + Title + ' is removed; its sign-in start ' + IntToStr(Ord(HadSignIn)));
end;

function RemoveStandaloneSumoRun(): String;
begin
  Result := RemoveEarlier(OldSetupKey, OldName, 'Sumo Run');
end;

{ Older setups put SumoServe inside a "Sumo" install (Sumo's app id) with no browser in
  it. That install is removed first; one with Sumo's browser in it is left alone. }
function RemoveSumoServeInSumo(): String;
var
  Key, Dir: String;
begin
  Result := '';
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#SumoAppId}_is1';
  if not RegQueryStringValue(HKCU, Key, 'InstallLocation', Dir) then
    exit;
  if FileExists(AddBackslash(RemoveQuotes(Dir)) + 'sumo.exe') then begin
    Log('Sumo with its browser is installed in ' + Dir + ': left as it is');
    exit;
  end;
  Result := RemoveEarlier(Key, 'SumoServe', 'Sumo');
end;

{ An update while SumoServe runs: stop it first, so its files can be replaced }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Exe: String;
begin
  Result := RemoveStandaloneSumoRun();
  if Result <> '' then
    exit;
  Result := RemoveSumoServeInSumo();
  if Result <> '' then
    exit;
  Exe := ExpandConstant('{#RunDir}\SumoServe.exe');
  UpdateApp := Exe;
  if FileExists(Exe) then
    Exec(Exe, '--stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
  { an install under the old name, in its old folder }
  Exe := ExpandConstant('{app}\SumoRun\Sumo Run.exe');
  if FileExists(Exe) then
    Exec(Exe, '--stop', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

{ The model and the prepared copy are large: removing them is the person's choice }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  D: String;
begin
  if CurUninstallStep = usPostUninstall then begin
    D := DataDir();
    if DirExists(D) and (SuppressibleMsgBox('Also delete SumoServe''s folder ' + D + '?' + #13#10#13#10 +
        'It holds the settings and logs, and the model and its prepared copy when they were kept there. ' +
        'Model files in a folder of your own are never deleted.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES) then
      DelTree(D, True, True, True);
  end;
end;

#ifdef SavePreprocessed
// tests (product_check.py): the script as compiled, to read its product lines (a Pascal comment: [Code] is last)
#expr SaveToFile(SavePreprocessed)
#endif
