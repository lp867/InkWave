; Setup für InkWave (Inno Setup 6). Nicht von Hand übersetzen – build.py ruft ISCC mit diesen Werten auf:
;   /DVersion=2.4  /DStage=build\stage  /DStarter=build\InkWave.exe  /DIcon=build\inkwave.ico  /DDist=dist
;
; Installiert ohne Admin-Rechte nach %LOCALAPPDATA%\Programs\InkWave: Starter + python\ + app\ (= der
; portable Ordner) und die Datei «installiert». Daran erkennt der Starter, dass die Daten nicht in den
; Programmordner gehören: Modelle und Einstellungen -> %LOCALAPPDATA%\InkWave, Texte -> Dokumente\InkWave.

#ifndef Version
  #error "Version fehlt – bitte mit «python build.py» bauen."
#endif

[Setup]
; AppId nie ändern: daran erkennt Windows ein Update derselben App.
AppId={{B74E188A-357D-4CF7-815E-9D7B53ACE3A5}
AppName=InkWave
AppVersion={#Version}
AppVerName=InkWave {#Version}
AppPublisher=Elias
DefaultDirName={autopf}\InkWave
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Dist}
OutputBaseFilename=InkWave-{#Version}-Setup
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\InkWave.exe
UninstallDisplayName=InkWave
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Läuft InkWave gerade, bietet das Setup an, es zu schliessen (sonst sind Dateien gesperrt).
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktop"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Bei einem Update alte Pakete ganz entfernen, damit keine veralteten Dateien liegen bleiben.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "{#Starter}"; DestDir: "{app}"; Flags: ignoreversion
Source: "installiert"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\InkWave"; Filename: "{app}\InkWave.exe"
Name: "{autodesktop}\InkWave"; Filename: "{app}\InkWave.exe"; Tasks: desktop
; Rechtsklick auf Dateien -> «Senden an» -> InkWave: übergibt alle markierten Dateien in einem Aufruf.
Name: "{usersendto}\InkWave"; Filename: "{app}\InkWave.exe"

[Run]
Filename: "{app}\InkWave.exe"; Description: "{cm:LaunchProgram,InkWave}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Was zur Laufzeit dazukommt (z. B. __pycache__), damit der Programmordner ganz verschwindet.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Code]
procedure OrdnerLoeschen(Basis, Muster: String);
var
  F: TFindRec;
begin
  if FindFirst(Basis + '\' + Muster, F) then
  try
    repeat
      if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
        DelTree(Basis + '\' + F.Name, True, True, True);
    until not FindNext(F);
  finally
    FindClose(F);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Daten, Cache: String;
begin
  { Nur auf Nachfrage und nie still: Modelle sind gross, aber mühsam neu zu laden. Texte bleiben immer. }
  if (CurUninstallStep <> usPostUninstall) or UninstallSilent then
    Exit;
  Daten := ExpandConstant('{localappdata}\InkWave');
  Cache := ExpandConstant('{%USERPROFILE}') + '\.cache\huggingface\hub';
  if MsgBox('Auch Modelle, Einstellungen und GPU-Paket von InkWave löschen?' + #13#10#13#10 +
            Daten + #13#10 + 'und die heruntergeladenen Whisper-Modelle in' + #13#10 + Cache + #13#10#13#10 +
            'Deine Texte in Dokumente\InkWave bleiben.',
            mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
  begin
    DelTree(Daten, True, True, True);
    OrdnerLoeschen(Cache, 'models--Systran--faster-*');
    OrdnerLoeschen(Cache, 'models--mobiuslabsgmbh--faster-*');
  end;
end;
