"""Rendu + planification.

Pour chaque post « brouillon » : diapos 4:5 (carrousels, Facebook, X, Threads, Pinterest, Google),
diapos 9:16 + vidéo verticale avec voix off (Reels, TikTok, Shorts), téléversées dans le seau
public « social » de Supabase. Puis chaque plateforme reçoit son créneau dans la file.
Usage : python rendre.py [--local DOSSIER]   (--local : rend sans téléverser ni planifier)
"""
import argparse
import datetime as dt
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from lib import CONFIG, ICI, gemini_voix, sb_insert, sb_select, sb_televerser, sb_update, vers_github

ENCRE, ENCRE2, BLEU, BLEU_FONCE = (14, 17, 22), (28, 33, 43), (14, 165, 233), (3, 105, 161)
PAPIER, ARDOISE, GRIS, SABLE = (250, 250, 248), (65, 71, 84), (167, 173, 184), (238, 247, 253)
TITRE, CORPS = ICI / "polices/bricolage.ttf", ICI / "polices/instrument.ttf"


def police(chemin, taille, poids):
    f = ImageFont.truetype(str(chemin), taille)
    try:
        axes = f.get_variation_axes()
        f.set_variation_by_axes([poids if a.get("name") in (b"Weight", "Weight") else a["default"] for a in axes])
    except Exception:
        pass
    return f


def couper(d, texte, f, largeur):
    lignes, cour = [], ""
    for mot in texte.split():
        essai = (cour + " " + mot).strip()
        if d.textlength(essai, font=f) <= largeur or not cour:
            cour = essai
        else:
            lignes.append(cour)
            cour = mot
    return lignes + ([cour] if cour else [])


def bloc(d, texte, chemin, poids, tmax, tmin, largeur, hmax, interligne=1.12):
    """Plus grande taille qui fait tenir le texte dans la boîte."""
    for t in range(tmax, tmin - 1, -4):
        f = police(chemin, t, poids)
        lignes = couper(d, texte, f, largeur)
        if len(lignes) * t * interligne <= hmax:
            return f, lignes, int(t * interligne)
    f = police(chemin, tmin, poids)
    return f, couper(d, texte, f, largeur), int(tmin * interligne)


def ecrire(d, x, y, lignes, f, pas, couleur):
    for l in lignes:
        d.text((x, y), l, font=f, fill=couleur)
        y += pas
    return y


def logo(d, x, y, clair):
    d.rounded_rectangle((x, y, x + 56, y + 56), 13, fill=ENCRE if clair else ENCRE2)
    d.line([(x + 43, y + 16), (x + 13, y + 28), (x + 43, y + 40)], fill=BLEU, width=6, joint="curve")
    d.text((x + 72, y + 8), "Crescendo", font=police(TITRE, 34, 700), fill=ENCRE if clair else PAPIER)


