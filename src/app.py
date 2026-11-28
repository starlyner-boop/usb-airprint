"""
USB AirPrint — interface graphique.

Fenêtre simple pour choisir l'imprimante partagée, voir les derniers travaux
et masquer le logiciel dans la zone de notification de Windows.

Options :
  --minimise        démarre caché dans la zone de notification (lancement automatique)
  --lang CODE       force la langue de l'interface (fr, en, de, es, it, pt, zh, ja, ar)
  --port N          port IPP (défaut 631)
  --config FICHIER  fichier de réglages (défaut : %APPDATA%\\USB-AirPrint\\config.json)
"""

from __future__ import annotations

import argparse
import ctypes
import json
import logging
import logging.handlers
import os
import queue
import sys
import threading
import tkinter as tk
import winreg
from pathlib import Path
from tkinter import ttk

import pystray
import win32api
import win32event
import winerror
from PIL import Image, ImageDraw, ImageTk

import moteur

NOM_APP = "USB AirPrint"
CLE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALEUR_RUN = "USB-AirPrint"
MUTEX = "USB-AirPrint-Instance"
EVENEMENT = "USB-AirPrint-Afficher"

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
DONNEES = Path(os.environ.get("APPDATA", Path.home())) / "USB-AirPrint"

# ---------------------------------------------------------------------------
# Textes
# ---------------------------------------------------------------------------

