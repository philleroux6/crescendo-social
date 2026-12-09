"""Rendu des vidéos (shorts 9:16, vidéo longue 16:9) écrites par generer_videos.py.

Pour chaque post « brouillon » de type short ou longue :
  1. voix Gemini Charon (gratuit ; une requête par short, une par partie de ~220 mots de la longue) ;
  2. Whisper (sur la machine GitHub) minute chaque mot → coupe par scène + sous-titres ;
  3. Remotion rend la vidéo (video/src/Social.tsx, vrais écrans du CRM en démo) + une miniature ;
  4. la vidéo va sur une « release » GitHub du dépôt public (gratuit, sans plafond de téléchargement :
     le stockage Supabase de Naxos n'a que 5 Go/mois de sortie) ; la miniature sur Supabase ;
  5. planification sur les réseaux du type (config.json → par_type).
Sans quota de voix ce jour-là, le post reste « brouillon » et repasse le lendemain.

Usage : python video.py [--max 8] [--local]   (--local : rend dans video/out sans téléverser)
"""
import argparse
import datetime as dt
import difflib
import json
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path

from lib import CONFIG, ICI, gemini_voix, sb_select, sb_televerser, sb_update
from rendre import planifier
import broll
import voix

VIDEO = ICI / "video"
SR = 24000


# ---------- voix + minutage ----------

def lire_wav(chemin):
    import numpy as np
    with wave.open(str(chemin)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16), w.getframerate()


def ecrire_wav(chemin, pcm, sr):
    with wave.open(str(chemin), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())


_oreille = None


def mots_entendus(chemin):
    global _oreille
    if _oreille is None:
        from faster_whisper import WhisperModel
        _oreille = WhisperModel("base.en", device="cpu", compute_type="int8")
    # On passe l'audio déjà décodé (16 kHz) : le décodage de faster-whisper par PyAV casse avec
    # les versions récentes de PyAV (« open() got an unexpected keyword argument 'metadata_errors' »).
    import numpy as np
    pcm, sr = lire_wav(chemin)
    x = pcm.astype(np.float32) / 32768.0
    n16 = int(len(x) * 16000 / sr)
    audio = np.interp(np.linspace(0, len(x) - 1, n16), np.arange(len(x)), x).astype(np.float32)
    segs, _ = _oreille.transcribe(audio, language="en", word_timestamps=True, beam_size=5)
    return [m for s in segs for m in (s.words or [])]


def frontieres(scenes, mots):
    """Fin de chaque scène = la plus grande pause entre deux mots autour de l'endroit attendu."""
    tot = sum(len(s) for s in scenes)
    cumul, acc = [], 0
    for s in scenes[:-1]:
        acc += len(s); cumul.append(acc / tot)
    lettres = [len(m.word.strip()) for m in mots]
    tl, pos, a = sum(lettres), [], 0
    for n in lettres:
        a += n; pos.append(a / tl)
    coupes, dernier = [], -1
    for u in cumul:
        attendu = min(range(len(mots)), key=lambda i: abs(pos[i] - u))
        candidats = [i for i in range(max(dernier + 1, attendu - 4), min(len(mots) - 1, attendu + 4))] or [min(dernier + 1, len(mots) - 2)]
        i = max(candidats, key=lambda i: mots[i + 1].start - mots[i].end)
        coupes.append(i); dernier = i
    return coupes


def caler(affiche, dits):
    """Mots affichés calés, en proportion de caractères, sur les mots dits {mot, debut, fin}."""
    mots = affiche.split()
    if not dits:
        return [{"mot": m, "debut": 0, "fin": 0} for m in mots]
    tot = sum(len(m["mot"]) + 1 for m in dits)
    rep, acc = [], 0
    for m in dits:
        rep.append((acc / tot, m["debut"])); acc += len(m["mot"]) + 1; rep.append((acc / tot, m["fin"]))

    def temps(u):
        for (u0, t0), (u1, t1) in zip(rep, rep[1:]):
            if u <= u1:
                return t0 if u1 == u0 else t0 + (t1 - t0) * (u - u0) / (u1 - u0)
        return rep[-1][1]
    t2 = sum(len(m) + 1 for m in mots)
    sortie, a = [], 0
    for m in mots:
        d = temps(a / t2); a += len(m) + 1
        sortie.append({"mot": m, "debut": round(d, 3), "fin": round(temps(a / t2), 3)})
    return sortie


