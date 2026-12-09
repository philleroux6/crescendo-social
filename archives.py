"""Montages d'archives (8 déc. 2026) : le format que Philippe a préféré de loin (New York 1930,
Lewis Hine). « Le plus d'idées originales possible, sur des sujets très variés. »

Chaque nuit : Gemini choisit un moment d'histoire des métiers (chantiers, plombiers, livreurs de
glace, monteurs de lignes, ramoneurs, femmes de l'usine…), avec des photos du DOMAINE PUBLIC ou
CC0 sur Wikimedia Commons (licence vérifiée fichier par fichier, jamais d'image protégée).
Gemini regarde ensuite chaque photo : on garde seulement les vraies photos du sujet.
Rendu Remotion (video/src/Archives.tsx), sans voix, statut a_approuver : rien ne part sans Philippe.

    python3 archives.py [--n 1] [--local]
"""
import argparse
import base64
import datetime as dt
import json
import random
import re
import subprocess
import tempfile
import urllib.parse
from pathlib import Path

from lib import CONFIG, ICI, apprentissage, env, gemini, http, sb_insert, sb_televerser, sb_update
from regles import verifier

VIDEO = ICI / "video"
LIBRE = re.compile(r"public domain|^pd\b|pd-|cc0|no restrictions|no known copyright", re.I)
UA = {"User-Agent": "CrescendoStudio/1.0 (archives; contact via getcrescendo.ca)"}

SCHEMA = {"type": "OBJECT", "properties": {"sujets": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "sujet": {"type": "STRING"}, "recherches": {"type": "ARRAY", "items": {"type": "STRING"}},
    "lignes": {"type": "ARRAY", "items": {"type": "STRING"}},
    "fin": {"type": "STRING"}, "question": {"type": "STRING"}, "credit": {"type": "STRING"},
    "accroche": {"type": "STRING"},
    "legendes": {"type": "OBJECT", "properties": {k: {"type": "STRING"} for k in (
        "instagram", "facebook", "tiktok", "youtube_titre", "youtube_description")},
        "required": ["instagram", "facebook", "tiktok", "youtube_titre", "youtube_description"]},
    "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}}},
    "required": ["sujet", "recherches", "lignes", "fin", "question", "credit", "accroche", "legendes", "hashtags"]}}},
    "required": ["sujets"]}


def consigne(n, recentes):
    return f"""You make archive edits for the social accounts of Crescendo (software for home-service businesses:
plumbers, electricians, roofers, cleaners, HVAC, landscapers). Audience: owners and workers in the trades,
mostly North American, English.

The format that performed best: "New York, 1930. No harness." Lewis Hine's public-domain photos of the
Empire State Building workers, slow zooms, film grain, one short line per photo, epic music, ending on
"Respect the people who build things." and a question for comments. Pride in the trades, wonder, history.

Propose {n} NEW subjects, each a different era and trade, that have MANY public-domain photos on Wikimedia
Commons (Library of Congress, National Archives, Farm Security Administration, WPA, Lewis Hine, Detroit
Publishing, Bain News Service, Smithsonian, pre-1930 photos). Think wide: ice delivery men, linemen
stringing the first power lines, Hoover Dam high scalers, Golden Gate Bridge painters, chimney sweeps,
milkmen, women welders of WWII, Brooklyn Bridge, early plumbers and tinsmiths, sod-house builders,
lamplighters, Mount Rushmore carvers, Victorian telephone operators, roofers in slate, the 1906 San
Francisco rebuild... Not one of the subjects already done:
{chr(10).join('- ' + r for r in recentes[:60])}

For each subject:
- recherches: 4 SHORT Wikimedia Commons search queries (2-4 words each, like "Hoover Dam construction",
  "Lewis Hine Empire State", "linemen 1910")  in English that will return PHOTOS of it (specific: names,
  places, years, photographers).
- lignes: 7 lines, one per photo, AT MOST 7 words each, present tense or fragments, concrete and true.
  First line = place and year ("Nevada, 1934."). Facts only if historically certain; no invented numbers.
- fin: a 3-6 word closing tribute (not "Respect the people who build things." again).
- question: one line asking the viewer something to answer in the comments.
- credit: "PHOTOS: <photographer or archive>, <years> · PUBLIC DOMAIN".
- accroche: the first line plus the second, under 80 characters.
- legendes: native, short; no hashtags inside; never mention a price or a subscription; the CRM is not named.
- hashtags: 5, no #.

{apprentissage()}"""