TEXTES = {
    "fr": {
        "st_on": "Partage actif — visible sur iPhone, iPad, Mac et Android",
        "st_off": "Partage arrêté",
        "st_wait": "En attente du réseau…",
        "st_starting": "Démarrage…",
        "st_err": "Erreur : {}",
        "printer": "Imprimante",
        "name": "Nom visible sur les téléphones",
        "start": "Démarrer le partage",
        "stop": "Arrêter le partage",
        "jobs": "Derniers travaux",
        "cols": ("Heure", "Document", "Appareil", "État"),
        "states": {3: "En attente", 4: "Réception…", 5: "Impression…", 7: "Annulé", 8: "Erreur", 9: "Imprimé"},
        "autostart": "Lancer au démarrage de Windows",
        "totray": "Garder dans la zone de notification à la fermeture",
        "hide": "Masquer dans la zone de notification",
        "open": "Ouvrir",
        "quit": "Quitter",
        "color": "Couleur",
        "mono": "Noir et blanc",
        "duplex": "Recto-verso",
        "port_busy": "le port {} est déjà utilisé (un autre serveur d'impression tourne peut-être)",
        "no_printer": "aucune imprimante installée",
        "tray_hint": "USB AirPrint continue de fonctionner ici.",
        "on": "actif",
        "off": "arrêté",
        "pages": "{} p.",
        "archive": "Garder une copie de chaque document imprimé",
        "archive_change": "Changer…",
        "archive_open": "Ouvrir le dossier",
        "archive_title": "Dossier où garder les documents imprimés",
    },
    "en": {
        "st_on": "Sharing on — visible on iPhone, iPad, Mac and Android",
        "st_off": "Sharing off",
        "st_wait": "Waiting for network…",
        "st_starting": "Starting…",
        "st_err": "Error: {}",
        "printer": "Printer",
        "name": "Name shown on phones",
        "start": "Start sharing",
        "stop": "Stop sharing",
        "jobs": "Recent jobs",
        "cols": ("Time", "Document", "Device", "Status"),
        "states": {3: "Pending", 4: "Receiving…", 5: "Printing…", 7: "Canceled", 8: "Error", 9: "Printed"},
        "autostart": "Start with Windows",
        "totray": "Keep running in the notification area when closed",
        "hide": "Hide to notification area",
        "open": "Open",
        "quit": "Quit",
        "color": "Color",
        "mono": "Black & white",
        "duplex": "Two-sided",
        "port_busy": "port {} is already in use (another print server may be running)",
        "no_printer": "no printer installed",
        "tray_hint": "USB AirPrint keeps running here.",
        "on": "on",
        "off": "off",
        "pages": "{} p.",
        "archive": "Keep a copy of every printed document",
        "archive_change": "Change…",
        "archive_open": "Open folder",
        "archive_title": "Folder for printed documents",
    },
    "de": {
        "st_on": "Freigabe aktiv – sichtbar auf iPhone, iPad, Mac und Android",
        "st_off": "Freigabe beendet",
        "st_wait": "Warte auf Netzwerk…",
        "st_starting": "Wird gestartet…",
        "st_err": "Fehler: {}",
        "printer": "Drucker",
        "name": "Auf Telefonen angezeigter Name",
        "start": "Freigabe starten",
        "stop": "Freigabe beenden",
        "jobs": "Letzte Aufträge",
        "cols": ("Zeit", "Dokument", "Gerät", "Status"),
        "states": {3: "Wartend", 4: "Empfange…", 5: "Drucke…", 7: "Abgebrochen", 8: "Fehler", 9: "Gedruckt"},
        "autostart": "Mit Windows starten",
        "totray": "Beim Schließen im Infobereich weiterlaufen",
        "hide": "In den Infobereich minimieren",
        "open": "Öffnen",
        "quit": "Beenden",
        "color": "Farbe",
        "mono": "Schwarzweiß",
        "duplex": "Beidseitig",
        "port_busy": "Port {} wird bereits verwendet (möglicherweise läuft schon ein anderer Druckserver)",
        "no_printer": "kein Drucker installiert",
        "tray_hint": "USB AirPrint läuft hier weiter.",
        "on": "aktiv",
        "off": "beendet",
        "pages": "{} S.",
        "archive": "Eine Kopie jedes gedruckten Dokuments behalten",
        "archive_change": "Ändern…",
        "archive_open": "Ordner öffnen",
        "archive_title": "Ordner für gedruckte Dokumente",
    },
    "es": {
        "st_on": "Compartiendo — visible en iPhone, iPad, Mac y Android",
        "st_off": "Uso compartido detenido",
        "st_wait": "Esperando la red…",
        "st_starting": "Iniciando…",
        "st_err": "Error: {}",
        "printer": "Impresora",
        "name": "Nombre visible en los teléfonos",
        "start": "Empezar a compartir",
        "stop": "Dejar de compartir",
        "jobs": "Trabajos recientes",
        "cols": ("Hora", "Documento", "Dispositivo", "Estado"),
        "states": {3: "En espera", 4: "Recibiendo…", 5: "Imprimiendo…", 7: "Cancelado", 8: "Error", 9: "Impreso"},
        "autostart": "Iniciar con Windows",
        "totray": "Seguir en el área de notificación al cerrar",
        "hide": "Ocultar en el área de notificación",
        "open": "Abrir",
        "quit": "Salir",
        "color": "Color",
        "mono": "Blanco y negro",
        "duplex": "Doble cara",
        "port_busy": "el puerto {} ya está en uso (puede que otro servidor de impresión esté en ejecución)",
        "no_printer": "no hay ninguna impresora instalada",
        "tray_hint": "USB AirPrint sigue funcionando aquí.",
        "on": "activo",
        "off": "detenido",
        "pages": "{} pág.",
        "archive": "Guardar una copia de cada documento impreso",
        "archive_change": "Cambiar…",
        "archive_open": "Abrir carpeta",
        "archive_title": "Carpeta para los documentos impresos",
    },
    "it": {
        "st_on": "Condivisione attiva — visibile su iPhone, iPad, Mac e Android",
        "st_off": "Condivisione interrotta",
        "st_wait": "In attesa della rete…",
        "st_starting": "Avvio…",
        "st_err": "Errore: {}",
        "printer": "Stampante",
        "name": "Nome visibile sui telefoni",
        "start": "Avvia condivisione",
        "stop": "Interrompi condivisione",
        "jobs": "Lavori recenti",
        "cols": ("Ora", "Documento", "Dispositivo", "Stato"),
        "states": {3: "In attesa", 4: "Ricezione…", 5: "Stampa…", 7: "Annullato", 8: "Errore", 9: "Stampato"},
        "autostart": "Avvia con Windows",
        "totray": "Resta nell'area di notifica alla chiusura",
        "hide": "Nascondi nell'area di notifica",
        "open": "Apri",
        "quit": "Esci",
        "color": "Colore",
        "mono": "Bianco e nero",
        "duplex": "Fronte/retro",
        "port_busy": "la porta {} è già in uso (forse è in esecuzione un altro server di stampa)",
        "no_printer": "nessuna stampante installata",
        "tray_hint": "USB AirPrint continua a funzionare qui.",
        "on": "attiva",
        "off": "interrotta",
        "pages": "{} pag.",
        "archive": "Conserva una copia di ogni documento stampato",
        "archive_change": "Cambia…",
        "archive_open": "Apri cartella",
        "archive_title": "Cartella per i documenti stampati",
    },
    "pt": {
        "st_on": "Compartilhamento ativo — visível em iPhone, iPad, Mac e Android",
        "st_off": "Compartilhamento parado",
        "st_wait": "Aguardando a rede…",
        "st_starting": "Iniciando…",
        "st_err": "Erro: {}",
        "printer": "Impressora",
        "name": "Nome exibido nos celulares",
        "start": "Iniciar compartilhamento",
        "stop": "Parar compartilhamento",
        "jobs": "Trabalhos recentes",
        "cols": ("Hora", "Documento", "Dispositivo", "Status"),
        "states": {3: "Na fila", 4: "Recebendo…", 5: "Imprimindo…", 7: "Cancelado", 8: "Erro", 9: "Impresso"},
        "autostart": "Iniciar com o Windows",
        "totray": "Manter na área de notificação ao fechar",
        "hide": "Ocultar na área de notificação",
        "open": "Abrir",
        "quit": "Sair",
        "color": "Colorida",
        "mono": "Preto e branco",
        "duplex": "Frente e verso",
        "port_busy": "a porta {} já está em uso (talvez outro servidor de impressão esteja em execução)",
        "no_printer": "nenhuma impressora instalada",
        "tray_hint": "O USB AirPrint continua funcionando aqui.",
        "on": "ativo",
        "off": "parado",
        "pages": "{} pág.",
        "archive": "Manter uma cópia de cada documento impresso",
        "archive_change": "Alterar…",
        "archive_open": "Abrir pasta",
        "archive_title": "Pasta para os documentos impressos",
    },
    "zh": {
        "st_on": "共享已开启 — iPhone、iPad、Mac 和 Android 均可见",
        "st_off": "共享已停止",
        "st_wait": "正在等待网络…",
        "st_starting": "正在启动…",
        "st_err": "错误：{}",
        "printer": "打印机",
        "name": "在手机上显示的名称",
        "start": "开始共享",
        "stop": "停止共享",
        "jobs": "最近的打印任务",
        "cols": ("时间", "文档", "设备", "状态"),
        "states": {3: "等待中", 4: "正在接收…", 5: "正在打印…", 7: "已取消", 8: "错误", 9: "已打印"},
        "autostart": "开机时启动",
        "totray": "关闭窗口时保留在通知区域",
        "hide": "隐藏到通知区域",
        "open": "打开",
        "quit": "退出",
        "color": "彩色",
        "mono": "黑白",
        "duplex": "双面",
        "port_busy": "端口 {} 已被占用（可能有其他打印服务器正在运行）",
        "no_printer": "未安装打印机",
        "tray_hint": "USB AirPrint 会在这里继续运行。",
        "on": "已开启",
        "off": "已停止",
        "pages": "{} 页",
        "archive": "保留每份已打印文档的副本",
        "archive_change": "更改…",
        "archive_open": "打开文件夹",
        "archive_title": "已打印文档的保存文件夹",
    },
    "ja": {
        "st_on": "共有中 — iPhone、iPad、Mac、Android から利用できます",
        "st_off": "共有を停止しました",
        "st_wait": "ネットワークを待っています…",
        "st_starting": "起動しています…",
        "st_err": "エラー: {}",
        "printer": "プリンター",
        "name": "スマートフォンに表示される名前",
        "start": "共有を開始",
        "stop": "共有を停止",
        "jobs": "最近のジョブ",
        "cols": ("時刻", "ドキュメント", "デバイス", "状態"),
        "states": {3: "待機中", 4: "受信中…", 5: "印刷中…", 7: "キャンセル", 8: "エラー", 9: "印刷済み"},
        "autostart": "Windows の起動時に開始",
        "totray": "閉じても通知領域で実行を続ける",
        "hide": "通知領域に隠す",
        "open": "開く",
        "quit": "終了",
        "color": "カラー",
        "mono": "モノクロ",
        "duplex": "両面",
        "port_busy": "ポート {} は既に使用されています（別の印刷サーバーが動作している可能性があります）",
        "no_printer": "プリンターがインストールされていません",
        "tray_hint": "USB AirPrint はここで動作し続けます。",
        "on": "共有中",
        "off": "停止",
        "pages": "{} ページ",
        "archive": "印刷したすべての文書のコピーを保存する",
        "archive_change": "変更…",
        "archive_open": "フォルダーを開く",
        "archive_title": "印刷した文書の保存先フォルダー",
    },
    "ar": {
        "st_on": "المشاركة مفعّلة — مرئية على iPhone وiPad وMac وAndroid",
        "st_off": "المشاركة متوقفة",
        "st_wait": "في انتظار الشبكة…",
        "st_starting": "جارٍ البدء…",
        "st_err": "خطأ: {}",
        "printer": "الطابعة",
        "name": "الاسم الظاهر على الهواتف",
        "start": "بدء المشاركة",
        "stop": "إيقاف المشاركة",
        "jobs": "آخر مهام الطباعة",
        "cols": ("الوقت", "المستند", "الجهاز", "الحالة"),
        "states": {3: "قيد الانتظار", 4: "جارٍ الاستلام…", 5: "جارٍ الطباعة…", 7: "أُلغيت", 8: "خطأ", 9: "تمت الطباعة"},
        "autostart": "التشغيل مع بدء Windows",
        "totray": "البقاء في منطقة الإعلامات عند الإغلاق",
        "hide": "إخفاء في منطقة الإعلامات",
        "open": "فتح",
        "quit": "خروج",
        "color": "ألوان",
        "mono": "أبيض وأسود",
        "duplex": "على الوجهين",
        "port_busy": "المنفذ {} مستخدم بالفعل (ربما يعمل خادم طباعة آخر)",
        "no_printer": "لا توجد طابعة مثبتة",
        "tray_hint": "يستمر USB AirPrint في العمل من هنا.",
        "on": "مفعّلة",
        "off": "متوقفة",
        "pages": "{} صفحة",
        "archive": "الاحتفاظ بنسخة من كل مستند مطبوع",
        "archive_change": "تغيير…",
        "archive_open": "فتح المجلد",
        "archive_title": "مجلد المستندات المطبوعة",
    },
}
LANGUES = tuple(TEXTES)

