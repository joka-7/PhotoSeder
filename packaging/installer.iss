; Windows installer (Inno Setup 6).  iscc /DAppVersion=1.2.3 packaging\installer.iss
; Installs for the current user only, so it needs no administrator rights.

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif

[Setup]
AppId={{B2A7C4E1-6D3F-4A58-9E21-7C1D5F0A8B34}
AppName=PhotoSeder
AppVersion={#AppVersion}
AppPublisher=PhotoSeder
DefaultDirName={localappdata}\Programs\PhotoSeder
DefaultGroupName=PhotoSeder
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=PhotoSeder-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
SetupIconFile=photoseder.ico
UninstallDisplayIcon={app}\PhotoSeder.exe
UninstallDisplayName=PhotoSeder
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\PhotoSeder\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\PhotoSeder"; Filename: "{app}\PhotoSeder.exe"
Name: "{userdesktop}\PhotoSeder"; Filename: "{app}\PhotoSeder.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PhotoSeder.exe"; Description: "Start PhotoSeder now"; Flags: nowait postinstall skipifsilent
