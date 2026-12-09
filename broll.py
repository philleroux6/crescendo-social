"""Short avec de vraies images : un plan Pexels par phrase, gros sous-titres, voix off (8 déc. 2026).

Demande de Philippe : plus d'attrait visuel, API Pexels, voix naturelle. Actif seulement si PEXELS_API_KEY
existe (gratuit : 200 requêtes/h, 20 000/mois). Licence Pexels : usage commercial permis ; leur API demande
un crédit, ajouté à la légende. On évite les visages et les marques (personne ne doit sembler nous recommander).
"""
import json
import os
import random
import subprocess
import urllib.parse
from pathlib import Path

from lib import gemini, http

W, H = 1080, 1920
CREDIT = "Footage: Pexels"
SCHEMA = {"type": "OBJECT", "properties": {"plans": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["plans"]}


def actif():
    return bool(os.environ.get("PEXELS_API_KEY", "").strip())


def recherches(phrases):
    """Une recherche d'images concrète par phrase (2 à 4 mots, en anglais)."""
    p = gemini("For each line of this short video about home service trades, give ONE stock-footage search of 2 to 4 words. "
               "Concrete things you can film: hands, tools, a van, a wet basement, cash on a table. No faces, no logos, no abstract ideas. "
               f"All different. Exactly {len(phrases)} searches, same order.\n" + json.dumps(phrases), SCHEMA, temperature=0.7)["plans"]
    if len(p) != len(phrases):
        raise ValueError(f"{len(p)} plans pour {len(phrases)} phrases")
    return p


def choisir_fichier(videos, duree, deja, rnd):
    """Meilleur plan : pas déjà pris, assez long, vertical si possible, fichier entre 720 et 1440 de large."""
    def note(v):
        return (v["duration"] >= duree, v["height"] > v["width"], rnd.random())
    for v in sorted((v for v in videos if v["id"] not in deja), key=note, reverse=True):
        fichiers = [f for f in v["video_files"] if f.get("width") and f.get("file_type") == "video/mp4" and min(f["width"], f["height"]) >= 720]
        if fichiers:
            deja.add(v["id"])
            return min(fichiers, key=lambda f: abs(min(f["width"], f["height"]) - 1080))["link"]
    return None


def telecharger(recherche, duree, deja, rnd, sortie):
    for q in (recherche, " ".join(recherche.split()[:2]), "tools workshop"):
        d = json.loads(http("https://api.pexels.com/v1/videos/search?" + urllib.parse.urlencode({"query": q, "orientation": "portrait", "per_page": 15}),
                            entetes={"Authorization": os.environ["PEXELS_API_KEY"].strip(), "User-Agent": "Mozilla/5.0"}, brut=True))
        lien = choisir_fichier(d.get("videos", []), duree, deja, rnd)
        if lien:
            sortie.write_bytes(http(lien, entetes={"User-Agent": "Mozilla/5.0"}, brut=True, delai=180))
            return sortie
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
        subprocess.run([habillages.ffmpeg(), "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(clip), "-i", str(png), "-filter_complex",
                        f"[0:v]fps=30,scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,eq=brightness=-0.05:saturation=1.08[v];[v][1:v]overlay,format=yuv420p[o]",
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
    clips = [telecharger(q, d, deja, rnd, tmp / f"{i}.mp4") for i, (q, d) in enumerate(zip(recherches(phrases), durees))]
    monter(clips, phrases, durees, sortie)
    for c in clips:
        c.unlink()
    tmp.rmdir()
