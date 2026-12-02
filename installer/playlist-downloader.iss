; Installeur Playlist Downloader (Inno Setup 6.3+), compilé par la CI : .github/workflows/build-installer.yml
;
; Ce que fait l'assistant :
;   1. copie l'appli et SmartFileRenamer ;
;   2. si aucun Python 3.10-3.13 (avec Tk) n'est installé : télécharge Python (vérifié par SHA-256)
;      et l'installe en privé dans le dossier de l'appli (sans droits admin, désinstallable) ;
;   3. crée l'environnement (.venv) et télécharge yt-dlp, ffmpeg, etc. (pip) ;
;   4. crée les raccourcis.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef PythonVersion
  #define PythonVersion "3.12.10"
#endif
#ifndef PythonSha256
  #error PythonSha256 est requis (/DPythonSha256=...)
#endif
#define PythonUrl "https://www.python.org/ftp/python/" + PythonVersion + "/python-" + PythonVersion + "-amd64.exe"

[Setup]
AppId={{B7E2C6A4-5D1F-4C8E-9A53-2F6D8E1A7C40}
AppName=Playlist Downloader
AppVersion={#AppVersion}
AppPublisher=casualravers
AppPublisherURL=https://github.com/casualravers/playlist-downloader
DefaultDirName={autopf}\Playlist Downloader
DisableProgramGroupPage=yes
; Installation par utilisateur uniquement : l'appli écrit sa config et son environnement dans son dossier.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=PlaylistDownloader-Setup-{#AppVersion}
SetupIconFile=app.ico
UninstallDisplayIcon={app}\app.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\app.py"; DestDir: "{app}"
Source: "..\requirements.txt"; DestDir: "{app}"
Source: "..\start.bat"; DestDir: "{app}"
Source: "..\retag.bat"; DestDir: "{app}"
Source: "..\README.md"; DestDir: "{app}"
Source: "..\pldl\*.py"; DestDir: "{app}\pldl"
Source: "..\smartFileRenamer\*"; DestDir: "{app}\smartFileRenamer"; Flags: recursesubdirs
Source: "install-deps.bat"; DestDir: "{app}"
Source: "app.ico"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\Playlist Downloader"; Filename: "{app}\start.bat"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"; Flags: runminimized
Name: "{autodesktop}\Playlist Downloader"; Filename: "{app}\start.bat"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"; Flags: runminimized; Tasks: desktopicon

[Run]
Filename: "{app}\start.bat"; Description: "{cm:LaunchProgram,Playlist Downloader}"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent shellexec runminimized

[UninstallRun]
; Retire proprement le Python installé en privé (entrée « Applications installées » comprise)
Filename: "{app}\python-setup\python-installer.exe"; Parameters: "/quiet /uninstall"; RunOnceId: "UninstallPrivatePython"; Check: PrivatePythonInstalled

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[CustomMessages]
french.DownloadingPython=Téléchargement de Python {#PythonVersion}…
english.DownloadingPython=Downloading Python {#PythonVersion}…
french.InstallingPython=Installation de Python…
english.InstallingPython=Installing Python…
french.InstallingDeps=Téléchargement et installation des composants (yt-dlp, ffmpeg, renommeur…). Cela peut prendre quelques minutes…
english.InstallingDeps=Downloading and installing components (yt-dlp, ffmpeg, renamer…). This may take a few minutes…
french.DownloadFailed=Impossible de télécharger Python : %1%nVérifie ta connexion internet puis relance l'installation.
english.DownloadFailed=Could not download Python: %1%nCheck your internet connection and run the installer again.
french.PythonFailed=L'installation de Python a échoué (code %1). Relance l'installation.
english.PythonFailed=Python installation failed (code %1). Run the installer again.
french.DepsFailed=L'installation des composants a échoué (détails dans %1).%nVérifie ta connexion internet puis lance « start.bat » pour réessayer.
english.DepsFailed=Component installation failed (details in %1).%nCheck your internet connection then run "start.bat" to retry.

[Code]
var
  DownloadPage: TDownloadWizardPage;
  PythonExe: String;
  PrivatePython: Boolean;

function PrivatePythonInstalled: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\python-setup\python-installer.exe'));
end;

function TryRegistryPython(Root: Integer; Version: String; var Exe: String): Boolean;
var
  S: String;
begin
  // Python utilisable = présent dans le registre, avec Tcl/Tk (indispensable à l'interface)
  Result := RegQueryStringValue(Root, 'Software\Python\PythonCore\' + Version + '\InstallPath', 'ExecutablePath', S)
            and FileExists(S) and DirExists(ExtractFilePath(S) + 'tcl');
  if Result then
    Exe := S;
end;

function FindSystemPython: String;
var
  Versions: array of String;
  I: Integer;
begin
  Result := '';
  SetArrayLength(Versions, 4);
  Versions[0] := '3.13';
  Versions[1] := '3.12';
  Versions[2] := '3.11';
  Versions[3] := '3.10';
  for I := 0 to GetArrayLength(Versions) - 1 do
  begin
    if TryRegistryPython(HKCU, Versions[I], Result) then Exit;
    if TryRegistryPython(HKLM, Versions[I], Result) then Exit;
  end;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage(SetupMessage(msgWizardPreparing), CustomMessage('DownloadingPython'), nil);
end;

// Exécuté après « Prêt à installer » (aussi en mode silencieux) : télécharge Python si besoin
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  // /ForcePrivatePython=1 : ignore le Python du système (utilisé par le test de la CI)
  if ExpandConstant('{param:ForcePrivatePython|0}') = '1' then
    PythonExe := ''
  else
    PythonExe := FindSystemPython;
  PrivatePython := PythonExe = '';
  if PrivatePython then
  begin
    PythonExe := ExpandConstant('{app}\python\python.exe');
    if not FileExists(PythonExe) then
    begin
      DownloadPage.Clear;
      DownloadPage.Add('{#PythonUrl}', 'python-installer.exe', '{#PythonSha256}');
      DownloadPage.Show;
      try
        try
          DownloadPage.Download;
        except
          Result := FmtMessage(CustomMessage('DownloadFailed'), [GetExceptionMessage]);
        end;
      finally
        DownloadPage.Hide;
      end;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  Setup, LogFile: String;
begin
  if CurStep <> ssPostInstall then Exit;
  WizardForm.ProgressGauge.Style := npbstMarquee;
  try
    if PrivatePython and not FileExists(PythonExe) then
    begin
      WizardForm.StatusLabel.Caption := CustomMessage('InstallingPython');
      Setup := ExpandConstant('{app}\python-setup\python-installer.exe');
      ForceDirectories(ExtractFilePath(Setup));
      FileCopy(ExpandConstant('{tmp}\python-installer.exe'), Setup, False);
      if not Exec(Setup, '/quiet InstallAllUsers=0 TargetDir="' + ExpandConstant('{app}\python') +
                  '" Include_launcher=0 Include_test=0 Include_doc=0 Shortcuts=0 PrependPath=0 AssociateFiles=0',
                  '', SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
      begin
        MsgBox(FmtMessage(CustomMessage('PythonFailed'), [IntToStr(ResultCode)]), mbError, MB_OK);
        Exit;
      end;
    end;

    WizardForm.StatusLabel.Caption := CustomMessage('InstallingDeps');
    LogFile := ExpandConstant('{app}\install.log');
    if not Exec(ExpandConstant('{cmd}'),
                '/C ""' + ExpandConstant('{app}\install-deps.bat') + '" "' + PythonExe + '" > "' + LogFile + '" 2>&1"',
                ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
      MsgBox(FmtMessage(CustomMessage('DepsFailed'), [LogFile]), mbError, MB_OK);
  finally
    WizardForm.ProgressGauge.Style := npbstNormal;
  end;
end;
