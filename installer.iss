[Setup]
AppName=Limpieza
AppVersion=1.0
AppPublisher=Tu Nombre
DefaultDirName={localappdata}\Limpieza
DefaultGroupName=Limpieza
OutputDir=dist
OutputBaseFilename=Limpieza_Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern
; UninstallDisplayIcon={app}\Limpieza.exe
; SetupIconFile=assets\icon.ico

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
; Ejecutable unico generado por PyInstaller (onefile)
Source: "dist\Limpieza.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Limpieza";       Filename: "{app}\Limpieza.exe"
Name: "{group}\Desinstalar";    Filename: "{uninstallexe}"
Name: "{userdesktop}\Limpieza"; Filename: "{app}\Limpieza.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Limpieza.exe"; Description: "Abrir Limpieza"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Eliminar archivos generados por la app al desinstalar
Type: files;     Name: "{app}\download_manager.db"
Type: filesandordirs; Name: "{app}\config"
Type: filesandordirs; Name: "{app}\ai"
