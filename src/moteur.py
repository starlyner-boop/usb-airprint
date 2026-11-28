"""
Moteur d'impression AirPrint / Mopria — rend une imprimante Windows (USB ou autre)
visible depuis les iPhone, iPad, Mac et téléphones Android du réseau local.

  - un serveur IPP (protocole d'impression réseau standard) écoute sur le port 631 ;
  - l'imprimante est annoncée sur le réseau par mDNS / Bonjour (_ipp._tcp + sous-types AirPrint) ;
  - les documents reçus (PDF, JPEG, PNG, raster Apple URF, raster PWG) sont convertis
    en pages puis envoyés au pilote Windows de l'imprimante.

Les capacités annoncées (couleur, recto-verso, marges, marque) sont lues dans le pilote
Windows : aucune adaptation n'est nécessaire selon le modèle d'imprimante.

Utilisation en ligne de commande (sans interface) :
  python moteur.py [--imprimante "Nom"] [--nom "Nom affiché"] [--port 631]
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import itertools
import queue
import re
import socket
import struct
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pypdfium2 as pdfium
import win32gui
import win32print
import win32ui
from PIL import Image, ImageWin
from zeroconf import IPVersion, ServiceInfo, Zeroconf

VERSION = "1.2.0"

# ---------------------------------------------------------------------------
# État global
# ---------------------------------------------------------------------------

CONFIG = {
    "imprimante": "",       # nom de l'imprimante Windows
    "nom": "",              # nom affiché sur les téléphones
    "port": 631,
    "ip": "",
    "uuid": "",
    "sortie_test": "",      # si défini : le travail est écrit dans ce fichier (tests)
    "dpi": 300,
    "archive": "",          # dossier où garder une copie de chaque document reçu ("" = désactivé)
}
CAPS = {"couleur": False, "recto_verso": False, "fabricant": "", "modele": "",
        "marges": (423, 423, 423, 423), "port": ""}  # marges : gauche, haut, droite, bas (1/100 mm)
DEMARRAGE = time.time()
ECOUTEURS: list = []  # fonctions appelées pour chaque ligne de journal

FORMATS = ["application/pdf", "image/jpeg", "image/png", "image/urf", "image/pwg-raster",
           "application/octet-stream"]

# (mot-clé IPP, largeur, hauteur) en centièmes de mm
MEDIAS = [
    ("iso_a4_210x297mm", 21000, 29700),
    ("na_letter_8.5x11in", 21590, 27940),
    ("na_legal_8.5x14in", 21590, 35560),
    ("iso_a5_148x210mm", 14800, 21000),
    ("iso_b5_176x250mm", 17600, 25000),
    ("na_index-4x6_4x6in", 10160, 15240),
    ("na_5x7_5x7in", 12700, 17780),
]

FABRICANTS = ["HP", "Hewlett-Packard", "Canon", "Epson", "Brother", "Samsung", "Xerox", "Lexmark",
              "Ricoh", "Kyocera", "Konica", "Dell", "OKI", "Sharp", "Toshiba", "Pantum", "Panasonic"]


def journal(msg: str):
    ligne = f"[{dt.datetime.now():%H:%M:%S}] {msg}"
    try:
        print(ligne, flush=True)
    except Exception:  # noqa: BLE001  (pas de console en mode fenêtré)
        pass
    for f in list(ECOUTEURS):
        try:
            f(ligne)
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
# Imprimantes Windows et leurs capacités
# ---------------------------------------------------------------------------

VIRTUELLES = ("PORTPROMPT:", "NUL:", "FILE:", "XPS", "SHRFAX:", "ONENOTE", "PDF", "FAX")
DC_DUPLEX, DC_COLORDEVICE = 7, 32
HORZRES, VERTRES, LOGPIXELSX, LOGPIXELSY = 8, 10, 88, 90
PHYSICALWIDTH, PHYSICALHEIGHT, PHYSICALOFFSETX, PHYSICALOFFSETY = 110, 111, 112, 113
DM_ORIENTATION, DM_COPIES, DM_COLOR, DM_DUPLEX = 0x1, 0x100, 0x800, 0x1000


def lister_imprimantes(physiques_seulement: bool = True) -> list[str]:
    """Imprimantes installées ; les physiques (USB d'abord) en tête de liste."""
    res = []
    for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS, None, 2):
        nom, port = p["pPrinterName"], (p["pPortName"] or "").upper()
        virtuelle = any(v in port or v in nom.upper() for v in VIRTUELLES)
        if physiques_seulement and virtuelle:
            continue
        res.append((virtuelle, not port.startswith("USB"), nom.lower(), nom))
    return [r[3] for r in sorted(res)]


def choisir_imprimante() -> str:
    """Imprimante physique par défaut, même si Windows a mis une imprimante virtuelle par défaut."""
    physiques = lister_imprimantes()
    try:
        defaut = win32print.GetDefaultPrinter()
    except Exception:  # noqa: BLE001
        defaut = ""
    if defaut in physiques:
        return defaut
    return physiques[0] if physiques else defaut