# Langue principale Windows (LANGID & 0x3FF) -> code de langue de l'interface
LANGUES_WINDOWS = {0x0C: "fr", 0x09: "en", 0x07: "de", 0x0A: "es", 0x10: "it",
                   0x16: "pt", 0x04: "zh", 0x11: "ja", 0x01: "ar"}
CLE_APP = r"Software\USB-AirPrint"

# Polices des interfaces Windows pour les langues que Segoe UI ne couvre pas
POLICES = {"zh": "Microsoft YaHei UI", "ja": "Yu Gothic UI"}
LANGUES_RTL = {"ar"}


def sens_droite_gauche(textes):
    """Entoure chaque texte d'une marque « droite à gauche » (RLE … PDF) pour que
    les mots latins (Windows, iPhone…) se placent correctement dans une phrase arabe."""
    if isinstance(textes, str):
        return "‫" + textes + "‬"
    if isinstance(textes, dict):
        return {k: sens_droite_gauche(v) for k, v in textes.items()}
    if isinstance(textes, tuple):
        return tuple(sens_droite_gauche(v) for v in textes)
    return textes


def langue_installeur() -> str | None:
    """Langue choisie dans l'installeur (écrite dans le registre), si elle existe."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_APP) as k:
            code = str(winreg.QueryValueEx(k, "Langue")[0])
    except OSError:
        return None
    code = {"ptbr": "pt"}.get(code, code)
    return code if code in TEXTES else None


def langue_systeme() -> str:
    """Langue de Windows si elle est traduite, sinon l'anglais."""
    try:
        return LANGUES_WINDOWS.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "en")
    except Exception:  # noqa: BLE001
        return "en"