def lignes(mots, maxi):
    sortie, cour = [], []

    def pousser():
        if cour:
            sortie.append({"debut": cour[0]["debut"], "fin": cour[-1]["fin"], "texte": " ".join(m["mot"] for m in cour), "mots": list(cour)})
            cour.clear()
    for m in mots:
        long = len(" ".join([x["mot"] for x in cour] + [m["mot"]]))
        if cour and long > maxi:
            pousser()
        cour.append(m)
        if re.search(r"[.?!:;”]$", m["mot"]) or (m["mot"].endswith(",") and long > maxi * 0.5):
            pousser()
    pousser()
    return sortie


def parties(scenes, longue):
    """Short : une seule requête de voix. Longue : morceaux de ~220 mots (coupés aux chapitres si possible)."""
    if not longue:
        return [list(range(len(scenes)))]
    groupes, cour, mots = [], [], 0
    for i, s in enumerate(scenes):
        if cour and (mots >= 220 or (s["v"]["t"] == "chapitre" and mots >= 120)):
            groupes.append(cour); cour, mots = [], 0
        cour.append(i); mots += len(s["dit"].split())
    return groupes + ([cour] if cour else [])


def voix_et_plan(post, dossier):
    """Rend le plan Remotion, ou None si le quota de voix du jour est épuisé."""
    longue = post["type"] == "longue"
    scenes = post["scenes"]
    sortie = [None] * len(scenes)
    for k, groupe in enumerate(parties(scenes, longue)):
        textes = [scenes[i]["dit"] for i in groupe]
        wav = dossier / f"partie{k + 1}.wav"
        if not gemini_voix("\n\n".join(textes), wav):
            return None
        pcm, sr = lire_wav(wav)
        mots = mots_entendus(wav)
        ressemblance = difflib.SequenceMatcher(None, " ".join(textes).lower().split(), " ".join(m.word for m in mots).lower().split()).ratio()
        print(f"    partie {k + 1} : {len(pcm) / sr:.1f} s, ressemblance {ressemblance:.2f}")
        coupes = frontieres(textes, mots) if len(textes) > 1 else []
        bornes = [0.0] + [(mots[i].end + mots[i + 1].start) / 2 for i in coupes] + [len(pcm) / sr]
        debut = 0
        for j, (i, a, b) in enumerate(zip(groupe, bornes, bornes[1:])):
            fin_idx = coupes[j] if j < len(coupes) else len(mots) - 1
            g = mots[debut:fin_idx + 1]; debut = fin_idx + 1
            a2 = max(a, (g[0].start - 0.12) if g else a)
            b2 = min(b, (g[-1].end + 0.25) if g else b)
            morceau = pcm[int(a2 * sr):int(b2 * sr)]
            nom = f"{i + 1:03d}.wav"
            ecrire_wav(dossier / nom, morceau, sr)
            dits = [{"mot": m.word.strip(), "debut": max(0, m.start - a2), "fin": max(0, m.end - a2)} for m in g]
            sortie[i] = {"audio": f"{dossier.name}/{nom}", "duree": len(morceau) / sr, "v": scenes[i]["v"],
                         "sousTitres": lignes(caler(scenes[i]["sous"], dits), 70 if longue else 14)}
    meta = json.loads((VIDEO / "public/ecrans/meta.json").read_text())
    return {"id": post["id"], "format": "long" if longue else "short", "titre": post["accroche"], "marche": "ecrans",
            "ext": "jpg", "ecrans": meta["ecrans"], "scenes": sortie}


def sans_barre_n(x):
    """Gemini écrit parfois « \\n » en toutes lettres : vu à l'écran le 1er déc. (« owners:\\nMissing »)."""
    if isinstance(x, str):
        return x.replace("\\n", "\n")
    if isinstance(x, list):
        return [sans_barre_n(v) for v in x]
    if isinstance(x, dict):
        return {k: sans_barre_n(v) for k, v in x.items()}
    return x