def capacites(imprimante: str) -> dict:
    """Lit dans le pilote Windows : couleur, recto-verso, marges non imprimables, marque."""
    caps = {"couleur": False, "recto_verso": False, "fabricant": "", "modele": imprimante,
            "marges": (423, 423, 423, 423), "port": ""}
    h = win32print.OpenPrinter(imprimante)
    try:
        info = win32print.GetPrinter(h, 2)
    finally:
        win32print.ClosePrinter(h)
    port, pilote = info["pPortName"] or "", info["pDriverName"] or ""
    caps["port"], caps["modele"] = port, pilote or imprimante
    try:
        caps["couleur"] = win32print.DeviceCapabilities(imprimante, port, DC_COLORDEVICE) == 1
        caps["recto_verso"] = win32print.DeviceCapabilities(imprimante, port, DC_DUPLEX) == 1
    except Exception:  # noqa: BLE001
        pass
    texte = f"{pilote} {imprimante}".lower()
    caps["fabricant"] = next((f for f in FABRICANTS if f.lower() in texte),
                             (pilote or imprimante).split()[0])
    if caps["fabricant"] == "Hewlett-Packard":
        caps["fabricant"] = "HP"
    try:
        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(imprimante)
        try:
            dx, dy = dc.GetDeviceCaps(LOGPIXELSX), dc.GetDeviceCaps(LOGPIXELSY)
            ox, oy = dc.GetDeviceCaps(PHYSICALOFFSETX), dc.GetDeviceCaps(PHYSICALOFFSETY)
            pw, ph = dc.GetDeviceCaps(PHYSICALWIDTH), dc.GetDeviceCaps(PHYSICALHEIGHT)
            hr, vr = dc.GetDeviceCaps(HORZRES), dc.GetDeviceCaps(VERTRES)
        finally:
            dc.DeleteDC()

        def mm100(px, dpi):
            return max(0, round(px / dpi * 2540))
        caps["marges"] = (mm100(ox, dx), mm100(oy, dy), mm100(pw - hr - ox, dx), mm100(ph - vr - oy, dy))
    except Exception:  # noqa: BLE001
        pass
    return caps


# ---------------------------------------------------------------------------
# Codage / décodage IPP (RFC 8010)
# ---------------------------------------------------------------------------

T_OPERATION, T_JOB, T_END, T_PRINTER = 0x01, 0x02, 0x03, 0x04
INTEGER, BOOLEAN, ENUM = 0x21, 0x22, 0x23
RESOLUTION, RANGE, BEGCOL = 0x32, 0x33, 0x34
TEXT, NAME, KEYWORD, URI, CHARSET, LANG, MIME, MEMBER, ENDCOL = (
    0x41, 0x42, 0x44, 0x45, 0x47, 0x48, 0x49, 0x4A, 0x37)
NOVALUE = 0x13

OP_PRINT_JOB, OP_VALIDATE_JOB, OP_CREATE_JOB, OP_SEND_DOCUMENT = 0x02, 0x04, 0x05, 0x06
OP_CANCEL_JOB, OP_GET_JOB_ATTR, OP_GET_JOBS, OP_GET_PRINTER_ATTR = 0x08, 0x09, 0x0A, 0x0B
OP_CLOSE_JOB, OP_IDENTIFY = 0x3B, 0x3C

OK = 0x0000
ERR_NOT_FOUND, ERR_NOT_POSSIBLE, ERR_FORMAT, ERR_INTERNAL, ERR_OP = 0x0406, 0x0407, 0x040A, 0x0500, 0x0501


class RequeteIPP:
    def __init__(self, donnees: bytes):
        if len(donnees) < 9:
            raise ValueError("requête IPP trop courte")
        self.version = donnees[0:2]
        self.operation, self.request_id = struct.unpack(">HI", donnees[2:8])
        self.groupes: dict[int, dict[str, list]] = {}
        i, groupe, dernier, profondeur = 8, None, None, 0
        while i < len(donnees):
            tag = donnees[i]
            i += 1
            if tag == T_END:
                break
            if tag < 0x10:  # délimiteur de groupe
                groupe = self.groupes.setdefault(tag, {})
                continue
            ln = struct.unpack(">H", donnees[i:i + 2])[0]
            nom = donnees[i + 2:i + 2 + ln].decode("utf-8", "replace")
            i += 2 + ln
            lv = struct.unpack(">H", donnees[i:i + 2])[0]
            brut = donnees[i + 2:i + 2 + lv]
            i += 2 + lv
            if groupe is None:
                continue
            valeur = self._valeur(tag, brut)
            if nom:
                dernier = nom
                profondeur = 1 if tag == BEGCOL else 0
                groupe.setdefault(nom, []).append(valeur)
            elif profondeur:  # contenu d'une collection : ignoré
                profondeur += (tag == BEGCOL) - (tag == ENDCOL)
            elif dernier:  # valeur supplémentaire d'un attribut multi-valué
                groupe[dernier].append(valeur)
                profondeur = 1 if tag == BEGCOL else 0
        self.document = donnees[i:]

    @staticmethod
    def _valeur(tag, brut):
        if tag in (INTEGER, ENUM) and len(brut) == 4:
            return struct.unpack(">i", brut)[0]
        if tag == BOOLEAN and len(brut) == 1:
            return bool(brut[0])
        if 0x40 <= tag <= 0x4F:
            return brut.decode("utf-8", "replace")
        return ("brut", tag, brut)

    def op(self, nom, defaut=None):
        v = self.groupes.get(T_OPERATION, {}).get(nom)
        return v[0] if v else defaut

    def job(self, nom, defaut=None):
        v = self.groupes.get(T_JOB, {}).get(nom)
        return v[0] if v else defaut

    def demandes(self) -> set[str] | None:
        v = self.groupes.get(T_OPERATION, {}).get("requested-attributes")
        return set(v) if v else None


def _enc_valeur(tag, v) -> bytes:
    if tag in (INTEGER, ENUM):
        return struct.pack(">i", v)
    if tag == BOOLEAN:
        return bytes([1 if v else 0])
    if tag == RANGE:
        return struct.pack(">ii", *v)
    if tag == RESOLUTION:
        return struct.pack(">iib", v[0], v[1], 3)  # 3 = points par pouce
    if tag == NOVALUE:
        return b""
    if isinstance(v, bytes):
        return v
    return str(v).encode("utf-8")


