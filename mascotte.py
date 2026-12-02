"""Mascotte de Crescendo : UN bricoleur dessiné en vectoriel, toujours le même (Philippe, 2 déc. 2026).

Ce fichier est la source de vérité du personnage : mêmes formes, mêmes couleurs, à chaque vidéo.
On change seulement l'expression (yeux, sourcils, bouche) et la pose des bras.
Personnage original : PAS Bob le bricoleur (pas de casque jaune + salopette bleue + chemise à carreaux).

    python3 mascotte.py planche  →  propositions/planche.html (3 propositions × 3 expressions)
"""
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
CONTOUR = "#1B1B1F"

# Trois propositions : Philippe en choisit UNE, puis on fige MODELE.
PROPOSITIONS = {
    "A": {"nom": "Gus", "peau": "#F2C29B", "cheveux": "#5A3A22", "chapeau": "tuque", "chapeau_c": "#F97316",
          "haut": "#1E3A5F", "haut2": "#0EA5E9", "bas": "#6B7280", "bottes": "#3F2A1C", "barbe": "moustache",
          "ventre": 1.12, "taille": 1.0, "lunettes": False},
    "B": {"nom": "Rémi", "peau": "#E8B48C", "cheveux": "#2B2B2B", "chapeau": "casquette", "chapeau_c": "#0EA5E9",
          "haut": "#3F6B3A", "haut2": "#F5F5F4", "bas": "#2F3A4A", "bottes": "#7C4A1E", "barbe": "courte",
          "ventre": 0.95, "taille": 1.08, "lunettes": True},
    "C": {"nom": "Big Lou", "peau": "#C98B62", "cheveux": "#1F1A17", "chapeau": "bandana", "chapeau_c": "#DC2626",
          "haut": "#4B5563", "haut2": "#FACC15", "bas": "#1F2937", "bottes": "#111827", "barbe": "pleine",
          "ventre": 1.25, "taille": 0.96, "lunettes": False},
}

EXPRESSIONS = {
    "content": {"yeux": "ouverts", "sourcils": 0, "bouche": "sourire"},
    "choque": {"yeux": "grands", "sourcils": -10, "bouche": "o"},
    "rire": {"yeux": "plisses", "sourcils": 4, "bouche": "rire"},
    "decu": {"yeux": "ouverts", "sourcils": 8, "bouche": "plat"},
}
POSES = {"repos": (20, -20), "salut": (20, -150), "pouce": (-60, -20), "choc": (-140, -140)}


def bras(x, y, angle, c, droite, pouce=False):
    """Un bras (manche + main) qui pivote à l'épaule (x, y)."""
    s = 1 if droite else -1
    main = (f'<circle cx="0" cy="118" r="17" fill="{c["peau"]}" stroke="{CONTOUR}" stroke-width="5"/>'
            + (f'<rect x="-6" y="88" width="12" height="22" rx="6" fill="{c["peau"]}" stroke="{CONTOUR}" stroke-width="4"/>' if pouce else ""))
    return (f'<g transform="translate({x},{y}) rotate({angle * s})">'
            f'<rect x="-17" y="-6" width="34" height="112" rx="17" fill="{c["haut"]}" stroke="{CONTOUR}" stroke-width="5"/>'
            f'{main}</g>')