# ---------------------------------------------------------------------------
# Lancement automatique (registre « Run » de l'utilisateur)
# ---------------------------------------------------------------------------

def commande_lancement() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimise'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{Path(__file__).resolve()}" --minimise'


def demarrage_auto_actif() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_RUN) as k:
            winreg.QueryValueEx(k, VALEUR_RUN)
            return True
    except OSError:
        return False


def regler_demarrage_auto(actif: bool):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_RUN, 0, winreg.KEY_SET_VALUE) as k:
        if actif:
            winreg.SetValueEx(k, VALEUR_RUN, 0, winreg.REG_SZ, commande_lancement())
        else:
            try:
                winreg.DeleteValue(k, VALEUR_RUN)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

BLEU, BLEU_FONCE, ROUGE, GRIS, TEXTE, FOND = "#2563eb", "#1d4ed8", "#dc2626", "#6b7280", "#111827", "#ffffff"
VERT, ORANGE = "#16a34a", "#d97706"


class Application:
    def __init__(self, args):
        self.args = args
        self.langue = args.lang or langue_installeur() or langue_systeme()
        self.t = TEXTES[self.langue]
        if self.langue in LANGUES_RTL:
            self.t = sens_droite_gauche(self.t)
        self.fichier_config = Path(args.config) if args.config else DONNEES / "config.json"
        self.config = self.charger_config()
        self.service = moteur.Service()
        self.messages: "queue.Queue" = queue.Queue()  # actions venant d'autres threads
        self.etat = "off"   # off | starting | on | wait | err
        self.erreur = ""
        self.signature_travaux = None
        self.quitter_demande = False
        # Démarrages / arrêts du service exécutés un par un, hors de l'interface
        self.generation = 0
        self.operations: "queue.Queue" = queue.Queue()
        threading.Thread(target=self.executer_operations, daemon=True).start()

        self.root = tk.Tk()
        self.root.title(NOM_APP)
        self.root.configure(bg=FOND)
        self.root.resizable(False, False)
        try:
            self.root.iconbitmap(default=str(BASE / "assets" / "icon.ico"))
        except tk.TclError:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self.fermer)
        self.construire()
        self.icone_base = Image.open(BASE / "assets" / "icon.png").convert("RGBA")
        self.creer_icone_zone()
        self.maj_etat()

        if args.minimise:
            self.root.withdraw()
        self.root.after(200, self.boucle)
        if self.config.get("actif", True):
            self.root.after(300, self.demarrer)
        self.root.after(30_000, self.surveiller_reseau)

    # --- réglages -----------------------------------------------------------
    def charger_config(self) -> dict:
        try:
            return json.loads(self.fichier_config.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def sauver_config(self):
        self.fichier_config.parent.mkdir(parents=True, exist_ok=True)
        self.fichier_config.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- interface ----------------------------------------------------------
    def police(self, taille: int, gras: bool = False) -> tuple:
        """Police Windows adaptée à la langue (Segoe UI n'a pas les idéogrammes)."""
        famille = POLICES.get(self.langue, "Segoe UI")
        if gras:
            return (famille + " Semibold", taille) if famille == "Segoe UI" else (famille, taille, "bold")
        return (famille, taille)

    def construire(self):
        t = self.t
        # Arabe : mise en page de droite à gauche
        rtl = self.langue in LANGUES_RTL
        debut, gauche, droite = ("e", "right", "left") if rtl else ("w", "left", "right")
        st = ttk.Style(self.root)
        try:
            st.theme_use("vista")
        except tk.TclError:
            pass
        police = self.police(10)
        for w in ("TFrame", "TLabel", "TCheckbutton"):
            st.configure(w, background=FOND, font=police)
        st.configure("Petit.TLabel", foreground=GRIS, font=self.police(9))
        st.configure("Titre.TLabel", font=self.police(16, gras=True), foreground=TEXTE)
        st.configure("Section.TLabel", font=self.police(10, gras=True), foreground=TEXTE)
        st.configure("Treeview", font=self.police(9), rowheight=24)
        st.configure("Treeview.Heading", font=self.police(9))

        cadre = ttk.Frame(self.root, padding=(22, 18, 22, 16))
        cadre.pack(fill="both", expand=True)

        # En-tête : icône, titre, état
        tete = ttk.Frame(cadre)
        tete.pack(fill="x")
        self.img_tete = ImageTk.PhotoImage(Image.open(BASE / "assets" / "icon.png").resize((48, 48), Image.LANCZOS))
        ttk.Label(tete, image=self.img_tete).pack(side=gauche, padx=(12, 0) if rtl else (0, 12))
        bloc = ttk.Frame(tete)
        bloc.pack(side=gauche, fill="x")
        ttk.Label(bloc, text=NOM_APP, style="Titre.TLabel").pack(anchor=debut)
        ligne = ttk.Frame(bloc)
        ligne.pack(anchor=debut)
        self.pastille = tk.Canvas(ligne, width=10, height=10, bg=FOND, highlightthickness=0)
        self.pastille.pack(side=gauche, padx=(6, 1) if rtl else (1, 6))
        self.lbl_etat = ttk.Label(ligne, text="", style="Petit.TLabel")
        self.lbl_etat.pack(side=gauche)

        # Imprimante
        ttk.Label(cadre, text=t["printer"], style="Section.TLabel").pack(anchor=debut, pady=(18, 4))
        self.imprimantes = moteur.lister_imprimantes(physiques_seulement=False)
        choix = self.config.get("imprimante")
        if choix not in self.imprimantes:
            choix = moteur.choisir_imprimante()
        self.var_imprimante = tk.StringVar(value=choix)
        self.cb = ttk.Combobox(cadre, textvariable=self.var_imprimante, values=self.imprimantes,
                               state="readonly", font=police)
        self.cb.pack(fill="x")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.reglage_change())
        self.lbl_caps = ttk.Label(cadre, text="", style="Petit.TLabel")
        self.lbl_caps.pack(anchor=debut, pady=(3, 0))

        # Nom
        ttk.Label(cadre, text=t["name"], style="Section.TLabel").pack(anchor=debut, pady=(12, 4))
        self.var_nom = tk.StringVar(value=self.config.get("nom") or choix)
        e = ttk.Entry(cadre, textvariable=self.var_nom, font=police)
        e.pack(fill="x")
        e.bind("<Return>", lambda ev: self.reglage_change())
        e.bind("<FocusOut>", lambda ev: self.reglage_change())

        # Bouton principal
        self.bouton = tk.Button(cadre, text="", font=self.police(11, gras=True), fg="white", bg=BLEU,
                                activebackground=BLEU_FONCE, activeforeground="white", relief="flat",
                                bd=0, cursor="hand2", pady=8, command=self.basculer)
        self.bouton.pack(fill="x", pady=(16, 4))

        # Derniers travaux
        ttk.Label(cadre, text=t["jobs"], style="Section.TLabel").pack(anchor=debut, pady=(12, 4))
        cols = ("heure", "doc", "app", "etat")
        self.arbre = ttk.Treeview(cadre, columns=cols, show="headings", height=5, selectmode="none")
        for c, titre, larg in zip(cols, t["cols"], (52, 175, 110, 118)):
            self.arbre.heading(c, text=titre, anchor=debut)
            self.arbre.column(c, width=larg, anchor=debut, stretch=(c == "doc"))
        if rtl:
            self.arbre.configure(displaycolumns=cols[::-1])
        self.arbre.pack(fill="x")

        # Options
        opts = ttk.Frame(cadre)
        opts.pack(fill="x", pady=(14, 0))
        self.var_auto = tk.BooleanVar(value=demarrage_auto_actif())
        ttk.Checkbutton(opts, text=t["autostart"], variable=self.var_auto,
                        command=self.basculer_demarrage_auto).pack(anchor=debut)
        self.var_zone = tk.BooleanVar(value=self.config.get("fermer_vers_zone", True))
        ttk.Checkbutton(opts, text=t["totray"], variable=self.var_zone,
                        command=self.basculer_zone).pack(anchor=debut, pady=(2, 0))

        # Copie des documents imprimés
        self.var_archive = tk.BooleanVar(value=self.config.get("archive_active", False))
        ttk.Checkbutton(opts, text=t["archive"], variable=self.var_archive,
                        command=self.basculer_archive).pack(anchor=debut, pady=(2, 0))
        ligne_archive = ttk.Frame(opts)
        ligne_archive.pack(fill="x", padx=(0, 24) if rtl else (24, 0))
        self.lbl_archive = ttk.Label(ligne_archive, text="", style="Petit.TLabel")
        self.lbl_archive.pack(side=gauche)
        for texte, action in ((t["archive_open"], self.ouvrir_archive), (t["archive_change"], self.choisir_archive)):
            l = tk.Label(ligne_archive, text=texte, fg=BLEU, bg=FOND, cursor="hand2",
                         font=self.police(9) + ("underline",))
            l.pack(side=droite, padx=(0, 10) if rtl else (10, 0))
            l.bind("<Button-1>", lambda e, a=action: a())
        self.maj_archive()

        # Pied
        pied = ttk.Frame(cadre)
        pied.pack(fill="x", pady=(14, 0))
        lien = tk.Label(pied, text=t["hide"], fg=BLEU, bg=FOND, cursor="hand2", font=self.police(9) + ("underline",))
        lien.pack(side=gauche)
        lien.bind("<Button-1>", lambda e: self.masquer())
        ttk.Label(pied, text=f"v{moteur.VERSION}", style="Petit.TLabel").pack(side=droite)

        self.root.update_idletasks()
        self.root.minsize(470, self.root.winfo_reqheight())

    # --- zone de notification ----------------------------------------------
    def image_zone(self) -> Image.Image:
        img = self.icone_base.resize((64, 64), Image.LANCZOS)
        couleur = {"on": VERT, "err": ROUGE, "wait": ORANGE, "starting": ORANGE}.get(self.etat, "#9ca3af")
        d = ImageDraw.Draw(img)
        d.ellipse([38, 38, 63, 63], fill=couleur, outline="white", width=3)
        return img

    def creer_icone_zone(self):
        t = self.t

        def poster(f):
            return lambda icon, item: self.messages.put(f)

        menu = pystray.Menu(
            pystray.MenuItem(t["open"], poster(self.afficher), default=True),
            pystray.MenuItem(lambda item: t["stop"] if self.etat in ("on", "wait", "starting") else t["start"],
                             poster(self.basculer)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(t["quit"], poster(self.quitter)),
        )
        self.zone = pystray.Icon("USB-AirPrint", self.image_zone(), NOM_APP, menu)
        self.zone.run_detached()

    def afficher(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def masquer(self):
        self.root.withdraw()
        if not self.config.get("astuce_vue"):
            self.config["astuce_vue"] = True
            self.sauver_config()
            try:
                self.zone.notify(self.t["tray_hint"], NOM_APP)
            except Exception:  # noqa: BLE001
                pass

    def fermer(self):
        if self.var_zone.get():
            self.masquer()
        else:
            self.quitter()

    def quitter(self):
        self.quitter_demande = True
        try:
            self.zone.stop()
        except Exception:  # noqa: BLE001
            pass
        self.root.withdraw()
        self.generation += 1
        self.operations.put(self.service.arreter)  # envoie le « au revoir » mDNS
        self.operations.put(lambda: self.messages.put(self.root.destroy))

    # --- service ------------------------------------------------------------
    def executer_operations(self):
        while True:
            f = self.operations.get()
            try:
                f()
            except Exception as e:  # noqa: BLE001
                moteur.journal(f"Erreur : {e!r}")

    def demarrer(self):
        imprimante = self.var_imprimante.get()
        if not imprimante:
            self.etat, self.erreur = "err", self.t["no_printer"]
            return self.maj_etat()
        if moteur.ip_locale().startswith("127."):
            self.etat = "wait"
            self.maj_etat()
            self.root.after(5000, lambda: self.etat == "wait" and self.demarrer())
            return
        self.etat = "starting"
        self.maj_etat()
        nom = self.var_nom.get().strip() or imprimante
        self.generation += 1
        gen = self.generation

        def travail():
            try:
                self.service.demarrer(imprimante, nom, self.args.port)
                self.messages.put(lambda: self.fin_demarrage(gen, None))
            except OSError as e:
                msg = self.t["port_busy"].format(self.args.port) if getattr(e, "winerror", 0) in (10048, 10013) else str(e)
                self.messages.put(lambda m=msg: self.fin_demarrage(gen, m))
            except Exception as e:  # noqa: BLE001
                self.messages.put(lambda m=str(e): self.fin_demarrage(gen, m))

        self.operations.put(travail)

    def fin_demarrage(self, gen, erreur):
        if gen != self.generation:
            return  # une action plus récente (arrêt, nouveau réglage) a pris le relais
        if erreur:
            self.etat, self.erreur = "err", erreur
            moteur.journal(f"Erreur de démarrage : {erreur}")
        else:
            self.etat, self.erreur = "on", ""
        self.maj_etat()

    def arreter(self):
        self.generation += 1
        self.operations.put(self.service.arreter)
        self.etat = "off"
        self.maj_etat()

    def basculer(self):
        if self.etat in ("on", "wait", "starting"):
            self.config["actif"] = False
            self.arreter()
        else:
            self.config["actif"] = True
            self.demarrer()
        self.sauver_config()

    def reglage_change(self):
        imprimante, nom = self.var_imprimante.get(), self.var_nom.get().strip()
        if imprimante != self.config.get("imprimante") and (not nom or nom == self.config.get("imprimante")):
            # le nom suivait l'ancienne imprimante : il suit la nouvelle
            nom = imprimante
            self.var_nom.set(nom)
        if (imprimante, nom) == (self.config.get("imprimante"), self.config.get("nom")):
            return
        self.config.update(imprimante=imprimante, nom=nom)
        self.sauver_config()
        self.maj_caps()
        if self.service.actif:
            self.demarrer()

    def surveiller_reseau(self):
        """Si l'adresse IP du PC change (box redémarrée…), on se réannonce."""
        if self.service.actif and moteur.ip_locale() != moteur.CONFIG["ip"]:
            moteur.journal("Adresse IP modifiée : nouvelle annonce sur le réseau")
            self.demarrer()
        self.root.after(30_000, self.surveiller_reseau)

    def basculer_demarrage_auto(self):
        regler_demarrage_auto(self.var_auto.get())

    # --- copie des documents imprimés --------------------------------------
    def dossier_archive(self) -> Path:
        if self.config.get("archive_dossier"):
            return Path(self.config["archive_dossier"])
        try:
            from win32com.shell import shell, shellcon
            documents = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PERSONAL, None, 0))
        except Exception:  # noqa: BLE001
            documents = Path.home() / "Documents"
        return documents / NOM_APP

    def maj_archive(self):
        """Applique l'option au moteur (sans redémarrer le partage) et affiche le dossier."""
        dossier = str(self.dossier_archive())
        moteur.CONFIG["archive"] = dossier if self.var_archive.get() else ""
        # Chemin raccourci pour ne pas élargir la fenêtre : « …\Documents\USB AirPrint »
        court = dossier
        if len(court) > 34:
            p = Path(dossier)
            court = "…\\" + (p.parent.name + "\\" if p.parent.name else "") + p.name
            if len(court) > 34:
                court = "…" + dossier[-33:]
        self.lbl_archive.configure(text=court, foreground=TEXTE if self.var_archive.get() else GRIS)

    def basculer_archive(self):
        self.config["archive_active"] = self.var_archive.get()
        self.sauver_config()
        self.maj_archive()

    def choisir_archive(self):
        from tkinter import filedialog
        actuel = self.dossier_archive()
        choix = filedialog.askdirectory(parent=self.root, title=self.t["archive_title"],
                                        initialdir=str(actuel if actuel.exists() else actuel.parent))
        if not choix:
            return
        self.config["archive_dossier"] = str(Path(choix))
        self.config["archive_active"] = True  # choisir un dossier active l'option
        self.var_archive.set(True)
        self.sauver_config()
        self.maj_archive()

    def ouvrir_archive(self):
        dossier = self.dossier_archive()
        dossier.mkdir(parents=True, exist_ok=True)
        os.startfile(dossier)

    def basculer_zone(self):
        self.config["fermer_vers_zone"] = self.var_zone.get()
        self.sauver_config()

    # --- rafraîchissement ---------------------------------------------------
    def maj_caps(self):
        try:
            c = moteur.capacites(self.var_imprimante.get())
            morceaux = [self.t["color"] if c["couleur"] else self.t["mono"]]
            if c["recto_verso"]:
                morceaux.append(self.t["duplex"])
            if c["port"]:
                morceaux.append(c["port"].rstrip(":"))
            self.lbl_caps.configure(text="  ·  ".join(morceaux))
        except Exception:  # noqa: BLE001
            self.lbl_caps.configure(text="")

    def maj_etat(self):
        t = self.t
        texte = {"on": t["st_on"], "off": t["st_off"], "wait": t["st_wait"], "starting": t["st_starting"],
                 "err": t["st_err"].format(self.erreur)}[self.etat]
        couleur = {"on": VERT, "err": ROUGE, "wait": ORANGE, "starting": ORANGE}.get(self.etat, "#9ca3af")
        self.pastille.delete("all")
        self.pastille.create_oval(1, 1, 9, 9, fill=couleur, outline=couleur)
        self.lbl_etat.configure(text=texte)
        actif = self.etat in ("on", "wait", "starting")
        self.bouton.configure(text=t["stop"] if actif else t["start"],
                              bg="#4b5563" if actif else BLEU,
                              activebackground="#374151" if actif else BLEU_FONCE)
        if not self.lbl_caps.cget("text"):
            self.maj_caps()
        if hasattr(self, "zone"):
            self.zone.icon = self.image_zone()
            self.zone.title = f"{NOM_APP} — {t['on'] if self.etat == 'on' else t['off']}"
            try:
                self.zone.update_menu()
            except Exception:  # noqa: BLE001
                pass

    def maj_travaux(self):
        liste = moteur.lister_travaux()[:20]
        signature = [(x.id, x.etat) for x in liste]
        if signature == self.signature_travaux:
            return
        self.signature_travaux = signature
        self.arbre.delete(*self.arbre.get_children())
        for x in liste:
            etat = self.t["states"][x.etat]
            if x.etat == 9 and x.pages:
                etat += f" ({self.t['pages'].format(x.pages)})"
            self.arbre.insert("", "end", values=(x.heure.strftime("%H:%M"), x.nom,
                                                 x.utilisateur if x.utilisateur != "?" else x.source, etat))

    def boucle(self):
        while True:
            try:
                self.messages.get_nowait()()
            except queue.Empty:
                break
        # Une deuxième copie du logiciel demande à afficher la fenêtre
        if win32event.WaitForSingleObject(self.evt_afficher, 0) == win32event.WAIT_OBJECT_0:
            self.afficher()
        self.maj_travaux()
        self.root.after(250, self.boucle)

    def lancer(self, evt_afficher):
        self.evt_afficher = evt_afficher
        self.root.mainloop()