def commons(requete, n=50):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                                "gsrsearch": f"{requete} filetype:bitmap", "gsrlimit": n, "prop": "imageinfo",
                                "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1600})
    d = http(f"https://commons.wikimedia.org/w/api.php?{q}", entetes=UA) or {}
    res = []
    for p in (d.get("query") or {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        licence = (meta.get("LicenseShortName") or {}).get("value", "")
        if not LIBRE.search(licence) or ii.get("mime") not in ("image/jpeg", "image/png", "image/tiff"):
            continue
        if min(ii.get("width", 0), ii.get("height", 0)) < 700:
            continue
        res.append({"titre": p["title"], "url": ii.get("thumburl") or ii["url"], "licence": licence,
                    "page": ii.get("descriptionurl")})
    return res


def garder(sujet, cands, n):
    """Gemini regarde les vignettes : vraies photos du sujet seulement (pas de carte, document, dessin)."""
    import urllib.request
    vues = []
    for c in cands[:24]:
        try:
            req = urllib.request.Request(c["url"].replace("/1600px-", "/400px-"), headers=UA)   # Commons : vignette 400 px
            with urllib.request.urlopen(req, timeout=30) as r:
                vues.append((c, r.read()))
        except Exception:
            continue
    if not vues:
        return []
    parts = [{"text": f"Subject: {sujet}. Below are {len(vues)} numbered images. Return the numbers (0-based) of the "
                      "ones that are real PHOTOGRAPHS clearly showing this subject (people at work, the site, the "
                      "trade), sharp enough for a full-screen vertical video. Exclude documents, maps, drawings, "
                      "text pages, blurry or unrelated images, and near-duplicates. Best first."}]
    for i, (c, b) in enumerate(vues):
        parts += [{"text": f"#{i}"}, {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(b).decode()}}]
    corps = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json",
             "responseSchema": {"type": "OBJECT", "properties": {"garder": {"type": "ARRAY", "items": {"type": "INTEGER"}}}}}}
    for modele in CONFIG["gemini"]["texte"] + CONFIG["gemini"].get("secours", []):
        try:
            d = http(f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent", corps,
                     {"x-goog-api-key": env("GEMINI_API_KEY"), "content-type": "application/json"}, delai=240)
            idx = json.loads(d["candidates"][0]["content"]["parts"][0]["text"])["garder"]
            return [vues[i][0] for i in idx if 0 <= i < len(vues)][:n]
        except Exception as e:
            print(f"    vision {modele} : {str(e)[:120]}")
    return []


def mouvement():
    """Zoom lent qui entre ou qui sort, point de fuite au hasard (comme le montage de New York)."""
    a = [round(random.uniform(1.05, 1.15), 2), round(random.uniform(0.3, 0.55), 2), round(random.uniform(0.3, 0.5), 2)]
    b = [round(random.uniform(1.28, 1.45), 2), round(random.uniform(0.3, 0.55), 2), round(random.uniform(0.3, 0.5), 2)]
    return (a, b) if random.random() < 0.6 else (b, a)