def tete(c, e, cx=200, cy=170):
    o = []
    o.append(f'<ellipse cx="{cx - 72}" cy="{cy + 8}" rx="14" ry="20" fill="{c["peau"]}" stroke="{CONTOUR}" stroke-width="5"/>')
    o.append(f'<ellipse cx="{cx + 72}" cy="{cy + 8}" rx="14" ry="20" fill="{c["peau"]}" stroke="{CONTOUR}" stroke-width="5"/>')
    o.append(f'<ellipse cx="{cx}" cy="{cy}" rx="74" ry="80" fill="{c["peau"]}" stroke="{CONTOUR}" stroke-width="6"/>')
    # Barbe
    if c["barbe"] == "pleine":
        o.append(f'<path d="M{cx-70},{cy+5} Q{cx-60},{cy+105} {cx},{cy+110} Q{cx+60},{cy+105} {cx+70},{cy+5} '
                 f'Q{cx+40},{cy+45} {cx},{cy+42} Q{cx-40},{cy+45} {cx-70},{cy+5} Z" fill="{c["cheveux"]}" stroke="{CONTOUR}" stroke-width="5"/>')
    elif c["barbe"] == "courte":
        o.append(f'<path d="M{cx-66},{cy+15} Q{cx-50},{cy+85} {cx},{cy+88} Q{cx+50},{cy+85} {cx+66},{cy+15} '
                 f'Q{cx+40},{cy+50} {cx},{cy+50} Q{cx-40},{cy+50} {cx-66},{cy+15} Z" fill="{c["cheveux"]}" opacity="0.55"/>')
    # Yeux
    ey = cy - 8
    for dx in (-28, 28):
        if e["yeux"] == "plisses":
            o.append(f'<path d="M{cx+dx-12},{ey+2} Q{cx+dx},{ey-12} {cx+dx+12},{ey+2}" fill="none" stroke="{CONTOUR}" stroke-width="6" stroke-linecap="round"/>')
        else:
            r = 15 if e["yeux"] == "grands" else 11
            o.append(f'<ellipse cx="{cx+dx}" cy="{ey}" rx="{r}" ry="{r+3}" fill="#fff" stroke="{CONTOUR}" stroke-width="4"/>')
            o.append(f'<circle cx="{cx+dx+2}" cy="{ey+2}" r="{r*0.5:.0f}" fill="{CONTOUR}"/>')
            o.append(f'<circle cx="{cx+dx+5}" cy="{ey-3}" r="2.5" fill="#fff"/>')
    if c["lunettes"]:
        for dx in (-28, 28):
            o.append(f'<circle cx="{cx+dx}" cy="{ey}" r="22" fill="none" stroke="{CONTOUR}" stroke-width="5"/>')
        o.append(f'<line x1="{cx-6}" y1="{ey}" x2="{cx+6}" y2="{ey}" stroke="{CONTOUR}" stroke-width="5"/>')
    # Sourcils (positif = penchés vers le centre, l'air triste/fâché)
    b = e["sourcils"]
    o.append(f'<path d="M{cx-44},{ey-30+b*0.3} L{cx-14},{ey-30-b}" stroke="{c["cheveux"]}" stroke-width="9" stroke-linecap="round"/>')
    o.append(f'<path d="M{cx+14},{ey-30-b} L{cx+44},{ey-30+b*0.3}" stroke="{c["cheveux"]}" stroke-width="9" stroke-linecap="round"/>')
    # Nez
    o.append(f'<ellipse cx="{cx}" cy="{cy+18}" rx="14" ry="11" fill="{c["peau"]}" stroke="{CONTOUR}" stroke-width="4" filter="brightness(0.9)"/>')
    # Moustache
    if c["barbe"] in ("moustache", "pleine"):
        o.append(f'<path d="M{cx-36},{cy+40} Q{cx-18},{cy+22} {cx},{cy+34} Q{cx+18},{cy+22} {cx+36},{cy+40} Q{cx+18},{cy+46} {cx},{cy+40} Q{cx-18},{cy+46} {cx-36},{cy+40} Z" '
                 f'fill="{c["cheveux"]}" stroke="{CONTOUR}" stroke-width="4"/>')
    # Bouche
    my = cy + 54
    if e["bouche"] == "sourire":
        o.append(f'<path d="M{cx-22},{my} Q{cx},{my+20} {cx+22},{my}" fill="none" stroke="{CONTOUR}" stroke-width="6" stroke-linecap="round"/>')
    elif e["bouche"] == "rire":
        o.append(f'<path d="M{cx-26},{my-4} Q{cx},{my+34} {cx+26},{my-4} Z" fill="#7F1D1D" stroke="{CONTOUR}" stroke-width="5"/>')
    elif e["bouche"] == "o":
        o.append(f'<ellipse cx="{cx}" cy="{my+6}" rx="12" ry="16" fill="#7F1D1D" stroke="{CONTOUR}" stroke-width="5"/>')
    else:
        o.append(f'<line x1="{cx-18}" y1="{my+4}" x2="{cx+18}" y2="{my+4}" stroke="{CONTOUR}" stroke-width="6" stroke-linecap="round"/>')
    # Couvre-chef
    k = c["chapeau_c"]
    if c["chapeau"] == "tuque":
        o.append(f'<path d="M{cx-78},{cy-38} Q{cx-80},{cy-130} {cx},{cy-132} Q{cx+80},{cy-130} {cx+78},{cy-38} Z" fill="{k}" stroke="{CONTOUR}" stroke-width="6"/>')
        o.append(f'<rect x="{cx-84}" y="{cy-52}" width="168" height="30" rx="12" fill="{k}" stroke="{CONTOUR}" stroke-width="6"/>')
        o.append(f'<circle cx="{cx}" cy="{cy-138}" r="18" fill="{k}" stroke="{CONTOUR}" stroke-width="5"/>')
    elif c["chapeau"] == "casquette":
        o.append(f'<path d="M{cx-76},{cy-30} Q{cx-74},{cy-118} {cx},{cy-118} Q{cx+74},{cy-118} {cx+76},{cy-30} Z" fill="{k}" stroke="{CONTOUR}" stroke-width="6"/>')
        o.append(f'<path d="M{cx-10},{cy-36} Q{cx+70},{cy-50} {cx+122},{cy-28} Q{cx+70},{cy-18} {cx-10},{cy-26} Z" fill="{k}" stroke="{CONTOUR}" stroke-width="6"/>')
        o.append(f'<circle cx="{cx}" cy="{cy-82}" r="13" fill="#fff" stroke="{CONTOUR}" stroke-width="4"/>')
    elif c["chapeau"] == "bandana":
        o.append(f'<path d="M{cx-76},{cy-30} Q{cx-70},{cy-112} {cx},{cy-112} Q{cx+70},{cy-112} {cx+76},{cy-30} Q{cx},{cy-56} {cx-76},{cy-30} Z" fill="{k}" stroke="{CONTOUR}" stroke-width="6"/>')
        for px, py in ((-30, -80), (10, -92), (40, -66), (-50, -52)):
            o.append(f'<circle cx="{cx+px}" cy="{cy+py}" r="5" fill="#fff"/>')
        o.append(f'<path d="M{cx+70},{cy-44} l34,14 l-10,24 Z" fill="{k}" stroke="{CONTOUR}" stroke-width="5"/>')
    return "".join(o)