def plan_sans_voix(post):
    """Vidéo muette (stratégie du 1er déc. 2026) : chaque scène dure le temps de lire son texte."""
    longue = post["type"] == "longue"
    sortie = []
    for s in post["scenes"]:
        mots = s["sous"].split()
        duree = max(2.2, 0.42 * len(mots) + 1.0)
        pas = (duree - 0.4) / max(len(mots), 1)
        dits = [{"mot": m, "debut": round(0.2 + i * pas, 3), "fin": round(0.2 + (i + 1) * pas, 3)} for i, m in enumerate(mots)]
        # Sans voix, le texte du visuel suffit ; la phrase complète s'affiche seulement sur les écrans du CRM.
        legende = lignes(dits, 200) if s["v"].get("t") == "ecran" else []
        sortie.append({"audio": None, "duree": duree, "v": s["v"], "sousTitres": legende})
    meta = json.loads((VIDEO / "public/ecrans/meta.json").read_text())
    return {"id": post["id"], "format": "long" if longue else "short", "titre": post["accroche"], "marche": "ecrans",
            "ext": "jpg", "ecrans": meta["ecrans"], "scenes": sortie}


# ---------- rendu + hébergement ----------

def remotion(*args):
    subprocess.run(["npx", "remotion", *args], cwd=VIDEO, check=True)


def vers_github(fichier):
    """Fichier attaché à la release du mois (dépôt public) → URL de téléchargement directe."""
    depot = os.environ.get("GITHUB_REPOSITORY")
    if not (depot and os.environ.get("GH_TOKEN")):
        return None
    tag = f"medias-{dt.date.today():%Y-%m}"
    if subprocess.run(["gh", "release", "view", tag, "-R", depot], capture_output=True).returncode:
        subprocess.run(["gh", "release", "create", tag, "-R", depot, "--title", f"Médias {tag[7:]}",
                        "--notes", "Vidéos publiées par le studio (hébergement gratuit)."], check=True)
    subprocess.run(["gh", "release", "upload", tag, str(fichier), "-R", depot, "--clobber"], check=True)
    return f"https://github.com/{depot}/releases/download/{tag}/{Path(fichier).name}"


def contenu_short(p, look):
    """Scènes d'un short → contenu d'habillage (2 déc. 2026 : Philippe ne veut plus le même gabarit
    Remotion bleu nuit pour toutes les vidéos ; chaque short prend un look natif différent)."""
    sc = [x for x in p["scenes"] if (x.get("v") or {}).get("t") != "fin"]
    lignes = [(x.get("sous") or x.get("dit") or "").strip() for x in sc if (x.get("sous") or x.get("dit") or "").strip()]
    # La 1re scène répète souvent l'accroche (déjà en titre) : on ne l'affiche pas deux fois.
    lignes = [t for t in lignes if difflib.SequenceMatcher(None, t.lower(), p["accroche"].lower()).ratio() < 0.6]
    c = {"titre": p["accroche"], "sous": "", "items": [], "ecran": "conversation", "cible": "fil"}
    if look == "texto":
        c["items"] = [{"de": "moi" if k % 2 else "client", "x": t} for k, t in enumerate(lignes)]
        c["contact"] = p["accroche"][:28]; c["initiales"] = (p["accroche"][:1] or "C").upper()
    elif look == "recu" and len(lignes) >= 2:
        c["items"] = [{"t": t.split(":")[0][:40], "x": t} for t in lignes[:-1]]
        c["total"] = ("Total", lignes[-1])
    else:
        c["items"] = [{"t": t, "x": ""} for t in lignes]
    return c


def choisir_looks(n):
    """n looks différents, en évitant ceux des derniers posts (pas le même visuel deux fois de suite)."""
    import habillages
    # « annote » exige une capture du CRM ; « recu » superpose ses lignes avec des phrases longues.
    permis = [l for l in habillages.LOOKS if l not in ("annote", "recu") and habillages.disponible(l)]
    recents = [r["look"] for r in (sb_select("social_posts", "select=look&look=not.is.null&order=cree_le.desc&limit=10") or [])]
    ordre = sorted(permis, key=lambda l: (recents.index(l) * -1 if l in recents else -99))
    return [ordre[k % len(ordre)] for k in range(n)] if ordre else []


LOOKS_VOIX = ("notes", "texto", "publication")  # une ligne apparaît par phrase : la voix peut suivre l'écran