def rendre(s, photos, sortie):
    import urllib.request
    dossier = VIDEO / "public" / "archives-tmp"
    dossier.mkdir(parents=True, exist_ok=True)
    plans = []
    for i, (ligne, ph) in enumerate(zip(s["lignes"], photos)):
        f = dossier / f"{i}.jpg"
        with urllib.request.urlopen(urllib.request.Request(ph["url"], headers=UA), timeout=60) as r:
            f.write_bytes(r.read())
        de, a = mouvement()
        plans.append({"img": f"archives-tmp/{i}.jpg", "texte": ligne, "de": de, "a": a})
    props = {"plans": plans, "fin": s["fin"], "question": s["question"], "credit": s["credit"]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as t:
        json.dump(props, t)
    subprocess.run(["npx", "remotion", "render", "src/index.ts", "Archives", str(sortie), f"--props={t.name}",
                    "--crf=21", "--concurrency=4", "--timeout=300000"], cwd=VIDEO, check=True)
    subprocess.run(["npx", "remotion", "still", "src/index.ts", "Archives", str(Path(sortie).with_suffix(".png")),
                    f"--props={t.name}", "--frame=40"], cwd=VIDEO, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=CONFIG.get("archives_par_jour", 1))
    ap.add_argument("--local", action="store_true")
    a = ap.parse_args()
    from generer import accroches_recentes
    sujets = gemini(consigne(a.n + 4, accroches_recentes()), SCHEMA)["sujets"]   # 4 de réserve si les photos manquent
    prets = []
    for s in sujets:
        if len(prets) >= a.n:
            break
        s["lignes"] = [l.strip() for l in s["lignes"] if l.strip()][:7]
        cands, vus = [], set()
        for r in s["recherches"][:4] + [s["sujet"]]:
            for c in commons(r):
                if c["titre"] not in vus:
                    vus.add(c["titre"]); cands.append(c)
        photos = garder(s["sujet"], cands, len(s["lignes"]))
        print(f"[{s['sujet']}] {len(cands)} images libres, {len(photos)} retenues")
        if len(photos) < 5:
            continue
        s["lignes"] = s["lignes"][:len(photos)]
        ligne = {"type": "short", "format": "archives", "look": "archives", "theme": "haut",
                 "accroche": s["accroche"][:110], "slides": [], "voix": "",
                 "scenes": [{"dit": l, "sous": "", "v": {"t": "archives"}} for l in s["lignes"]] + [{"dit": s["fin"], "sous": s["question"], "v": {"t": "fin"}}],
                 "legendes": s["legendes"], "hashtags": [h.strip("#")[:30] for h in s["hashtags"]][:6], "lien": CONFIG["lien_defaut"],
                 "inspiration": {"format": "archives", "sujet": s["sujet"],
                                 "photos": [{"titre": p["titre"], "licence": p["licence"], "page": p["page"]} for p in photos]}}
        fautes = verifier(ligne)
        if fautes:
            print(f"  REJETÉ : {fautes}")
            continue
        dossier = ICI / "sortie"; dossier.mkdir(exist_ok=True)
        mp4 = dossier / f"archives-{dt.datetime.now():%H%M%S}-{len(prets)}.mp4"
        try:
            rendre(s, photos, mp4)
        except Exception as e:
            print(f"  rendu raté : {e}")
            continue
        if a.local:
            print(f"  → {mp4}"); prets.append(str(mp4)); continue
        from video import vers_github
        p = sb_insert("social_posts", [{**ligne, "statut": "brouillon"}])[0]
        base = f"{dt.date.today():%Y/%m}/{p['id']}"
        video = vers_github(mp4) or sb_televerser(f"{base}/video.mp4", mp4, "video/mp4")
        miniature = sb_televerser(f"{base}/miniature.png", mp4.with_suffix(".png"), "image/png")
        sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "a_approuver", "medias": {
            "video": video, "vertical": [miniature], "carre": [miniature], "voix": False, "chemin": base}})
        prets.append(p["id"])
        print(f"  prête : {video}")
    if prets and not a.local:
        from rendre import planifier
        print(f"{len(planifier(prets, 'short'))} publications planifiées (en attente d'approbation)")


if __name__ == "__main__":
    main()