def _enc_attr(tag, nom: str, valeurs) -> bytes:
    if not isinstance(valeurs, list):
        valeurs = [valeurs]
    out = bytearray()
    for n, v in enumerate(valeurs):
        nb = nom.encode() if n == 0 else b""
        if tag == BEGCOL:
            out += bytes([BEGCOL]) + struct.pack(">H", len(nb)) + nb + b"\x00\x00"
            for mnom, (mtag, mval) in v.items():
                mb = mnom.encode()
                out += bytes([MEMBER]) + b"\x00\x00" + struct.pack(">H", len(mb)) + mb
                out += _enc_attr(mtag, "", mval)
            out += bytes([ENDCOL]) + b"\x00\x00\x00\x00"
        else:
            vb = _enc_valeur(tag, v)
            out += bytes([tag]) + struct.pack(">H", len(nb)) + nb + struct.pack(">H", len(vb)) + vb
    return bytes(out)


def reponse_ipp(req: RequeteIPP, statut: int, groupes: list[tuple[int, list]]) -> bytes:
    out = bytearray(req.version + struct.pack(">HI", statut, req.request_id))
    out += bytes([T_OPERATION])
    out += _enc_attr(CHARSET, "attributes-charset", "utf-8")
    out += _enc_attr(LANG, "attributes-natural-language", "en")
    for tag_groupe, attrs in groupes:
        if tag_groupe != T_OPERATION:
            out += bytes([tag_groupe])
        for a in attrs:
            out += _enc_attr(*a)
    out += bytes([T_END])
    return bytes(out)


# ---------------------------------------------------------------------------
# Attributs annoncés (dépendent des capacités du pilote)
# ---------------------------------------------------------------------------

def urf_supported() -> list[str]:
    urf = ["V1.4", "CP1", "W8", "RS300", "IS1", "MT1-2", "OB10"]
    if CAPS["couleur"]:
        urf.insert(3, "SRGB24")
    if CAPS["recto_verso"]:
        urf.append("DM1")
    return urf


def media_col(mot, l, h):
    g, t, d, b = CAPS["marges"]
    return {
        "media-size": (BEGCOL, {"x-dimension": (INTEGER, l), "y-dimension": (INTEGER, h)}),
        "media-bottom-margin": (INTEGER, b), "media-left-margin": (INTEGER, g),
        "media-right-margin": (INTEGER, d), "media-top-margin": (INTEGER, t),
        "media-source": (KEYWORD, "auto"), "media-type": (KEYWORD, "stationery"),
    }