def diapo(slide, i, n, format_, vertical, cta=False):
    W, H = (1080, 1920) if vertical else (1080, 1350)
    m = 96
    haut, bas = (380, 1400) if vertical else (200, 1180)
    larg = W - 2 * m - (90 if vertical else 0)
    couverture = i == 0 and not cta
    fond = BLEU_FONCE if cta else (ENCRE if couverture else PAPIER)
    img = Image.new("RGB", (W, H), fond)
    d = ImageDraw.Draw(img)
    clair = fond == PAPIER
    logo(d, m, haut - 140, clair)
    if cta:
        f, l, p = bloc(d, slide["titre"], TITRE, 800, 104, 60, larg, 520)
        y = ecrire(d, m, haut + 60, l, f, p, PAPIER)
        f2, l2, p2 = bloc(d, slide["texte"], CORPS, 500, 46, 34, larg, 300, 1.3)
        y = ecrire(d, m, y + 40, l2, f2, p2, SABLE)
        d.rounded_rectangle((m, y + 60, m + 640, y + 160), 50, fill=PAPIER)
        d.text((m + 44, y + 84), "getcrescendo.ca", font=police(CORPS, 44, 650), fill=BLEU_FONCE)
    elif couverture:
        d.rectangle((m, haut + 10, m + 120, haut + 22), fill=BLEU)
        f, l, p = bloc(d, slide["titre"], TITRE, 800, 128, 64, larg, (bas - haut) * 0.62)
        y = ecrire(d, m, haut + 70, l, f, p, PAPIER)
        if slide.get("texte"):
            f2, l2, p2 = bloc(d, slide["texte"], CORPS, 450, 46, 34, larg, 260, 1.3)
            ecrire(d, m, y + 36, l2, f2, p2, GRIS)
        if not vertical:
            d.text((W - m - 230, bas + 40), "Swipe  →", font=police(CORPS, 40, 600), fill=BLEU)
    else:
        num = police(TITRE, 150, 800)
        d.text((m - 6, haut - 20), f"{i:02d}", font=num, fill=BLEU)
        f, l, p = bloc(d, slide["titre"], TITRE, 750, 104 if vertical else 96, 56, larg, 420)
        y = ecrire(d, m, haut + 190, l, f, p, ENCRE)
        f2, l2, p2 = bloc(d, slide["texte"], CORPS, 420, 66 if vertical else 58, 36, larg, bas - y - 60, 1.32)
        ecrire(d, m, y + 40, l2, f2, p2, ARDOISE)
    if not cta:
        pied = police(CORPS, 32, 500)
        d.text((m, bas + 50 if not vertical else bas + 20), "getcrescendo.ca", font=pied,
               fill=GRIS if not clair else (110, 117, 132))
        if not couverture:
            d.text((W - m - 80, bas + 50 if not vertical else bas + 20), f"{i + 1}/{n}", font=pied, fill=(110, 117, 132))
    return img


CTA = {"titre": "Run your whole business from one place.",
       "texte": "Requests, quotes, scheduling, invoices and Google reviews in one system for home service businesses.",
       "voix": "Crescendo puts your requests, quotes, schedule and invoices in one place. Link in the description."}


def ffmpeg():
    if os.environ.get("FFMPEG"):
        return os.environ["FFMPEG"]
    try:  # binaire statique complet (libx264) livré par pip : ne dépend pas d'apt
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg") or "ffmpeg"


