; Inno Setup script for the Windows installer. packaging/build.py runs it and sets
; Version, App (folder with the program), Output (folder for the installer) and Icon.
; It installs for the current user only, so no administrator password is needed.

[Setup]
AppId={{6B0E4C1A-52C7-4C0B-9E0B-6E1B0C7F2D35}
AppName=BEAT
AppVersion={#Version}
AppPublisher=Adipol Phosrisom
AppPublisherURL=https://github.com/adipol-ph/beat
DefaultDirName={autopf}\BEAT
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#Output}
OutputBaseFilename=BEAT-{#Version}-setup
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\BEAT.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; files of an older version that the new one does not have
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#App}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\BEAT"; Filename: "{app}\BEAT.exe"
Name: "{autodesktop}\BEAT"; Filename: "{app}\BEAT.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BEAT.exe"; Description: "{cm:LaunchProgram,BEAT}"; Flags: nowait postinstall skipifsilent