def attributs_imprimante(hote: str) -> list[tuple]:
    uri = f"ipp://{hote}/ipp/print"
    nom, couleur, rv = CONFIG["nom"], CAPS["couleur"], CAPS["recto_verso"]
    g, t, d, b = CAPS["marges"]
    a4 = MEDIAS[0]
    cotes = ["one-sided"] + (["two-sided-long-edge", "two-sided-short-edge"] if rv else [])
    modes = ["auto", "monochrome"] + (["color"] if couleur else [])
    return [
        (URI, "printer-uri-supported", [uri]),
        (KEYWORD, "uri-security-supported", ["none"]),
        (KEYWORD, "uri-authentication-supported", ["none"]),
        (NAME, "printer-name", nom),
        (TEXT, "printer-info", nom),
        (TEXT, "printer-location", ""),
        (TEXT, "printer-make-and-model", CAPS["modele"]),
        (URI, "printer-more-info", f"http://{hote}/"),
        (URI, "printer-uuid", f"urn:uuid:{CONFIG['uuid']}"),
        (TEXT, "printer-device-id",
         f"MFG:{CAPS['fabricant']};MDL:{CAPS['modele']};CMD:PDF,URF,PWGRaster,JPEG;"),
        (ENUM, "printer-state", 3),
        (KEYWORD, "printer-state-reasons", ["none"]),
        (BOOLEAN, "printer-is-accepting-jobs", True),
        (INTEGER, "printer-up-time", int(time.time() - DEMARRAGE) + 1),
        (INTEGER, "printer-config-change-time", 1),
        (INTEGER, "printer-state-change-time", 1),
        (INTEGER, "queued-job-count", file_attente.qsize()),
        (BOOLEAN, "color-supported", couleur),
        (KEYWORD, "ipp-versions-supported", ["1.1", "2.0"]),
        (KEYWORD, "ipp-features-supported", ["airprint-1.7"]),
        (ENUM, "operations-supported", [OP_PRINT_JOB, OP_VALIDATE_JOB, OP_CREATE_JOB, OP_SEND_DOCUMENT,
                                        OP_CANCEL_JOB, OP_GET_JOB_ATTR, OP_GET_JOBS,
                                        OP_GET_PRINTER_ATTR, OP_CLOSE_JOB, OP_IDENTIFY]),
        (CHARSET, "charset-configured", "utf-8"),
        (CHARSET, "charset-supported", ["utf-8"]),
        (LANG, "natural-language-configured", "en"),
        (LANG, "generated-natural-language-supported", ["en", "fr"]),
        (MIME, "document-format-default", "application/octet-stream"),
        (MIME, "document-format-supported", FORMATS),
        (KEYWORD, "compression-supported", ["none"]),
        (KEYWORD, "pdl-override-supported", "attempted"),
        (BOOLEAN, "multiple-document-jobs-supported", False),
        (KEYWORD, "multiple-document-handling-supported",
         ["separate-documents-uncollated-copies", "separate-documents-collated-copies"]),
        (KEYWORD, "job-creation-attributes-supported",
         ["copies", "media", "media-col", "orientation-requested", "print-color-mode",
          "print-quality", "sides", "print-scaling", "output-bin"]),
        (INTEGER, "copies-default", 1),
        (RANGE, "copies-supported", (1, 99)),
        (KEYWORD, "media-default", a4[0]),
        (KEYWORD, "media-supported", [m[0] for m in MEDIAS]),
        (KEYWORD, "media-ready", [a4[0]]),
        (BEGCOL, "media-col-default", media_col(*a4)),
        (BEGCOL, "media-col-ready", [media_col(*a4)]),
        (BEGCOL, "media-col-database", [media_col(*m) for m in MEDIAS]),
        (KEYWORD, "media-col-supported",
         ["media-size", "media-bottom-margin", "media-left-margin", "media-right-margin",
          "media-top-margin", "media-source", "media-type"]),
        (BEGCOL, "media-size-supported",
         [{"x-dimension": (INTEGER, m[1]), "y-dimension": (INTEGER, m[2])} for m in MEDIAS]),
        (INTEGER, "media-bottom-margin-supported", [b]),
        (INTEGER, "media-left-margin-supported", [g]),
        (INTEGER, "media-right-margin-supported", [d]),
        (INTEGER, "media-top-margin-supported", [t]),
        (KEYWORD, "media-source-supported", ["auto"]),
        (KEYWORD, "media-type-supported", ["stationery", "stationery-heavyweight", "photographic"]),
        (KEYWORD, "sides-default", "one-sided"),
        (KEYWORD, "sides-supported", cotes),
        (ENUM, "orientation-requested-default", 3),
        (ENUM, "orientation-requested-supported", [3, 4, 5, 6]),
        (KEYWORD, "print-color-mode-default", "auto" if couleur else "monochrome"),
        (KEYWORD, "print-color-mode-supported", modes),
        (KEYWORD, "output-mode-supported", ["monochrome"] + (["color"] if couleur else [])),
        (ENUM, "print-quality-default", 4),
        (ENUM, "print-quality-supported", [3, 4, 5]),
        (KEYWORD, "print-scaling-default", "auto"),
        (KEYWORD, "print-scaling-supported", ["auto", "auto-fit", "fill", "fit", "none"]),
        (KEYWORD, "output-bin-default", "face-down"),
        (KEYWORD, "output-bin-supported", ["face-down"]),
        (RESOLUTION, "printer-resolution-default", (300, 300)),
        (RESOLUTION, "printer-resolution-supported", [(300, 300)]),
        (RESOLUTION, "pwg-raster-document-resolution-supported", [(300, 300)]),
        (KEYWORD, "pwg-raster-document-type-supported", ["sgray_8"] + (["srgb_8"] if couleur else [])),
        (KEYWORD, "pwg-raster-document-sheet-back", "normal"),
        (KEYWORD, "urf-supported", urf_supported()),
        (KEYWORD, "which-jobs-supported", ["completed", "not-completed"]),
        (BOOLEAN, "job-ids-supported", True),
        (KEYWORD, "identify-actions-supported", ["display"]),
        (KEYWORD, "printer-kind", ["document", "photo"]),
        (BOOLEAN, "page-ranges-supported", False),
    ]


def filtrer(attrs, demandes):
    if not demandes or demandes & {"all", "printer-description", "job-template"}:
        return attrs
    return [a for a in attrs if a[1] in demandes]


# ---------------------------------------------------------------------------
# Travaux d'impression
# ---------------------------------------------------------------------------

class Travail:
    compteur = itertools.count(1)

    def __init__(self, nom, utilisateur, copies, format_, source, couleur, cotes):
        self.id = next(Travail.compteur)
        self.nom = nom or "Document"
        self.utilisateur = utilisateur or "?"
        self.copies = copies
        self.format = format_
        self.source = source
        self.couleur = couleur
        self.cotes = cotes
        self.etat = 3          # 3 en attente, 4 attend le document, 5 en cours, 7 annulé, 8 erreur, 9 terminé
        self.raison = "none"
        self.document: bytes | None = None
        self.cree = int(time.time() - DEMARRAGE) + 1
        self.fini = 0
        self.pages = 0
        self.erreur = ""
        self.heure = dt.datetime.now()
        self.archive = ""      # chemin de la copie gardée, s'il y en a une

    def attributs(self, hote: str):
        return [
            (INTEGER, "job-id", self.id),
            (URI, "job-uri", f"ipp://{hote}/ipp/print/{self.id}"),
            (URI, "job-printer-uri", f"ipp://{hote}/ipp/print"),
            (NAME, "job-name", self.nom),
            (NAME, "job-originating-user-name", self.utilisateur),
            (ENUM, "job-state", self.etat),
            (KEYWORD, "job-state-reasons", [self.raison]),
            (TEXT, "job-state-message", self.erreur or {3: "Pending", 4: "Waiting for document",
                                                         5: "Printing", 7: "Canceled", 8: "Error",
                                                         9: "Completed"}[self.etat]),
            (INTEGER, "time-at-creation", self.cree),
            (INTEGER, "time-at-processing", self.cree) if self.etat >= 5 else (NOVALUE, "time-at-processing", ""),
            (INTEGER, "time-at-completed", self.fini) if self.fini else (NOVALUE, "time-at-completed", ""),
            (INTEGER, "job-printer-up-time", int(time.time() - DEMARRAGE) + 1),
            (INTEGER, "job-impressions-completed", self.pages),
            (INTEGER, "copies", self.copies),
        ]


