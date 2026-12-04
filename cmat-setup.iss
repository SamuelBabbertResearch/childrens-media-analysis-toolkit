; cmat-setup.iss - Inno Setup 6 script for the CMAT Windows installer.
;
; Produces CMAT-Setup-v<VERSION>.exe, a per-user installer for the PyInstaller
; one-folder build described in build.spec. It is driven by build_installer.py,
; which passes every path and the version in as defines; the #ifndef fallbacks
; below exist only so the script can also be compiled by hand from a tree that
; has already been built.
;
;   ISCC.exe /DRepoRoot=. /DVersion=1.3.2 ^
;            /DSourceDir=dist\release_v1.3.2\CMAT ^
;            /DOutputDir=dist\release_v1.3.2 cmat-setup.iss
;
; WHY PER-USER, AND WHY THAT IS NOT A COMPROMISE
; ----------------------------------------------
; PrivilegesRequired=lowest puts the app under %LOCALAPPDATA%\Programs\CMAT and
; never prompts for elevation. The reason is not politeness towards UAC: CMAT
; has no per-user data directory. analyzer/prefs.py writes user_prefs.json
; beside the executable, analyzer/validation.py:84 creates validation/ there and
; every hand-coded CSV lands in it, and analyzer/recipes.py, constructs.py and
; pipeline_graph.py all fall back to the same directory when no library root is
; chosen. A machine-wide install under Program Files would make all of that
; fail, and prefs.py:57-61 swallows the failure with `except Exception: pass`,
; so it would fail quietly. A writable install directory is a functional
; requirement of this application as written, not a packaging preference.
;
; WHY config.json GETS TWO COPIES
; -------------------------------
; analyzer/config_loader.py:43-51 chooses its base directory by asking whether
; config.json exists NEXT TO THE EXE; if it does not, it falls back to
; sys._MEIPASS, which is _internal. So the presence of that one file decides
; where every user-written artefact goes. Historically the build.spec datas
; entry put config.json in _internal and a manual `Copy-Item` in the release
; notes moved it beside the exe; the layout contract was never verified.
;
; The installer therefore owns it, in two parts:
;   config.json         installed only if absent - a researcher's edited
;                       weights, presets and normalization ranges survive an
;                       upgrade, because those numbers are part of their study
;   config.factory.json always overwritten - the defaults this release shipped
;                       with, so a later release's changed defaults are still
;                       readable and diffable instead of being lost
; installer_check.py asserts the first landed beside CMAT.exe.
;
; WHY THERE IS NO [UninstallDelete] SECTION
; -----------------------------------------
; Everything CMAT writes at runtime that a person could not reproduce - hand
; coding CSVs, saved recipes, pipelines, constructs, tuned weights, prefs -
; lives under {app} and is NOT owned by the installer, so uninstalling leaves it
; alone by construction. The [Code] section says where those files are instead
; of deleting them. Never add `Type: filesandordirs; Name: "{app}"` here: it
; would let an uninstall destroy research data. The same hazard, for build
; output, is recorded in docs/project/LEARNINGS.md - "A PyInstaller rebuild
; deletes the study package it is deployed beside".

#ifndef RepoRoot
  #define RepoRoot "."
#endif
#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef NumericVersion
  #define NumericVersion Version
#endif
#ifndef SourceDir
  #define SourceDir "dist\release_v" + Version + "\CMAT"
#endif
#ifndef OutputDir
  #define OutputDir "dist\release_v" + Version
#endif

