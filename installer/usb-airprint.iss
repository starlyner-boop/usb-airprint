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
; Langue de Windows détectée automatiquement ; la liste n'apparaît que si elle n'est pas traduite
LanguageDetectionMethod=uilanguage
ShowLanguageDialog=auto

[Languages]
; L'anglais est en premier : c'est la langue proposée quand celle de Windows n'est pas traduite.
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "zh"; MessagesFile: "ChineseSimplified.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"

[CustomMessages]
en.GroupOptions=Options:
en.TaskFirewall=Allow printing through Windows Firewall (private networks: TCP 631, UDP 5353)
en.TaskAutostart=Start {#AppName} with Windows (hidden in the notification area)
en.StatusFirewall=Configuring Windows Firewall...
en.LaunchApp=Launch {#AppName}

fr.GroupOptions=Options :
fr.TaskFirewall=Autoriser l'impression à travers le pare-feu Windows (réseaux privés : TCP 631, UDP 5353)
fr.TaskAutostart=Lancer {#AppName} au démarrage de Windows (caché dans la zone de notification)
fr.StatusFirewall=Configuration du pare-feu Windows...
fr.LaunchApp=Lancer {#AppName}

de.GroupOptions=Optionen:
de.TaskFirewall=Drucken durch die Windows-Firewall zulassen (private Netzwerke: TCP 631, UDP 5353)
de.TaskAutostart={#AppName} mit Windows starten (ausgeblendet im Infobereich)
de.StatusFirewall=Windows-Firewall wird konfiguriert...
de.LaunchApp={#AppName} starten

es.GroupOptions=Opciones:
es.TaskFirewall=Permitir la impresión a través del Firewall de Windows (redes privadas: TCP 631, UDP 5353)
es.TaskAutostart=Iniciar {#AppName} con Windows (oculto en el área de notificación)
es.StatusFirewall=Configurando el Firewall de Windows...
es.LaunchApp=Iniciar {#AppName}

it.GroupOptions=Opzioni:
it.TaskFirewall=Consenti la stampa attraverso Windows Firewall (reti private: TCP 631, UDP 5353)
it.TaskAutostart=Avvia {#AppName} con Windows (nascosto nell'area di notifica)
it.StatusFirewall=Configurazione di Windows Firewall...
it.LaunchApp=Avvia {#AppName}

pt.GroupOptions=Opções:
pt.TaskFirewall=Permitir a impressão através da Firewall do Windows (redes privadas: TCP 631, UDP 5353)
pt.TaskAutostart=Iniciar o {#AppName} com o Windows (oculto na área de notificação)
pt.StatusFirewall=A configurar a Firewall do Windows...
pt.LaunchApp=Abrir o {#AppName}

ptbr.GroupOptions=Opções:
ptbr.TaskFirewall=Permitir a impressão pelo Firewall do Windows (redes privadas: TCP 631, UDP 5353)
ptbr.TaskAutostart=Iniciar o {#AppName} com o Windows (oculto na área de notificação)
ptbr.StatusFirewall=Configurando o Firewall do Windows...
ptbr.LaunchApp=Abrir o {#AppName}

zh.GroupOptions=选项：
zh.TaskFirewall=允许通过 Windows 防火墙打印（专用网络：TCP 631、UDP 5353）
zh.TaskAutostart=开机时启动 {#AppName}（隐藏在通知区域）
zh.StatusFirewall=正在配置 Windows 防火墙...
zh.LaunchApp=启动 {#AppName}

ja.GroupOptions=オプション:
ja.TaskFirewall=Windows ファイアウォールで印刷を許可する（プライベート ネットワーク: TCP 631、UDP 5353）
ja.TaskAutostart=Windows の起動時に {#AppName} を開始する（通知領域に隠す）
ja.StatusFirewall=Windows ファイアウォールを構成しています...
ja.LaunchApp={#AppName} を起動

ar.GroupOptions=خيارات:
ar.TaskFirewall=السماح بالطباعة عبر جدار حماية Windows (الشبكات الخاصة: TCP 631 وUDP 5353)
ar.TaskAutostart=تشغيل {#AppName} مع بدء Windows (مخفي في منطقة الإعلامات)
ar.StatusFirewall=جارٍ تكوين جدار حماية Windows...
ar.LaunchApp=تشغيل {#AppName}

[Tasks]
Name: "firewall"; Description: "{cm:TaskFirewall}"; GroupDescription: "{cm:GroupOptions}"
Name: "autostart"; Description: "{cm:TaskAutostart}"; GroupDescription: "{cm:GroupOptions}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\build\dist\USB-AirPrint\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Même valeur que la case « Lancer au démarrage de Windows » du logiciel
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "USB-AirPrint"; ValueData: """{app}\{#AppExe}"" --minimise"; Tasks: autostart; Flags: uninsdeletevalue
; Langue choisie dans l'installeur, reprise par le logiciel
Root: HKCU; Subkey: "Software\USB-AirPrint"; ValueType: string; ValueName: "Langue"; ValueData: "{language}"; Flags: uninsdeletekey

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