travaux: dict[int, Travail] = {}
verrou = threading.Lock()
file_attente: "queue.Queue[Travail]" = queue.Queue()


def ajouter_travail(t: Travail):
    with verrou:
        travaux[t.id] = t
        for vieux in sorted(travaux)[:-50]:
            travaux.pop(vieux, None)


def lister_travaux() -> list[Travail]:
    with verrou:
        return sorted(travaux.values(), key=lambda t: -t.id)


# ---------------------------------------------------------------------------
# Conversion des documents en pages (images PIL)
# ---------------------------------------------------------------------------

def detecter_format(donnees: bytes, annonce: str) -> str:
    if donnees[:4] == b"%PDF":
        return "application/pdf"
    if donnees[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if donnees[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if donnees[:8] == b"UNIRAST\x00":
        return "image/urf"
    if donnees[:4] == b"RaS2":
        return "image/pwg-raster"
    return annonce


def _decoder_lignes(flux: memoryview, pos: int, largeur: int, hauteur: int, octets_px: int, blanc: bytes):
    """Décompression commune URF / PWG : répétition de lignes + RLE de pixels."""
    taille_ligne = largeur * octets_px
    sortie = bytearray()
    y = 0
    while y < hauteur:
        repet = flux[pos] + 1
        pos += 1
        ligne = bytearray()
        while len(ligne) < taille_ligne:
            c = flux[pos]
            pos += 1
            if c == 0x80:
                ligne += blanc * ((taille_ligne - len(ligne)) // octets_px)
            elif c < 0x80:
                ligne += bytes(flux[pos:pos + octets_px]) * (c + 1)
                pos += octets_px
            else:
                n = (257 - c) * octets_px
                ligne += flux[pos:pos + n]
                pos += n
        ligne = ligne[:taille_ligne]
        repet = min(repet, hauteur - y)
        sortie += ligne * repet
        y += repet
    return sortie, pos


def pages_urf(donnees: bytes, couleur: bool):
    flux = memoryview(donnees)
    nb_pages = struct.unpack(">I", donnees[8:12])[0]
    pos = 12
    for _ in range(nb_pages or 10_000):
        if pos + 32 > len(donnees):
            break
        bpp = donnees[pos]
        largeur, hauteur = struct.unpack(">II", donnees[pos + 12:pos + 20])
        pos += 32
        octets_px = bpp // 8
        mode = {1: "L", 3: "RGB", 4: "CMYK"}[octets_px]
        blanc = b"\xff" * octets_px if mode != "CMYK" else b"\x00" * 4
        brut, pos = _decoder_lignes(flux, pos, largeur, hauteur, octets_px, blanc)
        yield Image.frombytes(mode, (largeur, hauteur), bytes(brut))


def pages_pwg(donnees: bytes, couleur: bool):
    flux = memoryview(donnees)
    pos = 4
    while pos + 1796 <= len(donnees):
        h = donnees[pos:pos + 1796]
        largeur, hauteur = struct.unpack(">II", h[372:380])
        bpp, = struct.unpack(">I", h[388:392])
        espace, = struct.unpack(">I", h[400:404])
        pos += 1796
        octets_px = max(1, bpp // 8)
        mode = {1: "L", 3: "RGB", 4: "CMYK"}[octets_px]
        noir = espace == 3  # espace « black » : 0 = blanc
        blanc = (b"\x00" if noir else b"\xff") * octets_px if mode != "CMYK" else b"\x00" * 4
        brut, pos = _decoder_lignes(flux, pos, largeur, hauteur, octets_px, blanc)
        img = Image.frombytes(mode, (largeur, hauteur), bytes(brut))
        if noir:
            img = Image.eval(img, lambda v: 255 - v)
        yield img


def pages_pdf(donnees: bytes, couleur: bool):
    pdf = pdfium.PdfDocument(donnees)
    try:
        for i in range(len(pdf)):
            page = pdf[i]
            img = page.render(scale=CONFIG["dpi"] / 72, grayscale=not couleur).to_pil()
            page.close()
            yield img
    finally:
        pdf.close()


def pages_document(donnees: bytes, format_: str, couleur: bool):
    format_ = detecter_format(donnees, format_)
    if format_ == "application/pdf":
        return pages_pdf(donnees, couleur)
    if format_ in ("image/jpeg", "image/png"):
        img = Image.open(io.BytesIO(donnees))
        img.load()
        return iter([img])
    if format_ == "image/urf":
        return pages_urf(donnees, couleur)
    if format_ == "image/pwg-raster":
        return pages_pwg(donnees, couleur)
    raise ValueError(f"format non pris en charge : {format_}")


# ---------------------------------------------------------------------------
# Envoi à l'imprimante Windows
# ---------------------------------------------------------------------------

def _creer_dc(t: Travail):
    """Contexte d'impression avec les réglages du travail (couleur, recto-verso)."""
    imprimante = CONFIG["imprimante"]
    dm = None
    try:
        h = win32print.OpenPrinter(imprimante)
        try:
            dm = win32print.GetPrinter(h, 2)["pDevMode"]
        finally:
            win32print.ClosePrinter(h)
    except Exception:  # noqa: BLE001
        dm = None
    if dm is not None:
        dm.Orientation = 1
        dm.Copies = 1
        dm.Fields |= DM_ORIENTATION | DM_COPIES
        if CAPS["couleur"]:
            dm.Color = 2 if t.couleur else 1
            dm.Fields |= DM_COLOR
        if CAPS["recto_verso"]:
            dm.Duplex = {"two-sided-long-edge": 2, "two-sided-short-edge": 3}.get(t.cotes, 1)
            dm.Fields |= DM_DUPLEX
        try:
            return win32ui.CreateDCFromHandle(win32gui.CreateDC("WINSPOOL", imprimante, dm))
        except Exception:  # noqa: BLE001
            pass
    dc = win32ui.CreateDC()
    dc.CreatePrinterDC(imprimante)
    return dc


# ---------------------------------------------------------------------------
# Copie des documents reçus (option « Garder une copie »)
# ---------------------------------------------------------------------------

EXTENSIONS = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}


def nom_de_fichier(nom: str) -> str:
    """Nom de document reçu du téléphone -> nom de fichier Windows valide, sans extension."""
    nom = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nom or "")
    nom = re.sub(r"\.(pdf|jpe?g|png|heic|docx?|xlsx?|pptx?|txt|html?)$", "", nom.strip(), flags=re.I)
    return nom.strip(" .")[:100] or "Document"


def archiver(t: Travail, pages: list | None) -> Path:
    """Enregistre le document dans le dossier d'archive. Les PDF et les photos sont gardés
    tels quels ; les images « raster » envoyées par iOS / Android sont réunies en un PDF."""
    dossier = Path(CONFIG["archive"])
    dossier.mkdir(parents=True, exist_ok=True)
    format_ = detecter_format(t.document, t.format)
    if format_ in EXTENSIONS:
        ext, donnees = EXTENSIONS[format_], t.document
    else:
        if not pages:
            raise ValueError("aucune page à enregistrer")
        images = [p.convert("RGB") if p.mode not in ("L", "RGB") else p for p in pages]
        tampon = io.BytesIO()
        images[0].save(tampon, "PDF", save_all=True, append_images=images[1:], resolution=CONFIG["dpi"])
        ext, donnees = ".pdf", tampon.getvalue()
    base = f"{t.heure:%Y-%m-%d %H-%M-%S} - {nom_de_fichier(t.nom)}"
    chemin = dossier / (base + ext)
    n = 2
    while chemin.exists():
        chemin = dossier / f"{base} ({n}){ext}"
        n += 1
    temporaire = chemin.with_name(chemin.name + ".part")
    temporaire.write_bytes(donnees)
    temporaire.replace(chemin)
    return chemin


def imprimer(t: Travail, pages: list | None = None):
    if pages is None:
        pages = list(pages_document(t.document, t.format, t.couleur))
    if not pages:
        raise ValueError("document vide")
    recto_verso = CAPS["recto_verso"] and t.cotes != "one-sided"
    dc = _creer_dc(t)
    try:
        zone_l, zone_h = dc.GetDeviceCaps(HORZRES), dc.GetDeviceCaps(VERTRES)
        if CONFIG["sortie_test"]:
            dc.StartDoc(t.nom, CONFIG["sortie_test"])
        else:
            dc.StartDoc(t.nom)
        for copie in range(t.copies):
            sequence = list(pages)
            if recto_verso and len(sequence) % 2 and copie < t.copies - 1:
                sequence.append(None)  # page blanche : chaque copie commence sur une nouvelle feuille
            for img in sequence:
                dc.StartPage()
                if img is not None:
                    if not t.couleur or img.mode not in ("L", "RGB"):
                        img = img.convert("L" if not t.couleur else "RGB")
                    if (img.width > img.height) != (zone_l > zone_h):
                        img = img.rotate(90, expand=True)
                    ratio = min(zone_l / img.width, zone_h / img.height)
                    l, h = int(img.width * ratio), int(img.height * ratio)
                    x, y = (zone_l - l) // 2, (zone_h - h) // 2
                    ImageWin.Dib(img).draw(dc.GetHandleOutput(), (x, y, x + l, y + h))
                    t.pages += 1
                dc.EndPage()
        dc.EndDoc()
    finally:
        dc.DeleteDC()


def ouvrier():
    while True:
        t = file_attente.get()
        if t.etat == 7:
            continue
        t.etat, t.raison = 5, "job-printing"
        try:
            pages = list(pages_document(t.document, t.format, t.couleur))
            if CONFIG["archive"]:
                try:
                    t.archive = str(archiver(t, pages))
                    journal(f"Copie gardée : {t.archive}")
                except Exception as e:  # noqa: BLE001  (la copie ne doit jamais empêcher l'impression)
                    journal(f"ERR  copie de « {t.nom} » impossible : {e}")
            imprimer(t, pages)
            t.etat, t.raison = 9, "job-completed-successfully"
            journal(f"OK   « {t.nom} » : {t.pages} page(s) ({t.source})")
        except Exception as e:  # noqa: BLE001
            t.etat, t.raison, t.erreur = 8, "aborted-by-system", str(e)[:200]
            journal(f"ERR  « {t.nom} » : {e}")
        finally:
            t.fini = int(time.time() - DEMARRAGE) + 1
            t.document = None


_ouvrier_lance = threading.Event()


def lancer_ouvrier():
    if not _ouvrier_lance.is_set():
        _ouvrier_lance.set()
        threading.Thread(target=ouvrier, daemon=True, name="ouvrier-impression").start()


# ---------------------------------------------------------------------------
# Traitement des opérations IPP
# ---------------------------------------------------------------------------

def _nouveau_travail(req: RequeteIPP, format_: str, client: str) -> Travail:
    copies = req.job("copies", 1)
    copies = max(1, min(99, copies if isinstance(copies, int) else 1))
    mode = req.job("print-color-mode", "auto")
    couleur = CAPS["couleur"] and mode != "monochrome"
    cotes = req.job("sides", "one-sided")
    return Travail(req.op("job-name") or req.op("document-name"), req.op("requesting-user-name"),
                   copies, format_, client, couleur, cotes)


def traiter_ipp(req: RequeteIPP, hote: str, client: str) -> bytes:
    op = req.operation

    if op == OP_GET_PRINTER_ATTR:
        return reponse_ipp(req, OK, [(T_PRINTER, filtrer(attributs_imprimante(hote), req.demandes()))])

    if op in (OP_PRINT_JOB, OP_VALIDATE_JOB, OP_CREATE_JOB):
        format_ = req.op("document-format", "application/octet-stream")
        if format_ not in FORMATS:
            return reponse_ipp(req, ERR_FORMAT, [(T_OPERATION, [(TEXT, "status-message",
                                                                 f"unsupported format {format_}")])])
        if op == OP_VALIDATE_JOB:
            return reponse_ipp(req, OK, [])
        t = _nouveau_travail(req, format_, client)
        ajouter_travail(t)
        if op == OP_PRINT_JOB:
            t.document = req.document
            file_attente.put(t)
            journal(f"Reçu « {t.nom} » de {t.utilisateur} ({client}), {len(req.document) // 1024} Ko, "
                    f"{format_}, {t.copies} copie(s)")
        else:
            t.etat, t.raison = 4, "job-incoming"
        return reponse_ipp(req, OK, [(T_JOB, [a for a in t.attributs(hote)
                                              if a[1] in ("job-id", "job-uri", "job-state",
                                                          "job-state-reasons", "job-state-message")])])

    if op in (OP_SEND_DOCUMENT, OP_GET_JOB_ATTR, OP_CANCEL_JOB, OP_CLOSE_JOB):
        job_id = req.op("job-id")
        if job_id is None:
            fin = str(req.op("job-uri", "")).rsplit("/", 1)[-1]
            job_id = int(fin) if fin.isdigit() else None
        with verrou:
            t = travaux.get(job_id)
        if t is None:
            return reponse_ipp(req, ERR_NOT_FOUND, [])
        if op == OP_SEND_DOCUMENT:
            if t.etat != 4:
                return reponse_ipp(req, ERR_NOT_POSSIBLE, [])
            fmt = req.op("document-format")
            if fmt:
                t.format = fmt
            t.document = req.document
            t.etat, t.raison = 3, "none"
            file_attente.put(t)
            journal(f"Reçu « {t.nom} » de {t.utilisateur} ({client}), {len(req.document) // 1024} Ko, "
                    f"{t.format}, {t.copies} copie(s)")
        elif op == OP_CANCEL_JOB:
            if t.etat >= 7:
                return reponse_ipp(req, ERR_NOT_POSSIBLE, [])
            t.etat, t.raison = 7, "job-canceled-by-user"
            journal(f"Annulé « {t.nom} »")
            return reponse_ipp(req, OK, [])
        elif op == OP_CLOSE_JOB:
            return reponse_ipp(req, OK, [])
        return reponse_ipp(req, OK, [(T_JOB, filtrer(t.attributs(hote), req.demandes()))])

    if op == OP_GET_JOBS:
        quels = req.op("which-jobs", "not-completed")
        liste = lister_travaux()
        if quels != "all":
            liste = [t for t in liste if (t.etat >= 7) == (quels == "completed")]
        demandes = req.demandes() or {"job-id", "job-uri"}
        return reponse_ipp(req, OK, [(T_JOB, filtrer(t.attributs(hote), demandes)) for t in liste])

    if op == OP_IDENTIFY:
        journal("Un appareil demande à identifier l'imprimante")
        return reponse_ipp(req, OK, [])

    return reponse_ipp(req, ERR_OP, [])


# ---------------------------------------------------------------------------
# Serveur HTTP (IPP passe par HTTP POST)
# ---------------------------------------------------------------------------

class Gestionnaire(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"USB-AirPrint/{VERSION} IPP/2.0"

    def log_message(self, fmt, *args):
        pass

    def lire_corps(self) -> bytes:
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            morceaux = []
            while True:
                taille = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if taille == 0:
                    while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                        pass
                    break
                morceaux.append(self.rfile.read(taille))
                self.rfile.readline()
            return b"".join(morceaux)
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def repondre(self, code: int, corps: bytes, type_: str):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def hote(self) -> str:
        return self.headers.get("Host") or f"{CONFIG['ip']}:{CONFIG['port']}"

    def do_POST(self):
        corps = self.lire_corps()
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/ipp":
            return self.repondre(400, b"", "text/plain")
        try:
            req = RequeteIPP(corps)
        except Exception as e:  # noqa: BLE001
            journal(f"Requête IPP invalide de {self.client_address[0]} : {e}")
            return self.repondre(400, b"", "text/plain")
        try:
            rep = traiter_ipp(req, self.hote(), self.client_address[0])
        except Exception as e:  # noqa: BLE001
            journal(f"Erreur interne : {e!r}")
            rep = reponse_ipp(req, ERR_INTERNAL, [])
        self.repondre(200, rep, "application/ipp")

    def do_GET(self):
        page = (f"<!doctype html><meta charset=utf-8><title>{CONFIG['nom']}</title>"
                f"<body style='font-family:system-ui;padding:2rem'><h1>{CONFIG['nom']}</h1>"
                f"<p>USB AirPrint {VERSION} — {CONFIG['imprimante']}</p>")
        self.repondre(200, page.encode(), "text/html; charset=utf-8")


# ---------------------------------------------------------------------------
# Annonce Bonjour / mDNS
# ---------------------------------------------------------------------------

def annoncer() -> Zeroconf:
    ip, port, nom = CONFIG["ip"], CONFIG["port"], CONFIG["nom"]
    hote_mdns = "usb-airprint-" + "".join(c if c.isalnum() else "-" for c in socket.gethostname().lower()) + ".local."
    txt = {
        "txtvers": "1", "qtotal": "1", "rp": "ipp/print",
        "ty": CAPS["modele"], "product": f"({CAPS['modele']})", "note": "",
        "adminurl": f"http://{ip}:{port}/",
        "pdl": ",".join(f for f in FORMATS if f != "application/octet-stream"),
        "URF": ",".join(urf_supported()), "UUID": CONFIG["uuid"],
        "Color": "T" if CAPS["couleur"] else "F", "Duplex": "T" if CAPS["recto_verso"] else "F",
        "Copies": "T", "Collate": "F", "Fax": "F", "Scan": "F",
        "kind": "document,photo", "PaperMax": "legal-A4", "priority": "0",
        "usb_MFG": CAPS["fabricant"], "usb_MDL": CAPS["modele"], "air": "none",
        "mopria-certified": "1.3", "print_wfds": "T", "printer-state": "3",
    }
    zc = Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
    adresses = [socket.inet_aton(ip)]
    info = ServiceInfo("_ipp._tcp.local.", f"{nom}._ipp._tcp.local.", addresses=adresses,
                       port=port, properties=txt, server=hote_mdns)
    zc.register_service(info, allow_name_change=True)
    # Sous-types DNS-SD : « _universal » est exigé par iOS pour AirPrint.
    # zeroconf ne les gère pas : on ajoute à son registre une fiche dont le PTR
    # part du sous-type et pointe vers la même instance.
    for sous_type in ("_universal._sub._ipp._tcp.local.", "_print._sub._ipp._tcp.local."):
        proxy = ServiceInfo(sous_type, info.name, addresses=adresses, port=port,
                            properties=txt, server=hote_mdns)
        zc.registry.types.setdefault(sous_type, {})[info.key] = proxy
    # Annonce LPD « vide » (port 0) : recommandée par la spécification AirPrint.
    zc.register_service(ServiceInfo("_printer._tcp.local.", f"{nom}._printer._tcp.local.",
                                    addresses=adresses, port=0, properties={"txtvers": "1"},
                                    server=hote_mdns), allow_name_change=True)
    return zc


def ip_locale() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 80))  # aucune donnée envoyée : sert à choisir l'interface réseau
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ---------------------------------------------------------------------------
# Service démarrable / arrêtable (utilisé par l'interface graphique)
# ---------------------------------------------------------------------------

class Service:
    def __init__(self):
        self.httpd: ThreadingHTTPServer | None = None
        self.zc: Zeroconf | None = None

    @property
    def actif(self) -> bool:
        return self.httpd is not None

    def demarrer(self, imprimante: str, nom: str = "", port: int = 631, ip: str = "", annonce: bool = True):
        self.arreter()
        CONFIG["imprimante"] = imprimante
        CONFIG["nom"] = (nom or imprimante)[:60]
        CONFIG["port"] = port
        CONFIG["ip"] = ip or ip_locale()
        CONFIG["uuid"] = str(uuid.uuid5(uuid.NAMESPACE_DNS, socket.gethostname() + imprimante))
        CAPS.update(capacites(imprimante))
        lancer_ouvrier()
        httpd = ThreadingHTTPServer(("0.0.0.0", port), Gestionnaire)  # OSError si le port est pris
        httpd.daemon_threads = True
        threading.Thread(target=httpd.serve_forever, daemon=True, name="serveur-ipp").start()
        self.httpd = httpd
        try:
            if annonce:
                self.zc = annoncer()
        except Exception:
            self.arreter()
            raise
        journal(f"Démarré : « {CONFIG['nom']} » → {imprimante} "
                f"(couleur={'oui' if CAPS['couleur'] else 'non'}, "
                f"recto-verso={'oui' if CAPS['recto_verso'] else 'non'}) sur {CONFIG['ip']}:{port}")

    def arreter(self):
        if self.zc:
            try:
                self.zc.unregister_all_services()
                self.zc.close()
            except Exception:  # noqa: BLE001
                pass
            self.zc = None
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
            journal("Arrêté")


# ---------------------------------------------------------------------------

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Serveur AirPrint / Mopria pour imprimante Windows")
    ap.add_argument("--imprimante", default="", help="imprimante Windows (défaut : imprimante physique)")
    ap.add_argument("--nom", default="", help="nom affiché sur les téléphones")
    ap.add_argument("--port", type=int, default=631)
    ap.add_argument("--ip", default="", help="adresse IP à utiliser (défaut : automatique)")
    ap.add_argument("--sortie-test", default="", help="(tests) écrire le travail dans ce fichier")
    ap.add_argument("--sans-annonce", action="store_true", help="(tests) ne pas annoncer en mDNS")
    args = ap.parse_args()
    CONFIG["sortie_test"] = args.sortie_test
    service = Service()
    service.demarrer(args.imprimante or choisir_imprimante(), args.nom, args.port, args.ip, not args.sans_annonce)
    print(f" Imprimante : {CONFIG['imprimante']}  |  Nom : {CONFIG['nom']}  |  ipp://{CONFIG['ip']}:{args.port}/ipp/print")
    print(" Ctrl+C pour arrêter.", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        service.arreter()


if __name__ == "__main__":
    main()
