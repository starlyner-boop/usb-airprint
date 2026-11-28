<p align="center">
  <img src="assets/icon.png" width="96" alt="USB AirPrint">
</p>

<h1 align="center">USB AirPrint</h1>

<p align="center">
  <b>Make any USB printer show up on iPhone, iPad, Mac and Android.</b><br>
  <i>Rendez n'importe quelle imprimante USB visible sur iPhone, iPad, Mac et Android.</i>
</p>

<p align="center">
  <a href="https://github.com/starlyner-boop/usb-airprint/releases/latest"><img src="https://img.shields.io/github/v/release/starlyner-boop/usb-airprint?label=Download%20%2F%20T%C3%A9l%C3%A9charger" alt="Release"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6" alt="Windows 10 | 11">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT">
</p>

<p align="center">
  <a href="#-english">🇬🇧 English</a> · <a href="#-français">🇫🇷 Français</a>
</p>

---

## 🇬🇧 English

Your printer has no Wi-Fi? **USB AirPrint** turns the Windows PC it's plugged into into a print server. The printer then shows up directly in the **Print** menu of iPhones and iPads (AirPrint), Macs, and Android phones (Default Print Service / Mopria). No app to install on phones, nothing to configure.

<p align="center">
  <img src="docs/screenshots/app-en.png" width="420" alt="USB AirPrint window">
</p>

### Features

- 📱 **Shows up on iPhone, iPad, Mac and Android**: the printer is advertised on the network as a real AirPrint / Mopria printer.
- 🖨️ **Works with any printer** installed on Windows (USB or otherwise). Color, two-sided printing, margins and brand are read from the driver, with no settings needed.
- 📄 **PDFs, photos, web pages, documents**: anything a phone can print (PDF, JPEG, PNG, Apple URF and PWG raster).
- 🪟 **Simple window**: pick the printer, set the name shown on phones, see recent jobs.
- 🔽 **Stays out of the way**: hides in the notification area (next to the clock) and can start with Windows.
- 🔁 **Robust**: re-advertises itself if the PC's IP address changes.
- 🗂️ **Keeps a copy of what you print** (optional): every document sent from a phone is also saved to a folder of your choice. PDFs and photos are kept exactly as sent.
- 🌍 **9 languages**: English, French, German, Spanish, Italian, Portuguese, Chinese, Japanese and Arabic. The Windows language is detected at install time, falling back to English if it isn't translated.

### Installation

