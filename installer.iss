; Inno Setup 6 — tạo Setup_ClipForge_9x16.exe từ dist\ClipForge916 (PyInstaller onedir)
#define AppName "ClipForge 9:16"
#define AppShort "ClipForge 9x16"
#define AppVersion "1.2.1"
#define AppExe "ClipForge916.exe"

[Setup]
AppId={{7C1F3A52-9B6E-4E1D-A1C4-916916916916}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=ClipForge
DefaultDirName={autopf}\ClipForge916
DefaultGroupName={#AppShort}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=Setup_ClipForge_9x16
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
english.DesktopIcon=Tạo biểu tượng ngoài Desktop
english.ExtraIcons=Biểu tượng bổ sung:
english.LaunchApp=Mở ClipForge 9:16 ngay

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; GroupDescription: "{cm:ExtraIcons}"

[Files]
Source: "dist\ClipForge916\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppShort}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppShort}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

; Dữ liệu người dùng (%LOCALAPPDATA%\ClipForge916: cài đặt, cache SQLite, file tạm) được giữ lại khi gỡ cài đặt.
