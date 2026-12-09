"""Habillages : chaque publication a son propre look (pas un gabarit de marque répété).

Consigne de Phil (1er déc. 2026) : « pas le même template tout le temps, même fond, même police ».
Chaque habillage imite un format natif des réseaux (note iPhone, texto, reçu, tableau noir, post-it,
publication texte, capture annotée, cahier) avec ses propres polices et son propre mouvement en vidéo.

Contenu commun : {"titre": str, "items": [{"t": str, "x": str}], "fin": str}
  - texto : items = [{"de": "client"|"moi", "x": "..."}]
  - recu  : items = [{"t": "Tank", "x": "$750"}], "total": ("What's left", "$350")
Usage : diapos(look, contenu, vertical) → [Image] ; video(look, contenu, sortie_mp4)
"""
import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ICI = Path(__file__).parent

# Polices : celles du dépôt (libres, OFL) d'abord, sinon celles du Mac (aperçus locaux).
POLICES = {
    "ui": ["polices/Inter-var.ttf@Bold", "/System/Library/Fonts/HelveticaNeue.ttc"],
    "ui_r": ["polices/Inter-var.ttf@Regular", "/System/Library/Fonts/HelveticaNeue.ttc"],
    "craie": ["polices/CabinSketch-Bold.ttf", "/System/Library/Fonts/Supplemental/Chalkduster.ttf"],
    "marqueur": ["polices/PermanentMarker-Regular.ttf", "/System/Library/Fonts/MarkerFelt.ttc"],
    "main": ["polices/Caveat-var.ttf@Bold", "/System/Library/Fonts/Noteworthy.ttc"],
    "machine": ["polices/CourierPrime-Bold.ttf", "/System/Library/Fonts/Supplemental/Courier New Bold.ttf"],
    "machine_r": ["polices/CourierPrime-Regular.ttf", "/System/Library/Fonts/Supplemental/Courier New.ttf"],
    "gras": ["polices/Anton-Regular.ttf", "/System/Library/Fonts/Supplemental/Impact.ttf"],
    "crayon": ["polices/PatrickHand-Regular.ttf", "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf"],
}


def _chemin(c):
    c = c.split("@")[0]
    return Path(c) if c.startswith("/") else ICI / c


def police(nom, taille, index=0):
    for c in POLICES[nom]:
        p = _chemin(c)
        if p.exists():
            try:
                f = ImageFont.truetype(str(p), taille, index=index)
            except OSError:
                f = ImageFont.truetype(str(p), taille)
            if "@" in c:  # police variable : on choisit la graisse
                try:
                    f.set_variation_by_name(c.split("@")[1])
                except Exception:
                    pass
            return f
    return ImageFont.load_default(taille)


def couper(d, texte, f, larg):
    lignes = []
    for para in texte.split("\n"):
        cour = ""
        for mot in para.split():
            essai = (cour + " " + mot).strip()
            if d.textlength(essai, font=f) <= larg or not cour:
                cour = essai
            else:
                lignes.append(cour); cour = mot
        lignes.append(cour)
    return lignes


def ecrire(d, xy, texte, f, larg, couleur, inter=1.25, centre=False):
    x, y = xy
    h = f.size * inter
    for l in couper(d, texte, f, larg):
        dx = (larg - d.textlength(l, font=f)) / 2 if centre else 0
        d.text((x + dx, y), l, font=f, fill=couleur)
        y += h
    return y


def bruit(img, force=10, graine=1):
    """Grain léger : casse le côté « rendu par ordinateur »."""
    rnd = random.Random(graine)
    g = Image.effect_noise(img.size, force).convert("L")
    return Image.blend(img, Image.merge("RGB", (g, g, g)), 0.04 + rnd.random() * 0.02)


# ---------------------------------------------------------------- habillages

