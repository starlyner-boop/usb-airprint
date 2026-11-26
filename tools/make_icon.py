"""Génère assets/icon.ico et assets/icon.png (imprimante + ondes réseau)."""
from pathlib import Path

from PIL import Image, ImageDraw

RACINE = Path(__file__).resolve().parent.parent
S = 1024


def dessiner() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # Fond : carré arrondi en dégradé bleu
    fond = Image.new("RGBA", (S, S))
    d = ImageDraw.Draw(fond)
    for y in range(S):
        t = y / S
        d.line([(0, y), (S, y)], fill=(int(59 + (29 - 59) * t), int(130 + (78 - 130) * t), int(246 + (216 - 246) * t)))
    masque = Image.new("L", (S, S), 0)
    ImageDraw.Draw(masque).rounded_rectangle([0, 0, S - 1, S - 1], radius=230, fill=255)
    img.paste(fond, (0, 0), masque)

    d = ImageDraw.Draw(img)
    blanc, bleu = (255, 255, 255, 255), (37, 99, 235, 255)
    # Feuille entrante
    d.rounded_rectangle([330, 250, 694, 470], radius=28, fill=blanc)
    # Corps de l'imprimante
    d.rounded_rectangle([190, 420, 834, 720], radius=70, fill=blanc)
    # Fente + voyant
    d.rounded_rectangle([300, 600, 724, 640], radius=20, fill=bleu)
    d.ellipse([705, 480, 755, 530], fill=(34, 197, 94, 255))
    # Feuille sortante
    d.rounded_rectangle([330, 620, 694, 820], radius=28, fill=blanc)
    for i, y in enumerate((680, 730)):
        d.rounded_rectangle([390, y, 634 - i * 80, y + 22], radius=11, fill=(191, 219, 254, 255))
    # Ondes réseau (en haut à droite)
    cx, cy = 790, 250
    for r, w in ((70, 34), (130, 34), (190, 34)):
        d.arc([cx - r, cy - r, cx + r, cy + r], start=-180 + 45, end=-45 + 45 - 45, fill=blanc, width=w)
    d.ellipse([cx - 24, cy - 24, cx + 24, cy + 24], fill=blanc)
    return img


if __name__ == "__main__":
    (RACINE / "assets").mkdir(exist_ok=True)
    icone = dessiner()
    icone.resize((256, 256), Image.LANCZOS).save(RACINE / "assets" / "icon.png")
    icone.save(RACINE / "assets" / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icônes générées dans", RACINE / "assets")