[Setup]
; A stable AppId is the upgrade path: Inno matches an existing install on it,
; not on the display name. Changing it orphans the previous entry in Programs
; and Features. It is permanent for as long as CMAT ships an installer.
AppId={{E93B06D0-4BA4-4532-A503-8D10BB256314}
AppName=Children's Media Analysis Toolkit
AppVersion={#Version}
AppVerName=Children's Media Analysis Toolkit {#Version}
AppPublisher=Samuel Babbert
AppPublisherURL=https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit
AppSupportURL=https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/issues
AppUpdatesURL=https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/releases
DefaultGroupName=Children's Media Analysis Toolkit
DefaultDirName={autopf}\CMAT
DisableProgramGroupPage=yes
DisableWelcomePage=no
; Windows-native wizard, deliberately unstyled: CLAUDE.md -4 - take the
; platform's controls, not the product's surfaces. ("modern" is Inno's native
; Windows-styled wizard; "classic" is the older Win95-era look.)
WizardStyle=modern
; Per-user install, no elevation, ever. See the header note.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; PySide6 6.8 requires Windows 10 or later.
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=CMAT-Setup-v{#Version}
#ifdef IconFile
  SetupIconFile={#IconFile}
#endif
UninstallDisplayIcon={app}\CMAT.exe
UninstallDisplayName=Children's Media Analysis Toolkit {#Version}
; A log makes an install reproducible after the fact, which is the whole point
; of this project. Inno writes it to %TEMP% unless /LOG says otherwise;
; build_installer.py passes /LOG so it lands beside the release record.
SetupLogging=yes
; Restart Manager finds a running CMAT.exe and offers to close it. Without
; this, a copy that fails half-way leaves a new _internal beside a stale
; executable - the failure recorded in study_runner/README.md.
CloseApplications=yes
RestartApplications=no
; ~1 GB of bundle compresses to roughly 400 MB. lzma2/ultra64 is slow and worth
; it for an archive researchers fetch over a lab connection.
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
DiskSpanning=no
VersionInfoVersion={#NumericVersion}
VersionInfoProductVersion={#NumericVersion}
VersionInfoProductName=Children's Media Analysis Toolkit
VersionInfoCompany=Samuel Babbert
VersionInfoDescription=CMAT Windows installer
VersionInfoCopyright=Copyright (C) 2026 Samuel Babbert. MIT licensed.

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
; Inno setup-file sections have no line continuation - every entry is one
; physical line. Only ISPP directives may be split.
;
; The bundle. CMAT.exe and _internal are one artefact and must stay together -
; README's ZIP instructions say so, and release_check.py:38-41 fails the
; package if VLC is found loaded from anywhere else.
Source: "{#SourceDir}\CMAT.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
; The two config copies. onlyifdoesntexist is evaluated per entry, so an upgrade
; refreshes the factory reference and leaves the researcher's file untouched.
Source: "{#SourceDir}\config.json"; DestDir: "{app}"; DestName: "config.json"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "{#SourceDir}\config.json"; DestDir: "{app}"; DestName: "config.factory.json"; Flags: ignoreversion
; Build provenance for exactly this bundle, so a researcher can tell which
; commit and which libraries produced their numbers (CONTRIBUTING.md: "Check
; BUILD_INFO.json when comparing packaged builds").
Source: "{#SourceDir}\BUILD_INFO.json"; DestDir: "{app}"; Flags: ignoreversion
; Licence and the bundled-component notices. CMAT is MIT; FFmpeg (GPL), VLC
; (LGPLv3) and Qt (LGPLv3) ship inside _internal and carry obligations a
; researcher should be able to read without opening the archive.
Source: "{#SourceDir}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
#ifdef NoticesFile
Source: "{#SourceDir}\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
#endif

[Icons]
Name: "{autoprograms}\CMAT"; Filename: "{app}\CMAT.exe"; WorkingDir: "{app}"; Comment: "Children's Media Analysis Toolkit {#Version}"
; The weights are part of the study. Reaching them should not require knowing
; that config.json sits next to the executable.
Name: "{autoprograms}\Edit CMAT measurement weights"; Filename: "{win}\explorer.exe"; Parameters: """{app}"""; WorkingDir: "{app}"; Comment: "Open the folder holding config.json - the weights, ranges and presets CMAT measures with"
Name: "{autodesktop}\CMAT"; Filename: "{app}\CMAT.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\CMAT.exe"; Description: "Launch CMAT"; Flags: nowait postinstall skipifsilent

[Code]
// This callback runs for silent installs too; a folder-page check alone does not.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Target: String;
begin
  Result := '';
  Target := ExpandConstant('{app}');
  if DirExists(Target + '\participant_data') or
     DirExists(Target + '\study') or
     FileExists(Target + '\CMAT Study Runner.exe') then
    Result := 'This folder holds a Study Runner deployment. Choose another folder.';
end;

// Guard against the one installation mistake that would destroy work rather
// than fail loudly: installing on top of a Study Runner deployment, which holds
// frozen clips and participant responses. build_installer.py refuses to stage
// there for the same reason. Checking on the folder page - rather than after
// the install starts - means returning False simply keeps the person there,
// with the offending path still in the box so they can change it.
function NextButtonClick(CurPageID: Integer): Boolean;
var
  Target: String;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    Target := ExpandConstant('{app}');
    if (DirExists(Target + '\participant_data') or
        DirExists(Target + '\study') or
        FileExists(Target + '\CMAT Study Runner.exe')) then
    begin
      MsgBox('That folder already holds a Study Runner deployment with study ' +
             'clips or participant responses.' #13#10 #13#10 +
             'CMAT must not be installed on top of it. Choose a different ' +
             'folder - the Study Runner is a separate product with its own ' +
             'installer.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // config.json is marked uninsneveruninstall precisely because on a FIRST
  // install the installer itself creates that file, and Inno's uninstaller
  // deletes what it laid down. Everything else here was never owned.
  // Uninstall removes only what it installed. Everything the researcher made
  // stays, and is pointed at rather than quietly discarded.
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    MsgBox('CMAT has been removed.' #13#10 #13#10 +
           'Your settings and coding work were kept in:' #13#10 +
           ExpandConstant('{app}') + #13#10 + #13#10 +
           'config.json        measurement weights, ranges and presets' #13#10 +
           'user_prefs.json    last opened folder and startup choices' #13#10 +
           'validation\        hand-coded CSVs and detector comparisons' #13#10 +
           'recipes\ constructs\ pipelines\   saved when no library was open' #13#10 #13#10 +
           'Delete them by hand for a clean machine, or keep them: a later ' +
           'install picks them up where they are.',
           mbInformation, MB_OK);
end;
