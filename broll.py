"""Short avec de vraies images : une photo par phrase, zoom lent, gros sous-titres, voix off (8 déc. 2026).

Demande de Philippe : plus d'attrait visuel, voix naturelle. Pexels ne donne plus de clé d'API (Philippe,
8 déc.) : les photos viennent d'Openverse (WordPress, sans compte ni clé), licences CC0 et domaine public
SEULEMENT, donc aucun crédit obligatoire. On évite les visages et les marques (personne ne doit sembler
nous recommander). Désactivable : config.json → "broll": false.
"""
import json
import os
import random
import subprocess
import urllib.parse
from pathlib import Path

from lib import gemini, http

W, H = 1080, 1920
CREDIT = ""   # CC0 / domaine public : rien à créditer
UA = {"User-Agent": "CrescendoStudio/1.0 (getcrescendo.ca)"}
SCHEMA = {"type": "OBJECT", "properties": {"plans": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["plans"]}


def actif():
    from lib import CONFIG
    return CONFIG.get("broll", True) is not False


def recherches(phrases):
    """Une recherche d'images concrète par phrase (2 à 4 mots, en anglais)."""
    p = gemini("For each line of this short video about home service trades, give ONE stock-photo search of 1 to 3 words. "
               "Concrete things you can film: hands, tools, a van, a wet basement, cash on a table. No faces, no logos, no abstract ideas. "
               f"All different. Exactly {len(phrases)} searches, same order.\n" + json.dumps(phrases), SCHEMA, temperature=0.7)["plans"]
    if len(p) != len(phrases):
        raise ValueError(f"{len(p)} plans pour {len(phrases)} phrases")
    return p


def openverse(q):
    d = json.loads(http("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(
        {"q": q, "license": "cc0,pdm", "page_size": 20, "size": "large", "mature": "false"}), entetes=UA, brut=True))
    return [x for x in d.get("results", []) if min(x.get("width") or 0, x.get("height") or 0) >= 900]


def telecharger(recherche, duree, deja, rnd, sortie, phrase=""):
    """Gemini regarde les vignettes (comme pour les archives) : on garde la photo qui montre vraiment
    la scène. Sans ça, la recherche d'Openverse ramène des bouliers pour « téléphone »."""
    from archives import garder
    for q in (recherche, " ".join(recherche.split()[:2]), "plumber tools", "tools workshop"):
        try:
            photos = [x for x in openverse(q) if x["id"] not in deja and x.get("thumbnail")]
        except Exception as e:
            print(f"    openverse « {q} » : {str(e)[:100]}")
            continue
        cands = [{"url": x["thumbnail"], "x": x} for x in photos[:16]]
        bons = garder(f"a vertical video shot illustrating: '{phrase or recherche}' (search: {recherche}). Modern, real "
                      "photo; home-service work, tools, homes, phones, money. Reject old drawings, museum objects, "
                      "foreign coins, screenshots, faces in close-up, logos", cands, 3) if cands else []
        for c in bons:
            try:
                sortie.write_bytes(http(c["x"]["url"], entetes=UA, brut=True, delai=120))
                deja.add(c["x"]["id"])
                return sortie
            except Exception:
                continue
    raise RuntimeError(f"aucune image pour « {recherche} »")


def sous_titre(texte, sortie):
    """Phrase en gros, blanc cerné de noir, au tiers bas (au-dessus des boutons de TikTok)."""
    from PIL import Image, ImageDraw
    from habillages import couper, police
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for taille in (104, 92, 80, 68):
        f = police("gras", taille)
        lignes = couper(d, texte, f, W - 200)
        if len(lignes) <= 4:
            break
    y = int(H * 0.60) - len(lignes) * taille * 6 // 10
    for l in lignes:
        d.text((W / 2, y), l, font=f, fill="white", anchor="ma", stroke_width=9, stroke_fill="black")
        y += int(taille * 1.25)
    img.save(sortie)
    return sortie


def monter(clips, phrases, durees, sortie):
    """Un plan par phrase, recadré en 9:16, léger zoom, coupe franche."""
    import habillages
    tmp = Path(sortie).with_suffix(""); tmp.mkdir(parents=True, exist_ok=True)
    morceaux = []
    for i, (clip, texte, sec) in enumerate(zip(clips, phrases, durees)):
        png, m = sous_titre(texte, tmp / f"{i}.png"), tmp / f"{i}.mp4"
        n = int(sec * 30) + 2
        zoom = f"min(1+{0.12 / n:.6f}*on,1.12)" if i % 2 == 0 else f"max(1.12-{0.12 / n:.6f}*on,1)"
        subprocess.run([habillages.ffmpeg(), "-y", "-loglevel", "error", "-loop", "1", "-i", str(clip), "-i", str(png), "-filter_complex",
                        f"[0:v]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},setsar=1,"
                        f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps=30,"
                        f"eq=brightness=-0.05:saturation=1.08[v];[v][1:v]overlay,format=yuv420p[o]",
                        "-map", "[o]", "-an", "-t", f"{sec:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", str(m)], check=True)
        morceaux.append(m)
    (tmp / "l.txt").write_text("".join(f"file '{m.name}'\n" for m in morceaux))
    subprocess.run([habillages.ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "l.txt"),
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-c:v", "copy", "-c:a", "aac", "-t", f"{sum(durees):.2f}", str(sortie)], check=True)
    for f in tmp.iterdir():
        f.unlink()
    tmp.rmdir()


def video(id_, phrases, durees, sortie):
    tmp = Path(sortie).parent / f"{id_}-plans"; tmp.mkdir(exist_ok=True)
    rnd, deja = random.Random(str(id_)), set()
    clips = [telecharger(q, d, deja, rnd, tmp / f"{i}.img", ph) for i, (q, d, ph) in enumerate(zip(recherches(phrases), durees, phrases))]
    monter(clips, phrases, durees, sortie)
    for c in clips:
        c.unlink()
    tmp.rmdir()
