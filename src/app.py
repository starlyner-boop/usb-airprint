"""
USB AirPrint — interface graphique.

Fenêtre simple pour choisir l'imprimante partagée, voir les derniers travaux
et masquer le logiciel dans la zone de notification de Windows.

Options :
  --minimise        démarre caché dans la zone de notification (lancement automatique)
  --lang fr|en      force la langue de l'interface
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
    },
}


def langue_systeme() -> str:
    try:
        return "fr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0C else "en"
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
        self.t = TEXTES[args.lang or langue_systeme()]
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
    def construire(self):
        t = self.t
        st = ttk.Style(self.root)
        try:
            st.theme_use("vista")
        except tk.TclError:
            pass
        police = ("Segoe UI", 10)
        for w in ("TFrame", "TLabel", "TCheckbutton"):
            st.configure(w, background=FOND, font=police)
        st.configure("Petit.TLabel", foreground=GRIS, font=("Segoe UI", 9))
        st.configure("Titre.TLabel", font=("Segoe UI Semibold", 16), foreground=TEXTE)
        st.configure("Section.TLabel", font=("Segoe UI Semibold", 10), foreground=TEXTE)
        st.configure("Treeview", font=("Segoe UI", 9), rowheight=24)
        st.configure("Treeview.Heading", font=("Segoe UI", 9))

        cadre = ttk.Frame(self.root, padding=(22, 18, 22, 16))
        cadre.pack(fill="both", expand=True)

        # En-tête : icône, titre, état
        tete = ttk.Frame(cadre)
        tete.pack(fill="x")
        self.img_tete = ImageTk.PhotoImage(Image.open(BASE / "assets" / "icon.png").resize((48, 48), Image.LANCZOS))
        ttk.Label(tete, image=self.img_tete).pack(side="left", padx=(0, 12))
        bloc = ttk.Frame(tete)
        bloc.pack(side="left", fill="x")
        ttk.Label(bloc, text=NOM_APP, style="Titre.TLabel").pack(anchor="w")
        ligne = ttk.Frame(bloc)
        ligne.pack(anchor="w")
        self.pastille = tk.Canvas(ligne, width=10, height=10, bg=FOND, highlightthickness=0)
        self.pastille.pack(side="left", padx=(1, 6))
        self.lbl_etat = ttk.Label(ligne, text="", style="Petit.TLabel")
        self.lbl_etat.pack(side="left")

        # Imprimante
        ttk.Label(cadre, text=t["printer"], style="Section.TLabel").pack(anchor="w", pady=(18, 4))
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
        self.lbl_caps.pack(anchor="w", pady=(3, 0))

        # Nom
        ttk.Label(cadre, text=t["name"], style="Section.TLabel").pack(anchor="w", pady=(12, 4))
        self.var_nom = tk.StringVar(value=self.config.get("nom") or choix)
        e = ttk.Entry(cadre, textvariable=self.var_nom, font=police)
        e.pack(fill="x")
        e.bind("<Return>", lambda ev: self.reglage_change())
        e.bind("<FocusOut>", lambda ev: self.reglage_change())

        # Bouton principal
        self.bouton = tk.Button(cadre, text="", font=("Segoe UI Semibold", 11), fg="white", bg=BLEU,
                                activebackground=BLEU_FONCE, activeforeground="white", relief="flat",
                                bd=0, cursor="hand2", pady=8, command=self.basculer)
        self.bouton.pack(fill="x", pady=(16, 4))

        # Derniers travaux
        ttk.Label(cadre, text=t["jobs"], style="Section.TLabel").pack(anchor="w", pady=(12, 4))
        cols = ("heure", "doc", "app", "etat")
        self.arbre = ttk.Treeview(cadre, columns=cols, show="headings", height=5, selectmode="none")
        for c, titre, larg in zip(cols, t["cols"], (52, 175, 110, 118)):
            self.arbre.heading(c, text=titre, anchor="w")
            self.arbre.column(c, width=larg, anchor="w", stretch=(c == "doc"))
        self.arbre.pack(fill="x")

        # Options
        opts = ttk.Frame(cadre)
        opts.pack(fill="x", pady=(14, 0))
        self.var_auto = tk.BooleanVar(value=demarrage_auto_actif())
        ttk.Checkbutton(opts, text=t["autostart"], variable=self.var_auto,
                        command=self.basculer_demarrage_auto).pack(anchor="w")
        self.var_zone = tk.BooleanVar(value=self.config.get("fermer_vers_zone", True))
        ttk.Checkbutton(opts, text=t["totray"], variable=self.var_zone,
                        command=self.basculer_zone).pack(anchor="w", pady=(2, 0))

        # Pied
        pied = ttk.Frame(cadre)
        pied.pack(fill="x", pady=(14, 0))
        lien = tk.Label(pied, text=t["hide"], fg=BLEU, bg=FOND, cursor="hand2", font=("Segoe UI", 9, "underline"))
        lien.pack(side="left")
        lien.bind("<Button-1>", lambda e: self.masquer())
        ttk.Label(pied, text=f"v{moteur.VERSION}", style="Petit.TLabel").pack(side="right")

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
                etat += f" ({x.pages} p.)"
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
    ap.add_argument("--lang", choices=["fr", "en"])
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