# ---------------------------------------------------------------------------

def configurer_journal():
    DONNEES.mkdir(parents=True, exist_ok=True)
    gestionnaire = logging.handlers.RotatingFileHandler(DONNEES / "journal.log", maxBytes=500_000,
                                                        backupCount=1, encoding="utf-8")
    log = logging.getLogger("usb-airprint")
    log.setLevel(logging.INFO)
    log.addHandler(gestionnaire)
    moteur.ECOUTEURS.append(lambda ligne: log.info(ligne))


def main():
    ap = argparse.ArgumentParser(description=NOM_APP)
    ap.add_argument("--minimise", action="store_true")
    ap.add_argument("--lang", choices=LANGUES)
    ap.add_argument("--port", type=int, default=631)
    ap.add_argument("--config", default="")
    ap.add_argument("--sortie-test", default="", help=argparse.SUPPRESS)
    args = ap.parse_args()
    moteur.CONFIG["sortie_test"] = args.sortie_test

    try:  # texte net sur les écrans haute résolution
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass

    # Une seule copie à la fois : la deuxième se contente d'afficher la première
    mutex = win32event.CreateMutex(None, False, MUTEX)
    deja_lance = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
    evt = win32event.CreateEvent(None, False, False, EVENEMENT)
    if deja_lance and not args.config:
        win32event.SetEvent(evt)
        return
    configurer_journal()
    Application(args).lancer(evt)
    del mutex


if __name__ == "__main__":
    main()