def resserrer(wav):
    """Raccourcit les silences à ~0,4 s : Gemini étire les pauses et Philippe trouve vite que c'est lent."""
    import habillages
    sortie = wav.with_name(wav.stem + "_s.wav")
    subprocess.run([habillages.ffmpeg(), "-y", "-loglevel", "error", "-i", str(wav), "-af",
                    "silenceremove=start_periods=1:start_threshold=-42dB:stop_periods=-1:stop_duration=0.4:stop_threshold=-42dB",
                    "-c:a", "pcm_s16le", str(sortie)], check=True)
    sortie.replace(wav)


def voix_short(p, look, c, dossier):
    """Dit le titre puis chaque ligne affichée ; rend la durée de chaque étape, ou None (le short sort muet)."""
    textes = [c["titre"]] + [(i.get("x") or i.get("t") or "").strip() for i in c["items"]]
    wav = dossier / f"{p['id']}.wav"
    nom, consigne = voix.choisir(p.get("format"), p["id"])
    try:
        if not gemini_voix("\n\n".join(textes), wav, nom, consigne):
            return None
        resserrer(wav)
        pcm, sr = lire_wav(wav)
        mots = mots_entendus(wav)
        dit = re.sub(r"[^a-z ]", "", " ".join(m.word for m in mots).lower()).split()
        voulu = re.sub(r"[^a-z ]", "", " ".join(textes).lower()).split()
        ressemblance = difflib.SequenceMatcher(None, voulu, dit).ratio()
        print(f"  voix {nom} : {len(pcm) / sr:.1f} s, ressemblance {ressemblance:.2f}")
        if ressemblance < 0.6 or len(mots) <= len(textes):
            return None
        # L'étape change juste avant le premier mot de la phrase suivante.
        debuts = [0.0] + [max(mots[i].end, mots[i + 1].start - 0.15) for i in frontieres(textes, mots)]
        return [b - a for a, b in zip(debuts, debuts[1:] + [len(pcm) / sr + 1.2])]
    except Exception as e:
        print(f"  voix ratée, short muet : {str(e)[:160]}")
        return None


