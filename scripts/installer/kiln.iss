; Kiln installer (Inno Setup 6). Built by scripts\installer.ps1, which passes the defines below; do not compile by hand.
; Installs for the current user only (no administrator rights) into %LOCALAPPDATA%\Programs\Kiln. Kiln keeps its data
; outside the program folder (%LOCALAPPDATA%\Kiln), and uninstalling never removes it.
;   AppVersion  the VERSION file of the commit      Staging   folder holding the files to install
;   Commit      12-character commit id              OutDir    where Setup is written
;   Sign        defined when a certificate was given: Setup and the uninstaller are then signed (SignTool "kilnsign")

#ifndef AppVersion
  #error AppVersion is not defined. Build with scripts\installer.ps1.
#endif

[Setup]
AppId={{E6902450-D6AB-43EE-82DB-927F874F498A}
AppName=Kiln
AppVersion={#AppVersion}
AppVerName=Kiln {#AppVersion} (pre-alpha)
AppPublisher=Kiln (working name)
AppComments=Local pre-alpha, commit {#Commit}
DefaultDirName={localappdata}\Programs\Kiln
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutDir}
OutputBaseFilename=Kiln-Setup-{#AppVersion}-{#Commit}
SetupIconFile={#Staging}\assets\brand\app-icons\kiln-app-icon.ico
UninstallDisplayIcon={app}\assets\brand\app-icons\kiln-app-icon.ico
UninstallDisplayName=Kiln {#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
; "Start Kiln now" runs the first setup as a child of Setup, and children inherit RedirectionGuard, which blocks folder
; links made without administrator rights. uv makes one for Python (.tools\python\cpython-3.13-...), so with the guard
; on the first start fails with "untrusted mount point" (os error 448). The guard protects elevated installers; this one
; never asks for administrator rights.
RedirectionGuard=no
#ifdef Sign
SignTool=kilnsign $f
SignedUninstaller=yes
#endif

[Messages]
WelcomeLabel2=This installs Kiln {#AppVersion}, a local pre-alpha, for your Windows account only.%n%nOn first start Kiln downloads its pinned tools (Node.js, Python, Godot and their packages, about 1.2 GB) into its program folder. Your projects and saves are kept in your AppData\Local\Kiln folder and are not removed when Kiln is uninstalled.

[Files]
Source: "{#Staging}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{userprograms}\Kiln\Start Kiln"; Filename: "{app}\Start Kiln.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\assets\brand\app-icons\kiln-app-icon.ico"
Name: "{userprograms}\Kiln\Stop Kiln"; Filename: "{app}\Stop Kiln.cmd"; WorkingDir: "{app}"
Name: "{userprograms}\Kiln\Kiln Diagnostics"; Filename: "{app}\Kiln Diagnostics.cmd"; WorkingDir: "{app}"
Name: "{userprograms}\Kiln\Uninstall Kiln"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\Start Kiln.cmd"; WorkingDir: "{app}"; Description: "Start Kiln now (the first start downloads its tools)"; Flags: postinstall shellexec skipifsilent unchecked

[UninstallRun]
; Stops only the processes Kiln started (scripts\stop.ps1 checks each recorded process id and start time).
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\stop.ps1"""; WorkingDir: "{app}"; Flags: runhidden waituntilterminated; RunOnceId: "StopKiln"

[UninstallDelete]
; What the first start downloaded or built inside the program folder. The data folder is elsewhere and is kept.
Type: filesandordirs; Name: "{app}\.tools"
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\apps\platform-web\node_modules"
Type: filesandordirs; Name: "{app}\apps\platform-web\.next"
Type: filesandordirs; Name: "{app}\apps\game-runtime\.godot"
Type: filesandordirs; Name: "{app}\engine\quanta_engine\__pycache__"
Type: filesandordirs; Name: "{app}\services\platform-api\quanta_api\__pycache__"
Type: filesandordirs; Name: "{app}\scripts\__pycache__"
Type: files; Name: "{app}\apps\platform-web\tsconfig.tsbuildinfo"