def video(images, voix_par_slide, dossier, voix_ok):
    """Diapos 9:16 → MP4 30 i/s, léger zoom, voix off si disponible."""
    dossier = Path(dossier).resolve()
    wav = dossier / "voix.wav"
    total_audio = None
    if voix_ok:
        with wave.open(str(wav)) as w:
            total_audio = w.getnframes() / w.getframerate()
    mots = [max(len(v.split()), 3) for v in voix_par_slide]
    if total_audio:
        durees = [max(1.8, total_audio * m / sum(mots)) for m in mots]
        durees[-1] += 0.8
    else:
        durees = [2.6] + [3.6] * (len(images) - 1)
    segs = []
    for k, (img, d_) in enumerate(zip(images, durees)):
        s = dossier / f"seg{k}.mp4"
        trames = int(d_ * 30)
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-loop", "1", "-i", str(img), "-t", f"{d_:.2f}",
                        "-vf", f"scale=1188:2112,zoompan=z='1+0.04*on/{trames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                               f":d={trames}:s=1080x1920:fps=30,format=yuv420p",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", str(s)], check=True)
        segs.append(s)
    liste = dossier / "liste.txt"
    liste.write_text("".join(f"file '{s.name}'\n" for s in segs))
    sortie = dossier / "video.mp4"
    cmd = [ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(liste)]
    if total_audio:
        cmd += ["-i", str(wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest"]
    else:  # piste muette : certaines plateformes refusent une vidéo sans audio
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-c:v", "copy", "-c:a", "aac", "-shortest"]
    subprocess.run(cmd + ["-movflags", "+faststart", str(sortie)], check=True, cwd=dossier)
    return sortie


def avec_musique(mp4, p, garder_son=False):
    """Musique libre de droits sous la vidéo (config.json → musique). Une erreur ne bloque jamais le post."""
    if not CONFIG.get("musique", True):
        return
    import musique
    try:
        nom = musique.mixer(mp4, p.get("format"), p.get("id") or p.get("accroche"), volume=0.12 if garder_son else 0.32, garder_son=garder_son)
        print(f"    musique : {nom}")
    except Exception as e:
        print(f"    musique ratée (vidéo gardée muette) : {e}")


def contenu_habillage(p):
    """Diapos du post (titre/texte) → contenu commun des habillages."""
    s = p["slides"]
    c = {"titre": s[0]["titre"], "sous": s[0].get("texte", ""), "items": [], "ecran": "conversation", "cible": "fil"}
    if p.get("look") == "texto":
        c["items"] = [{"de": x.get("de") or ("moi" if k % 2 else "client"), "x": x["texte"]} for k, x in enumerate(s[1:])]
        c["contact"] = s[0]["titre"][:28]; c["initiales"] = (s[0]["titre"][:1] or "C").upper()
    elif p.get("look") == "recu":
        c["items"] = [{"t": x["titre"], "x": x["texte"]} for x in s[1:-1]]
        c["total"] = (s[-1]["titre"], s[-1]["texte"])
    else:
        c["items"] = [{"t": x["titre"], "x": x.get("texte", "")} for x in s[1:]]
    return c


def rendre_post(p, dossier, voix=True):
    import json as _j  # Gemini écrit parfois « \\n » en toutes lettres : on le change en vrai saut de ligne.
    p = _j.loads(_j.dumps(p).replace("\\\\n", "\\n"))
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    import habillages
    look = p.get("look")
    if look in habillages.LOOKS and habillages.disponible(look):
        c = contenu_habillage(p)
        carres, verticales = [], []
        for vertical, liste in ((False, carres), (True, verticales)):
            for k, img in enumerate(habillages.diapos(look, c, vertical)):
                chemin = dossier / f"{'v' if vertical else 'c'}{k + 1:02d}.jpg"
                img.convert("RGB").save(chemin, "JPEG", quality=90)
                liste.append(chemin)
        mp4 = habillages.video(look, c, dossier / "video.mp4")
        avec_musique(mp4, p)
        return carres, verticales, mp4, False
    slides = list(p["slides"]) + [CTA]
    n = len(slides)
    carres, verticales = [], []
    for i, s in enumerate(slides):
        cta = i == n - 1
        for vertical, liste in ((False, carres), (True, verticales)):
            chemin = dossier / f"{'v' if vertical else 'c'}{i + 1:02d}.jpg"
            diapo(s, i, n, p["format"], vertical, cta).save(chemin, "JPEG", quality=90)
            liste.append(chemin)
    texte_voix = " ".join(s.get("voix", "") for s in slides)
    voix_ok = voix and CONFIG.get("voix_off", False) and gemini_voix(texte_voix, dossier / "voix.wav")
    mp4 = video(verticales, [s.get("voix", "") for s in slides], dossier, voix_ok)
    avec_musique(mp4, p, garder_son=bool(voix_ok))
    return carres, verticales, mp4, voix_ok


def creneaux_libres(nombre, type_="carrousel"):
    """Prochains créneaux (heure de Montréal) sans concept déjà planifié. Chaque type a ses heures
    (config.json → heures_par_type) et son réseau témoin pour savoir quels créneaux sont pris."""
    tz = ZoneInfo(CONFIG["fuseau"])
    heures = CONFIG.get("heures_par_type", {}).get(type_, CONFIG["heures"])
    # Témoin = 1er réseau actif du type : c'est lui qui reçoit l'heure exacte du créneau
    # (les suivants sont décalés de 3 min), donc le seul qui permet de voir les créneaux pris.
    permis = CONFIG.get("par_type", {}).get(type_)
    actifs = [k for k, v in CONFIG["plateformes"].items() if v["actif"] and (permis is None or k in permis)]
    temoin = actifs[0] if actifs else "instagram"
    pris = {r["prevu_le"][:16] for r in sb_select(
        "social_publications", f"plateforme=eq.{temoin}&statut=in.(a_publier,publie,sans_compte)"
        f"&prevu_le=gte.{dt.datetime.utcnow().strftime('%Y-%m-%dT%H:%M')}&select=prevu_le")}
    maintenant = dt.datetime.now(tz) + dt.timedelta(minutes=20)
    libres, jour = [], maintenant.date()
    while len(libres) < nombre:
        for h in heures:
            hh, mm = map(int, h.split(":"))
            t = dt.datetime(jour.year, jour.month, jour.day, hh, mm, tzinfo=tz)
            cle = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M")
            if t > maintenant and cle not in pris:
                libres.append(t)
                pris.add(cle)
                if len(libres) == nombre:
                    break
        jour += dt.timedelta(days=1)
    return libres


def planifier(post_ids, type_="carrousel"):
    # Chaque type de post a ses réseaux (config.json → par_type) : YouTube ne prend que les vidéos
    # (6 envois par jour au plus par l'API), Pinterest et la fiche Google que les carrousels.
    permis = CONFIG.get("par_type", {}).get(type_)
    actives = [k for k, v in CONFIG["plateformes"].items() if v["actif"] and (permis is None or k in permis)]
    gbp_jours = set()
    lignes = []
    for pid, t in zip(post_ids, creneaux_libres(len(post_ids), type_)):
        for k, plateforme in enumerate(actives):
            if plateforme == "gbp":
                if t.date() in gbp_jours:
                    continue
                gbp_jours.add(t.date())
            quand = (t + dt.timedelta(minutes=3 * k)).astimezone(dt.timezone.utc).isoformat()
            lignes.append({"post_id": pid, "plateforme": plateforme, "prevu_le": quand})
    if lignes:
        sb_insert("social_publications", lignes, upsert="post_id,plateforme")
    return lignes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local")
    ap.add_argument("--sans-voix", action="store_true")
    a = ap.parse_args()
    if a.local:
        import json
        posts = json.loads(Path(a.local, "posts.json").read_text())
        for k, p in enumerate(posts):
            c, v, mp4, vo = rendre_post(p, Path(a.local) / f"post{k + 1}", not a.sans_voix)
            print(f"post{k + 1} : {len(c)} diapos, vidéo {mp4}, voix={vo}")
        return
    posts = sb_select("social_posts", "statut=eq.brouillon&type=eq.carrousel&order=cree_le.asc&limit=12")
    prets = []
    for p in posts:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                carres, verticales, mp4, voix_ok = rendre_post(p, tmp, not a.sans_voix)
            except Exception as e:
                print(f"  rendu raté {p['id']} : {e}")
                sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "rejete", "raison_rejet": f"rendu : {e}"[:500]})
                continue
            base = f"{dt.date.today():%Y/%m}/{p['id']}"
            pid = p["id"]
            def _gh_ou_sb(f, nom, mime):
                return vers_github(f, nom) or sb_televerser(f"{base}/{f.name}", f, mime)
            medias = {
                "carre": [_gh_ou_sb(f, f"{pid}-{f.name}", "image/jpeg") for f in carres],
                "vertical": [_gh_ou_sb(f, f"{pid}-{f.name}", "image/jpeg") for f in verticales],
                "video": _gh_ou_sb(mp4, f"{pid}-video.mp4", "video/mp4"),
                "voix": voix_ok, "chemin": base,
            }
        sb_update("social_posts", f"id=eq.{p['id']}", {"medias": medias, "statut": "a_approuver"})
        prets.append(p["id"])
        print(f"  prêt : {p['accroche']}  (voix {'oui' if voix_ok else 'non'})")
    planif = planifier(prets)
    print(f"{len(prets)} posts prêts, {len(planif)} publications planifiées.")


if __name__ == "__main__":
    main()