def poser_voix(mp4, wav):
    import habillages
    import musique
    sortie = mp4.with_name(mp4.stem + "_v.mp4")
    subprocess.run([habillages.ffmpeg(), "-y", "-loglevel", "error", "-i", str(mp4), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                    "-af", "loudnorm=I=-16:TP=-1.5,apad", "-ar", "44100", "-ac", "2", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{musique.duree(mp4):.2f}", str(sortie)], check=True)
    sortie.replace(mp4)


def rendre_short_habille(p, look, a, avec_voix=False):
    """Short muet avec un habillage natif + musique ; rend (url vidéo, url miniature) ou lève."""
    import habillages
    from rendre import avec_musique
    dossier = VIDEO / "out"
    c = contenu_short(p, look)
    mp4, jpg = dossier / f"{p['id']}.mp4", dossier / f"{p['id']}.jpg"
    durees = voix_short(p, look, c, dossier) if avec_voix else None
    images = False
    if durees and broll.actif():
        try:
            broll.video(p["id"], [c["titre"]] + [(i.get("x") or i.get("t") or "").strip() for i in c["items"]], durees, mp4)
            images = p["images"] = True
        except Exception as e:
            print(f"  images Pexels ratées, habillage {look} : {str(e)[:160]}")
    if not images:
        if look not in LOOKS_VOIX:
            durees = None
        habillages.video(look, c, mp4, durees=durees)
    if durees:
        poser_voix(mp4, dossier / f"{p['id']}.wav")
    if images:
        subprocess.run([habillages.ffmpeg(), "-y", "-loglevel", "error", "-ss", "0.5", "-i", str(mp4), "-frames:v", "1", str(jpg)], check=True)
    else:
        habillages.diapos(look, c, vertical=True)[0].convert("RGB").save(jpg, "JPEG", quality=88)
    avec_musique(mp4, p, garder_son=bool(durees))
    p["voix_ok"] = bool(durees)
    if a.local:
        print(f"  → {mp4} ({look})"); return None, None
    base = f"{dt.date.today():%Y/%m}/{p['id']}"
    return (vers_github(mp4) or sb_televerser(f"{base}/video.mp4", mp4, "video/mp4"),
            sb_televerser(f"{base}/miniature.jpg", jpg, "image/jpeg"), base)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=8)
    ap.add_argument("--local", action="store_true")
    a = ap.parse_args()
    posts = sb_select("social_posts", f"statut=eq.brouillon&type=in.(short,longue)&order=cree_le.asc&limit={a.max}")
    if not posts:
        print("Aucune vidéo à rendre."); return
    (VIDEO / "out").mkdir(exist_ok=True)
    prets = {"short": [], "longue": []}
    # Shorts : habillage natif varié (plus de gabarit Remotion identique pour tout le monde).
    shorts = [p for p in posts if p["type"] == "short"]
    restantes = int(CONFIG.get("shorts_avec_voix", 0))
    for p, look in zip(shorts, choisir_looks(len(shorts))):
        p = sans_barre_n(p)
        print(f"• short [{look}] : {p['accroche']}")
        try:
            r = rendre_short_habille(p, look, a, avec_voix=restantes > 0 and (look in LOOKS_VOIX or broll.actif()))
            restantes -= bool(p.get("voix_ok"))
        except Exception as e:
            print(f"  rendu raté : {e}")
            sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "rejete", "raison_rejet": f"rendu {look} : {e}"[:500]})
            continue
        if r[0] is None:
            continue
        video, miniature, base = r
        sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "a_approuver", "look": "images" if p.get("images") else look,
            **({"legendes": {k: ((f"{v}\n{broll.CREDIT}" if broll.CREDIT else v) if k in ("instagram", "facebook", "youtube_description") else v) for k, v in p["legendes"].items()}} if p.get("images") else {}), "medias": {
            "video": video, "vertical": [miniature], "carre": [miniature], "voix": bool(p.get("voix_ok")), "chemin": base}})
        prets["short"].append(p["id"])
        print(f"  prête : {video}")
    posts = [p for p in posts if p["type"] != "short" or not choisir_looks(1)]
    plans = {}
    for p in posts:
        dossier = VIDEO / "public" / f"p-{p['id'][:8]}"
        shutil.rmtree(dossier, ignore_errors=True); dossier.mkdir(parents=True)
        print(f"• {p['type']} : {p['accroche']}")
        try:
            p = sans_barre_n(p)
            plan = voix_et_plan(p, dossier) if CONFIG.get("voix_off", False) else plan_sans_voix(p)
        except Exception as e:
            print(f"  voix/minutage raté : {e}")
            sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "rejete", "raison_rejet": f"voix : {e}"[:500]})
            continue
        if plan is None:
            print("  quota de voix du jour épuisé : on reprend demain."); break
        plans[f"v-{p['id'][:8]}"] = (p, plan)
    (VIDEO / "src/plans.json").write_text(json.dumps({k: pl for k, (_, pl) in plans.items()}))
    for cle, (p, _) in plans.items():
        mp4, jpg = VIDEO / "out" / f"{p['id']}.mp4", VIDEO / "out" / f"{p['id']}.jpg"
        try:
            remotion("render", "src/index.ts", cle, str(mp4), "--crf=23", "--enforce-audio-track", "--concurrency=4", "--timeout=300000")
            remotion("still", "src/index.ts", cle, str(jpg), "--frame=45", "--jpeg-quality=85")
            from rendre import avec_musique
            avec_musique(mp4, p, garder_son=CONFIG.get("voix_off", False))
        except subprocess.CalledProcessError as e:
            sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "rejete", "raison_rejet": f"rendu : {e}"[:500]})
            continue
        if a.local:
            print(f"  → {mp4}"); continue
        base = f"{dt.date.today():%Y/%m}/{p['id']}"
        video = vers_github(mp4) or sb_televerser(f"{base}/video.mp4", mp4, "video/mp4")
        miniature = sb_televerser(f"{base}/miniature.jpg", jpg, "image/jpeg")
        sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "a_approuver", "medias": {
            "video": video, "vertical": [miniature], "carre": [miniature], "voix": CONFIG.get("voix_off", False), "chemin": base}})
        prets[p["type"]].append(p["id"])
        print(f"  prête : {video}")
    for type_, ids in prets.items():
        if ids:
            print(f"{len(ids)} {type_}(s) prêt(s), {len(planifier(ids, type_))} publications planifiées.")


if __name__ == "__main__":
    main()