1. Download **`USB-AirPrint-Setup-x.y.z.exe`** from [Releases](https://github.com/starlyner-boop/usb-airprint/releases/latest).
2. Run it. If Windows shows "Windows protected your PC", click **More info → Run anyway**. The program isn't code-signed, which is normal for an open-source project.
3. Choose the install folder, then the options:

| Install folder | Options |
|---|---|
| <img src="docs/screenshots/setup-1-folder-en.png" width="400"> | <img src="docs/screenshots/setup-2-options-en.png" width="400"> |

- **Windows Firewall**: automatically opens the required ports (TCP 631 for printing, UDP 5353 for discovery), on private networks only.
- **Start with Windows**: USB AirPrint starts hidden in the notification area.

> A **portable** version (`.zip`, no install) is also available. In that case, open the firewall yourself (see [Troubleshooting](#troubleshooting)).

### Usage

1. In USB AirPrint, check that the right printer is selected and that sharing is **on** (green dot).
2. On the phone, connected to **the same network**: **Share → Print**, then pick the printer.
   - **iPhone / iPad**: it shows up right away.
   - **Android**: if needed, enable *Settings → Printing → Default Print Service*.
3. To hide the window, click **Hide to notification area** or just close it. To bring it back, double-click the icon next to the clock (open the **^** arrow if it's hidden).
4. *(Optional)* Tick **Keep a copy of every printed document** to save each print in a folder (`Documents\USB AirPrint` by default; **Change…** picks another one).
   - Files are named by date and document name, for example `2026-11-28 08-06-23 - Train ticket.pdf`. Nothing is ever overwritten.
   - PDFs and photos are saved exactly as the phone sent them. Pages sent as raster images (sometimes the case on iPhone/Android) are combined into one PDF.
   - A missing folder (unplugged USB drive…) never blocks printing: the error just goes to the log.

### Troubleshooting

<details>
<summary><b>The printer doesn't show up on the phone</b></summary>

- The PC and the phone must be on the **same network**: no "guest" Wi-Fi, and client isolation must be off on the router.
- The Windows network must be set to **Private**: *Settings → Network & Internet → Properties*.
- If you didn't tick the firewall option, run in PowerShell **as administrator**:
  ```powershell
  New-NetFirewallRule -DisplayName "AirPrint IPP" -Direction Inbound -Protocol TCP -LocalPort 631 -Action Allow -Profile Private
  New-NetFirewallRule -DisplayName "AirPrint mDNS" -Direction Inbound -Protocol UDP -LocalPort 5353 -Action Allow -Profile Private
  ```
- Turn the phone's Wi-Fi off and on again to clear its cache.
</details>

<details>
<summary><b>"Port 631 is already in use"</b></summary>

Another print server is already running on the PC, such as another copy of USB AirPrint or printer-sharing software. Close it, then click **Start sharing**.
</details>

<details>
<summary><b>Two-sided printing</b></summary>

Two-sided printing is offered if the driver supports it. On printers without automatic duplex, such as the HP LaserJet M28, the driver may ask you to flip the sheets by hand.
</details>

<details>
<summary><b>Log</b></summary>

The log file is at `%APPDATA%\USB-AirPrint\journal.log`.
</details>

### FAQ

<details>
<summary><b>Why not just use CUPS?</b></summary>

[CUPS](https://openprinting.github.io/cups/) (with Avahi) does the same job, but only on **Linux and macOS**, often on a Raspberry Pi plugged into the printer. USB AirPrint is for when the printer is plugged into a **Windows PC**:

- no extra machine to buy or set up;
- no Linux driver needed (often missing for "Windows-only" printers): **the Windows driver you already have** does the printing;
- an installer and a window instead of `cupsd.conf` and the command line.

If you already run a Linux server around the clock, CUPS is a great choice.
</details>

### How it works

```
 iPhone / Android ──(1) Bonjour/mDNS: "there's a printer here"──▶ (whole network)
        │
        └──(2) IPP on port 631: PDF document / image ──▶ USB AirPrint (PC)
                                                              │ (3) rendered to pages
                                                              ▼
                                                      Windows driver ──USB──▶ 🖨️
```

### From source

```powershell
python -m pip install -r requirements.txt
python src\app.py                 # graphical interface
python src\moteur.py              # server only, command line
powershell -ExecutionPolicy Bypass -File build.ps1   # .exe + installer (PyInstaller + Inno Setup 6)
```

---

## 🇫🇷 Français

Votre imprimante n'a pas le Wi-Fi ? **USB AirPrint** transforme le PC Windows auquel elle est branchée en serveur d'impression. L'imprimante apparaît alors directement dans le menu **Imprimer** des iPhone et iPad (AirPrint), des Mac, et des téléphones Android (service d'impression par défaut / Mopria). Pas d'appli à installer sur les téléphones, pas de configuration.

<p align="center">
  <img src="docs/screenshots/app-fr.png" width="420" alt="Fenêtre de USB AirPrint">
</p>

### Fonctionnalités

- 📱 **Visible sur iPhone, iPad, Mac et Android** : l'imprimante est annoncée sur le réseau comme une vraie imprimante AirPrint / Mopria.
- 🖨️ **Fonctionne avec toutes les imprimantes** installées sur Windows (USB ou autre). La couleur, le recto-verso, les marges et la marque sont lus dans le pilote, sans aucun réglage.
- 📄 **PDF, photos, pages web, documents** : tout ce que le téléphone sait imprimer (PDF, JPEG, PNG, raster Apple URF et PWG).
- 🪟 **Fenêtre simple** : choix de l'imprimante, nom affiché sur les téléphones, derniers travaux.
- 🔽 **Discret** : se cache dans la zone de notification (à côté de l'horloge) et peut se lancer avec Windows.
- 🔁 **Robuste** : se réannonce tout seul si l'adresse IP du PC change.
- 🗂️ **Garde une copie de ce que vous imprimez** (en option) : chaque document envoyé depuis un téléphone est aussi enregistré dans le dossier de votre choix. Les PDF et les photos sont gardés tels quels.
- 🌍 **9 langues** : français, anglais, allemand, espagnol, italien, portugais, chinois, japonais et arabe. La langue de Windows est détectée à l'installation, avec l'anglais par défaut si elle n'est pas traduite.

### Installation

1. Téléchargez **`USB-AirPrint-Setup-x.y.z.exe`** dans les [Releases](https://github.com/starlyner-boop/usb-airprint/releases/latest).
2. Lancez-le. Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur **Informations complémentaires → Exécuter quand même**. Le programme n'est pas signé numériquement, c'est normal pour un projet open source.
3. Choisissez le dossier d'installation, puis les options :

| Dossier d'installation | Options |
|---|---|
| <img src="docs/screenshots/setup-1-dossier-fr.png" width="400"> | <img src="docs/screenshots/setup-2-options-fr.png" width="400"> |

- **Pare-feu Windows** : ouvre automatiquement les ports nécessaires (TCP 631 pour l'impression, UDP 5353 pour la découverte), uniquement sur les réseaux privés.
- **Démarrage avec Windows** : USB AirPrint se lance caché dans la zone de notification.

> Une version **portable** (`.zip`, sans installation) est aussi disponible. Dans ce cas, ouvrez le pare-feu vous-même (voir [Dépannage](#dépannage)).

### Utilisation

1. Dans USB AirPrint, vérifiez que la bonne imprimante est choisie et que le partage est **actif** (pastille verte).
2. Sur le téléphone, connecté **au même réseau** : **Partager → Imprimer**, puis choisissez l'imprimante.
   - **iPhone / iPad** : elle apparaît directement.
   - **Android** : activez si besoin *Paramètres → Impression → Service d'impression par défaut*.
3. Pour masquer la fenêtre, cliquez sur **Masquer dans la zone de notification** ou fermez-la simplement. Pour la rouvrir, faites un double-clic sur l'icône près de l'horloge (ouvrez la flèche **^** si elle est cachée).
4. *(En option)* Cochez **Garder une copie de chaque document imprimé** pour enregistrer chaque impression dans un dossier (`Documents\USB AirPrint` par défaut ; **Changer…** pour en choisir un autre).
   - Les fichiers sont nommés par date et nom du document, par exemple `2026-11-28 08-06-23 - Billet de train.pdf`. Rien n'est jamais écrasé.
   - Les PDF et les photos sont gardés exactement tels que le téléphone les a envoyés. Les pages envoyées sous forme d'images « raster » (parfois le cas sur iPhone/Android) sont réunies en un seul PDF.
   - Un dossier introuvable (clé USB débranchée…) ne bloque jamais l'impression : l'erreur est simplement notée dans le journal.

### Dépannage

<details>
<summary><b>L'imprimante n'apparaît pas sur le téléphone</b></summary>

- Le PC et le téléphone doivent être sur le **même réseau** : pas de Wi-Fi « invité », et l'isolation des clients doit être désactivée sur la box.
- Le réseau Windows doit être en **Réseau privé** : *Paramètres → Réseau et Internet → Propriétés*.
- Si vous n'avez pas coché l'option pare-feu, exécutez dans PowerShell **en administrateur** :
  ```powershell
  New-NetFirewallRule -DisplayName "AirPrint IPP" -Direction Inbound -Protocol TCP -LocalPort 631 -Action Allow -Profile Private
  New-NetFirewallRule -DisplayName "AirPrint mDNS" -Direction Inbound -Protocol UDP -LocalPort 5353 -Action Allow -Profile Private
  ```
- Désactivez puis réactivez le Wi-Fi du téléphone pour vider son cache.
</details>

<details>
<summary><b>« Le port 631 est déjà utilisé »</b></summary>

Un autre serveur d'impression tourne déjà sur le PC, par exemple une autre copie d'USB AirPrint ou un logiciel de partage d'imprimante. Fermez-le, puis cliquez sur **Démarrer le partage**.
</details>

<details>
<summary><b>Recto-verso</b></summary>

Le recto-verso est proposé si le pilote le gère. Sur les imprimantes sans recto-verso automatique, comme la HP LaserJet M28, le pilote peut demander de retourner les feuilles à la main.
</details>

<details>
<summary><b>Journal</b></summary>

Le journal se trouve dans `%APPDATA%\USB-AirPrint\journal.log`.
</details>

### FAQ

<details>
<summary><b>Pourquoi ne pas utiliser CUPS ?</b></summary>

[CUPS](https://openprinting.github.io/cups/) (avec Avahi) fait la même chose, mais seulement sous **Linux et macOS**, souvent sur un Raspberry Pi branché à l'imprimante. USB AirPrint vise le cas où l'imprimante est branchée sur un **PC Windows** :

- pas de machine en plus à acheter ni à configurer ;
- pas besoin de pilote Linux, souvent introuvable pour les imprimantes « Windows uniquement » : c'est **le pilote Windows déjà installé** qui imprime ;
- un installeur et une fenêtre, au lieu de `cupsd.conf` et de la ligne de commande.

Si vous avez déjà un serveur Linux allumé en permanence, CUPS est un très bon choix.
</details>

### Comment ça marche

```
 iPhone / Android ──(1) Bonjour/mDNS : « il y a une imprimante ici »──▶ (tout le réseau)
        │
        └──(2) IPP sur le port 631 : document PDF / image ──▶ USB AirPrint (PC)
                                                                  │ (3) conversion en pages
                                                                  ▼
                                                          pilote Windows ──USB──▶ 🖨️
```

### Depuis le code source

```powershell
python -m pip install -r requirements.txt
python src\app.py                 # interface graphique
python src\moteur.py              # serveur seul, en ligne de commande
powershell -ExecutionPolicy Bypass -File build.ps1   # .exe + installateur (PyInstaller + Inno Setup 6)
```

---

<sub>AirPrint is a trademark of Apple Inc. Mopria is a trademark of the Mopria Alliance. This project is not affiliated with or endorsed by Apple or the Mopria Alliance. · MIT License</sub>
