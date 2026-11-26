; Installateur USB AirPrint (Inno Setup 6)
; Compilé par build.ps1 : ISCC /DAppVersion=x.y.z installer\usb-airprint.iss

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "USB AirPrint"
#define AppExe "USB-AirPrint.exe"
#define FwRules "'AirPrint IPP','AirPrint mDNS','USB AirPrint'"

[Setup]
AppId={{6F1D3C2A-8B4E-4F7A-9C11-5A2E7D3B9F40}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=starlyner-boop
AppPublisherURL=https://github.com/starlyner-boop/usb-airprint
AppSupportURL=https://github.com/starlyner-boop/usb-airprint/issues
#ifdef Capture
DefaultDirName=C:\Program Files\{#AppName}
#else
DefaultDirName={autopf}\{#AppName}
#endif
DefaultGroupName={#AppName}
DisableDirPage=no
DisableProgramGroupPage=yes
#ifdef Capture
; Variante utilisée uniquement pour les captures d'écran / tests (pas d'élévation)
PrivilegesRequired=lowest
#else
PrivilegesRequired=admin
#endif
AppMutex=USB-AirPrint-Instance
CloseApplications=yes
OutputDir=..\dist
OutputBaseFilename=USB-AirPrint-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.GroupOptions=Options :
en.GroupOptions=Options:
fr.TaskFirewall=Autoriser l'impression à travers le pare-feu Windows (réseaux privés : TCP 631, UDP 5353)
en.TaskFirewall=Allow printing through Windows Firewall (private networks: TCP 631, UDP 5353)
fr.TaskAutostart=Lancer {#AppName} au démarrage de Windows (caché dans la zone de notification)
en.TaskAutostart=Start {#AppName} with Windows (hidden in the notification area)
fr.StatusFirewall=Configuration du pare-feu Windows...
en.StatusFirewall=Configuring Windows Firewall...
fr.LaunchApp=Lancer {#AppName}
en.LaunchApp=Launch {#AppName}

[Tasks]
Name: "firewall"; Description: "{cm:TaskFirewall}"; GroupDescription: "{cm:GroupOptions}"
Name: "autostart"; Description: "{cm:TaskAutostart}"; GroupDescription: "{cm:GroupOptions}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\USB-AirPrint\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Même valeur que la case « Lancer au démarrage de Windows » du logiciel
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "USB-AirPrint"; ValueData: """{app}\{#AppExe}"" --minimise"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
; Règles de pare-feu : les deux ports demandés + une règle pour le programme
; (évite la fenêtre « Autoriser l'accès » de Windows Defender au premier lancement).
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; \
  Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Remove-NetFirewallRule -DisplayName {#FwRules} -ErrorAction SilentlyContinue; New-NetFirewallRule -DisplayName 'AirPrint IPP' -Direction Inbound -Protocol TCP -LocalPort 631 -Action Allow -Profile Private; New-NetFirewallRule -DisplayName 'AirPrint mDNS' -Direction Inbound -Protocol UDP -LocalPort 5353 -Action Allow -Profile Private; New-NetFirewallRule -DisplayName 'USB AirPrint' -Direction Inbound -Program '{app}\{#AppExe}' -Action Allow -Profile Private"""; \
  Flags: runhidden waituntilterminated; Tasks: firewall; StatusMsg: "{cm:StatusFirewall}"
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "StopApp"
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; \
  Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Remove-NetFirewallRule -DisplayName {#FwRules} -ErrorAction SilentlyContinue"""; \
  Flags: runhidden waituntilterminated; RunOnceId: "RemoveFirewall"