def svg(c, expression="content", pose="repos", largeur=400):
    e = EXPRESSIONS[expression]
    ag, ad = POSES[pose]
    v = c["ventre"]
    larg = 118 * v
    corps = [
        # Jambes + bottes
        f'<rect x="150" y="440" width="44" height="120" rx="14" fill="{c["bas"]}" stroke="{CONTOUR}" stroke-width="6"/>',
        f'<rect x="206" y="440" width="44" height="120" rx="14" fill="{c["bas"]}" stroke="{CONTOUR}" stroke-width="6"/>',
        f'<path d="M140,552 h58 v32 h-70 q-4,-32 12,-32 Z" fill="{c["bottes"]}" stroke="{CONTOUR}" stroke-width="6"/>',
        f'<path d="M202,552 h58 q16,0 12,32 h-70 Z" fill="{c["bottes"]}" stroke="{CONTOUR}" stroke-width="6"/>',
        # Bras arrière (gauche) puis corps
        bras(200 - larg + 10, 270, ag, c, False, pose == "pouce"),
        f'<path d="M{200-larg},{262} Q{200-larg-10},{400} {200-larg+16},{458} L{200+larg-16},{458} Q{200+larg+10},{400} {200+larg},{262} '
        f'Q200,{236} {200-larg},{262} Z" fill="{c["haut"]}" stroke="{CONTOUR}" stroke-width="6"/>',
        # Bande de couleur (fermeture / gilet)
        f'<rect x="188" y="250" width="24" height="200" fill="{c["haut2"]}" stroke="{CONTOUR}" stroke-width="4"/>',
        # Ceinture à outils
        f'<rect x="{200-larg+8}" y="410" width="{2*larg-16}" height="30" rx="6" fill="#8B5A2B" stroke="{CONTOUR}" stroke-width="5"/>',
        f'<rect x="{200-larg+20}" y="420" width="38" height="44" rx="6" fill="#A16207" stroke="{CONTOUR}" stroke-width="5"/>',
        f'<rect x="{200+larg-62}" y="420" width="40" height="40" rx="8" fill="#FACC15" stroke="{CONTOUR}" stroke-width="5"/>',
        f'<circle cx="{200+larg-42}" cy="440" r="9" fill="#1F2937"/>',
        f'<rect x="{200-larg+30}" y="392" width="8" height="36" fill="#9CA3AF" stroke="{CONTOUR}" stroke-width="3"/>',
        bras(200 + larg - 10, 270, ad, c, True, pose == "pouce"),
        tete(c, e),
    ]
    h = largeur * 640 / 400
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -10 400 610" width="{largeur}" height="{h:.0f}">'
            + "".join(corps) + "</svg>")


def planche():
    sortie = ICI / "propositions"
    sortie.mkdir(exist_ok=True)
    lignes = []
    for cle, c in PROPOSITIONS.items():
        cases = "".join(f'<div class="case">{svg(c, ex, po, 260)}<p>{ex}</p></div>'
                        for ex, po in (("content", "salut"), ("choque", "choc"), ("rire", "pouce"), ("decu", "repos")))
        lignes.append(f'<section><h2>Proposition {cle} — « {c["nom"]} »</h2><div class="rang">{cases}</div></section>')
    html = ('<html><head><meta charset="utf-8"><style>body{font-family:-apple-system,Helvetica;background:#F4F4F5;margin:30px}'
            'h2{margin:10px 0}.rang{display:flex;gap:18px}.case{background:#fff;border-radius:18px;padding:12px;text-align:center}'
            'p{margin:4px;color:#555}section{margin-bottom:26px}</style></head><body>' + "".join(lignes) + "</body></html>")
    (sortie / "planche.html").write_text(html)
    for cle, c in PROPOSITIONS.items():
        (sortie / f"{cle}.svg").write_text(svg(c, "content", "salut"))
    return sortie / "planche.html"


if __name__ == "__main__":
    if sys.argv[1:] == ["planche"]:
        print(planche())