def notes(c, W, H, n=None):
    """Note de l'app Notes d'iPhone. n = nombre d'items visibles (vidéo : on « tape »)."""
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    jaune = (227, 170, 0)
    d.text((48, 70), "‹ Notes", font=police("ui_r", 40), fill=jaune)
    d.text((W - 170, 70), "Done", font=police("ui", 40), fill=jaune)
    d.text((W // 2 - 160, 140), c.get("date", "Today at 6:12 AM"), font=police("ui_r", 28), fill=(150, 150, 150))
    y = ecrire(d, (60, 210), c["titre"], police("ui", 66), W - 120, (20, 20, 20), 1.15)
    y += 30
    items = c["items"][: n if n is not None else len(c["items"])]
    for it in items:
        y = ecrire(d, (60, y), "• " + it["t"], police("ui", 44), W - 120, (20, 20, 20)) + 4
        if it.get("x"):
            y = ecrire(d, (92, y), it["x"], police("ui_r", 42), W - 152, (80, 80, 80)) + 34
    if n is not None and n < len(c["items"]):
        d.rectangle((60, y + 4, 64, y + 50), fill=jaune)  # curseur
    return img


def texto(c, W, H, n=None):
    """Fil de textos iMessage. items : {"de": "client"|"moi", "x": ...}."""
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 250), fill=(246, 246, 246))
    d.ellipse((W // 2 - 55, 60, W // 2 + 55, 170), fill=(160, 166, 178))
    d.text((W // 2, 120), c.get("initiales", "DK"), font=police("ui", 46), fill="white", anchor="mm")
    d.text((W // 2, 210), c.get("contact", "Dave (kitchen reno)") + " ›", font=police("ui_r", 32), fill=(30, 30, 30), anchor="mm")
    f = police("ui_r", 42)
    y = 300
    if c.get("heure"):
        d.text((W // 2, y), c["heure"], font=police("ui_r", 28), fill=(140, 140, 140), anchor="mm"); y += 50
    items = c["items"][: n if n is not None else len(c["items"])]
    for it in items:
        moi = it["de"] == "moi"
        lignes = couper(d, it["x"], f, W * 0.62)
        lw = max(d.textlength(l, font=f) for l in lignes)
        bh = len(lignes) * 54 + 34
        x0 = W - 50 - lw - 56 if moi else 50
        d.rounded_rectangle((x0, y, x0 + lw + 56, y + bh), 42, fill=(10, 132, 255) if moi else (233, 233, 235))
        for k, l in enumerate(lignes):
            d.text((x0 + 28, y + 17 + k * 54), l, font=f, fill="white" if moi else (10, 10, 10))
        y += bh + 22
    if items and items[-1]["de"] == "client" and c.get("lu"):
        d.text((W - 60, y), c["lu"], font=police("ui_r", 26), fill=(140, 140, 140), anchor="ra")
    return img


def recu(c, W, H, n=None):
    """Reçu de caisse thermique sur un comptoir."""
    img = Image.new("RGB", (W, H), (58, 52, 47))
    d = ImageDraw.Draw(img)
    for k in range(0, H, 6):  # bois du comptoir
        d.line((0, k, W, k + 3), fill=(58 + (k * 7) % 11, 52 + (k * 5) % 9, 47), width=3)
    pw = int(W * 0.78); x0 = (W - pw) // 2
    papier = Image.new("RGB", (pw, H), (250, 248, 241))
    p = ImageDraw.Draw(papier)
    fm, fr = police("machine", 40), police("machine_r", 34)
    y = 70
    p.text((pw // 2, y), c.get("entete", "*** JOB TICKET ***"), font=fm, fill=(30, 30, 30), anchor="mm"); y += 60
    y = ecrire(p, (50, y), c["titre"].upper(), fm, pw - 100, (30, 30, 30), 1.2, centre=True) + 20
    p.text((50, y), "-" * 40, font=fr, fill=(90, 90, 90)); y += 50
    items = c["items"][: n if n is not None else len(c["items"])]
    for it in items:
        lignes = couper(p, it["t"], fr, pw - 330)
        for k, l in enumerate(lignes):
            p.text((50, y), l, font=fr, fill=(40, 40, 40))
            if k == 0:
                p.text((pw - 50, y), it["x"], font=fm, fill=(40, 40, 40), anchor="ra")
            y += 44
        y += 14
    if c.get("total") and (n is None or n >= len(c["items"])):
        p.text((50, y), "=" * 40, font=fr, fill=(90, 90, 90)); y += 54
        p.text((50, y), c["total"][0].upper(), font=fm, fill=(20, 20, 20))
        p.text((pw - 50, y), c["total"][1], font=police("machine", 52), fill=(200, 30, 30), anchor="ra"); y += 80
        if c.get("fin"):
            y = ecrire(p, (50, y), c["fin"], fr, pw - 100, (60, 60, 60), 1.3, centre=True)
    bas = int(min(H - 60, y + 90))
    papier = papier.crop((0, 0, pw, bas))
    m = Image.new("L", papier.size, 255)
    md = ImageDraw.Draw(m)
    for k in range(0, pw, 24):  # bord déchiré
        md.polygon([(k, bas), (k + 12, bas - 14), (k + 24, bas)], fill=0)
    ombre = Image.new("RGBA", (pw + 40, bas + 40), (0, 0, 0, 0))
    ImageDraw.Draw(ombre).rectangle((20, 26, pw + 20, bas + 20), fill=(0, 0, 0, 120))
    ombre = ombre.filter(ImageFilter.GaussianBlur(14))
    img.paste(ombre, (x0 - 20, 40), ombre)
    img.paste(papier, (x0, 50), m)
    return bruit(img, graine=3).rotate(-1.2, fillcolor=(58, 52, 47))


def tableau(c, W, H, n=None, page=None):
    """Tableau noir à la craie : le calcul écrit à la main."""
    img = Image.new("RGB", (W, H), (38, 58, 46))
    d = ImageDraw.Draw(img)
    rnd = random.Random(7)
    for _ in range(260):  # traces d'effaçage
        x, y = rnd.randrange(W), rnd.randrange(H)
        d.line((x, y, x + rnd.randrange(80, 260), y + rnd.randrange(-20, 20)), fill=(52, 74, 60), width=rnd.randrange(8, 30))
    img = img.filter(ImageFilter.GaussianBlur(6)); d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 26), fill=(120, 84, 52)); d.rectangle((0, H - 26, W, H), fill=(120, 84, 52))
    craie = (238, 238, 230)
    y = ecrire(d, (70, 90), c["titre"], police("craie", 70), W - 140, craie, 1.2)
    d.line((70, y + 10, W - 200, y + 18), fill=(240, 210, 90), width=6); y += 60
    items = c["items"] if page is None else [c["items"][page]]
    items = items[: n if n is not None else len(items)]
    grand = page is not None
    for it in items:
        y = ecrire(d, (90, y + (80 if grand else 0)), it["t"], police("craie", 76 if grand else 52), W - 180, (240, 210, 90), 1.25) + 20
        if it.get("x"):
            y = ecrire(d, (90, y), it["x"], police("craie", 64 if grand else 46), W - 180, craie, 1.35) + 40
    return bruit(img, 14, 5)


def postits(c, W, H, page=None):
    """Post-it collés sur un mur de chantier (contreplaqué)."""
    img = Image.new("RGB", (W, H), (205, 170, 120))
    d = ImageDraw.Draw(img)
    rnd = random.Random(11)
    for k in range(0, H, 3):
        t = int(12 * math.sin(k / 37) + rnd.randrange(-6, 6))
        d.line((0, k, W, k), fill=(205 + t, 170 + t, 120 + t // 2))
    couleurs = [(255, 236, 120), (255, 180, 200), (170, 230, 255), (190, 245, 170)]
    if page is None:  # couverture : le titre sur un grand post-it
        blocs = [(c["titre"], c.get("sous", ""), couleurs[0], 980, 760)]
    else:
        it = c["items"][page]
        blocs = [(it["t"], it.get("x", ""), couleurs[(page + 1) % 4], 900, 820)]
    for titre, texte, coul, pw, ph in blocs:
        note = Image.new("RGBA", (pw, ph), coul + (255,))
        nd = ImageDraw.Draw(note)
        nd.rectangle((0, 0, pw, 60), fill=tuple(max(0, v - 18) for v in coul) + (255,))
        y = ecrire(nd, (60, 110), titre, police("marqueur", 76), pw - 120, (25, 25, 25), 1.15)
        if texte:
            ecrire(nd, (60, y + 40), texte, police("main", 62), pw - 120, (45, 45, 45), 1.2)
        note = note.rotate(rnd.uniform(-4, 4), expand=True, resample=Image.BICUBIC)
        ombre = Image.new("RGBA", note.size, (0, 0, 0, 0))
        ombre.paste((0, 0, 0, 90), mask=note.split()[3])
        ombre = ombre.filter(ImageFilter.GaussianBlur(16))
        x, y = (W - note.width) // 2, (H - note.height) // 2
        img.paste(ombre, (x + 14, y + 22), ombre)
        img.paste(note, (x, y), note)
        ImageDraw.Draw(img).ellipse((W // 2 - 20, y + 30, W // 2 + 20, y + 70), fill=(200, 40, 40))  # punaise
    return bruit(img, 12, 2)


def publication(c, W, H, n=None):
    """Publication texte façon X/Threads, compte sans visage, fond gris clair."""
    img = Image.new("RGB", (W, H), (236, 238, 241))
    d = ImageDraw.Draw(img)
    cw = W - 100
    carte = Image.new("RGB", (cw, H), "white")
    cd = ImageDraw.Draw(carte)
    cd.ellipse((40, 44, 140, 144), fill=(14, 165, 233))
    cd.text((90, 94), "C", font=police("ui", 56), fill="white", anchor="mm")
    cd.text((165, 52), c.get("compte", "crescendo"), font=police("ui", 38), fill=(15, 15, 15))
    cd.text((165, 100), "@crescendocrm · 2h", font=police("ui_r", 32), fill=(110, 118, 125))
    y = ecrire(cd, (44, 180), c["titre"], police("ui_r", 46), cw - 88, (15, 15, 15), 1.3) + 26
    items = c["items"][: n if n is not None else len(c["items"])]
    for it in items:
        y = ecrire(cd, (44, y), it["t"] + (f" {it['x']}" if it.get("x") else ""), police("ui_r", 44), cw - 88, (15, 15, 15), 1.3) + 22
    if c.get("fin") and (n is None or n >= len(c["items"])):
        y = ecrire(cd, (44, y + 10), c["fin"], police("ui_r", 44), cw - 88, (15, 15, 15), 1.3) + 22
    carte = carte.crop((0, 0, cw, y + 40))  # pas de compteurs de j'aime : ce serait une fausse preuve
    m = Image.new("L", carte.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, *carte.size), 36, fill=255)
    img.paste(carte, (50, max(60, (H - carte.height) // 2)), m)
    return img


def annote(c, W, H, ecran=None, cible=None, n=None):
    """Vraie capture du CRM (compte démo) annotée au crayon rouge, comme un humain l'aurait fait."""
    import json
    dossier = ICI / "video/public/ecrans"
    meta = json.loads((dossier / "meta.json").read_text())["ecrans"]
    ecran = ecran or c.get("ecran", "conversation")
    src = next(dossier.glob(f"{ecran}.*"))
    cap = Image.open(src).convert("RGB")
    zone = (meta[ecran]["cibles"] or {}).get(cible or c.get("cible") or "", None)
    if zone:  # meta.json est en pixels CSS (1440 de large) ; la capture est en 2x
        s = cap.width / 1440
        zone = {k: v * s for k, v in zone.items()}  # recadrer autour de la cible
        cx, cy = zone["x"] + zone["w"] / 2, zone["y"] + zone["h"] / 2
        lw = min(cap.width, max(1100, zone["w"] * 1.3)); lh = lw * 0.8
        x0 = max(0, min(cap.width - lw, cx - lw / 2)); y0 = max(0, min(cap.height - lh, cy - lh / 2))
        cap = cap.crop((int(x0), int(y0), int(x0 + lw), int(y0 + lh)))
        zone = {"x": zone["x"] - x0, "y": zone["y"] - y0, "w": zone["w"], "h": zone["h"]}
    k = (W - 80) / cap.width
    cap = cap.resize((W - 80, int(cap.height * k)))
    img = Image.new("RGB", (W, H), (245, 245, 247))
    d = ImageDraw.Draw(img)
    y = ecrire(d, (60, 80), c["titre"], police("marqueur", 72), W - 120, (20, 20, 20), 1.15) + 40
    img.paste(cap, (40, int(y)))
    rouge = (230, 30, 30)
    if zone and (n is None or n >= 1):
        x1, y1 = 40 + zone["x"] * k - 30, y + zone["y"] * k - 24
        x2, y2 = x1 + zone["w"] * k + 60, y1 + zone["h"] * k + 48
        for e in range(3):  # cercle tracé à la main (3 passes un peu décalées)
            d.ellipse((x1 - e * 4, y1 + e * 3, x2 + e * 3, y2 - e * 2), outline=rouge, width=7)
    bas = y + cap.height + 50
    for it in c["items"][: n if n is not None else len(c["items"])]:
        bas = ecrire(d, (60, bas), "- " + it["t"], police("marqueur", 54), W - 120, rouge, 1.2) + 18
    return img


def cahier(c, W, H, n=None, page=None):
    """Feuille lignée de cahier écrite au stylo."""
    img = Image.new("RGB", (W, H), (252, 251, 246))
    d = ImageDraw.Draw(img)
    for y in range(220, H, 64):
        d.line((0, y, W, y), fill=(170, 200, 235), width=2)
    d.line((130, 0, 130, H), fill=(235, 120, 120), width=3)
    for y in (300, H // 2, H - 300):
        d.ellipse((40, y - 22, 84, y + 22), fill=(225, 225, 220))
    stylo = (25, 45, 120)
    y = ecrire(d, (160, 120), c["titre"], police("main", 76), W - 220, stylo, 1.2)
    y = max(y + 20, 300)
    items = c["items"] if page is None else [c["items"][page]]
    for it in items[: n if n is not None else len(items)]:
        y = ecrire(d, (160, y), it["t"], police("main", 64), W - 220, stylo, 1.2) + 10
        if it.get("x"):
            y = ecrire(d, (190, y), it["x"], police("crayon", 50), W - 250, (60, 60, 70), 1.3)
        y += 64
    return bruit(img, 8, 9)


BESOIN = {"notes": ["ui", "ui_r"], "texto": ["ui", "ui_r"], "recu": ["machine", "machine_r"], "tableau": ["craie"],
          "postits": ["marqueur", "main"], "publication": ["ui", "ui_r"], "annote": ["marqueur"], "cahier": ["main", "crayon"]}


def disponible(look):
    """Vrai si les polices du look sont là (dépôt ou Mac). Sur GitHub sans polices : on retombe sur le gabarit."""
    return look in BESOIN and all(any(_chemin(c).exists() for c in POLICES[n]) for n in BESOIN[look])


LOOKS = {"notes": notes, "texto": texto, "recu": recu, "tableau": tableau, "postits": postits,
         "publication": publication, "annote": annote, "cahier": cahier}


def diapos(look, c, vertical=False):
    """Carrousel : une ou plusieurs images selon le look."""
    W, H = (1080, 1920) if vertical else (1080, 1350)
    f = LOOKS[look]
    if look in ("postits",):
        return [f(c, W, H)] + [f(c, W, H, page=k) for k in range(len(c["items"]))]
    if look in ("tableau", "cahier") and len(c["items"]) > 3:
        return [f(c, W, H, page=k) for k in range(len(c["items"]))]
    return [f(c, W, H)]


# ---------------------------------------------------------------- vidéo

def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


def video(look, c, sortie, fps=30, durees=None):
    """Vidéo 9:16 muette : chaque look a son propre mouvement (on tape, les textos arrivent,
    le reçu s'imprime, les post-it se suivent...)."""
    W, H = 1080, 1920
    f = LOOKS[look]
    etapes = []  # (image, secondes)
    if look in ("notes", "texto", "recu", "publication", "annote"):
        for k in range(0 if look != "annote" else 0, len(c["items"]) + 1):
            img = f(c, W, H, n=k)
            mots = len((c["items"][k - 1].get("x") or c["items"][k - 1].get("t") or "").split()) if k else len(c.get("titre", "").split())
            etapes.append((img, max(1.6, 0.33 * mots + 1.0)))
        etapes[-1] = (etapes[-1][0], etapes[-1][1] + 1.5)
    else:
        for img in diapos(look, c, vertical=True):
            etapes.append((img, 2.8))
    if durees:  # voix off : chaque étape dure sa phrase (titre, puis une par ligne)
        if len(durees) != len(etapes):
            raise ValueError(f"{len(durees)} phrases pour {len(etapes)} étapes")
        etapes = [(img, d) for (img, _), d in zip(etapes, durees)]
    sortie = Path(sortie)
    tmp = sortie.with_suffix("")
    tmp.mkdir(parents=True, exist_ok=True)
    liste = []
    for i, (img, sec) in enumerate(etapes):
        p = tmp / f"e{i:02d}.jpg"; img.convert("RGB").save(p, quality=92)
        liste.append(f"file '{p.name}'\nduration {sec:.2f}\n")
    liste.append(f"file 'e{len(etapes) - 1:02d}.jpg'\n")
    (tmp / "liste.txt").write_text("".join(liste))
    mouvement = {"recu": "scale=1188:2112,zoompan=z='1.0+0.0006*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30",
                 "postits": "scale=1080:1920,fps=30", "tableau": "scale=1080:1920,fps=30"}.get(look, "scale=1080:1920,fps=30")
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "liste.txt"),
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-vf", mouvement + ",format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-shortest",
                    "-movflags", "+faststart", str(sortie)], check=True)
    for p in tmp.iterdir():
        p.unlink()
    tmp.rmdir()
    return sortie
