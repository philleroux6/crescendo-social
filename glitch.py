"""Vidéos « format Glitch » avec Gus (Philippe, 2 déc. 2026 : « copie le plus possible pro glitch »,
et « pas juste du bottom of funnel : du top, du middle, du plus général au plus spécifique »).

Format copié de @pro.glitch : fond crème, « NUMBER 1 / 5 » en orange, gros titre avec mot-clé orange,
chiffre géant pâle, un visuel (téléphone, carte, calcul, liste), Gus en buste en bas à gauche qui
gesticule, bulle foncée en bas à droite. Accroche = promesse + pour qui. Liste numérotée avec UN exemple
concret qui revient (« Mia, une femme de ménage à Phoenix »). Fin = une question pour les commentaires.
Muet : texte + musique, JAMAIS de voix. Le CRM n'est presque jamais nommé.

    python3 glitch.py [--n 2] [--local]   # rédige, rend (mascotte3d/rendre.mjs), statut a_approuver
"""
import argparse
import datetime as dt
import json
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

from generer import accroches_recentes, liens_du_site, tendances
from lib import CONFIG, ICI, apprentissage, gemini, sb_insert, sb_televerser, sb_update
from regles import verifier

# Entonnoir : du plus général au plus spécifique (la majorité en haut).
ETAPES = {
    "haut": ("TOP OF FUNNEL: broad, saveable, for ANYONE in or near the trades — starting or growing a home service "
             "business, money habits, hiring a first employee, roadmaps ('If I started a ___ business from zero...'), "
             "big mistakes, life of an owner. No software, no CRM at all."),
    "milieu": ("MIDDLE OF FUNNEL: how-tos for owners who already run a crew — pricing a job, following up quotes, "
               "getting reviews, scheduling, collecting payments faster, systems on paper vs digital. "
               "Mention 'a simple system' at most once, never a brand."),
    "bas": ("BOTTOM OF FUNNEL: one concrete thing a CRM does for a home service business (missed-call text back, quote "
            "follow-up, online booking, review requests), shown with the recurring example. Name Crescendo at most once, "
            "in the last numbered step only."),
}
POIDS = {"haut": 0.5, "milieu": 0.35, "bas": 0.15}

VIS = {"type": "OBJECT", "properties": {
    "type": {"type": "STRING", "enum": ["telephone", "carte", "calcul", "liste"]},
    "titre": {"type": "STRING"},
    "lignes": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "t": {"type": "STRING"}, "v": {"type": "STRING"}, "x": {"type": "STRING"},
        "de": {"type": "STRING", "enum": ["client", "moi"]}, "surligne": {"type": "BOOLEAN"}}}},
    "total": {"type": "STRING"}}, "required": ["type", "lignes"]}
SEG = {"type": "OBJECT", "properties": {
    "titre": {"type": "STRING"}, "bulle": {"type": "STRING"}, "visuel": VIS,
    "geste": {"type": "STRING", "enum": ["pointe", "mains", "choque", "decu", "pouce", "rire", "tel"]}},
    "required": ["titre", "bulle", "visuel", "geste"]}
SCHEMA = {"type": "OBJECT", "properties": {"videos": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "etape": {"type": "STRING", "enum": list(ETAPES)},
    "accroche": {"type": "STRING"}, "pour_qui": {"type": "STRING"}, "surtitre": {"type": "STRING"},
    "etapes": {"type": "ARRAY", "items": SEG},
    "question_fin": {"type": "STRING"}, "cta_site": {"type": "BOOLEAN"},
    "legendes": {"type": "OBJECT", "properties": {k: {"type": "STRING"} for k in (
        "instagram", "facebook", "tiktok", "youtube_titre", "youtube_description")},
        "required": ["instagram", "facebook", "tiktok", "youtube_titre", "youtube_description"]},
    "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}}, "lien": {"type": "STRING"}},
    "required": ["etape", "accroche", "pour_qui", "surtitre", "etapes", "question_fin", "cta_site", "legendes", "hashtags", "lien"]}}},
    "required": ["videos"]}


def consigne(etapes, yt, liens, recentes):
    yt_txt = "\n".join(f"- \"{v['titre']}\" ({v['vues']:,} views)" for v in yt[:15])
    demandes = "\n".join(f"- Video {k + 1}: {ETAPES[e]}" for k, e in enumerate(etapes))
    return f"""You write short vertical videos in the exact format of the TikTok creator @pro.glitch, for an audience
of home service business owners (cleaning, HVAC, plumbing, landscaping, roofing, pressure washing, handyman...).
The on-screen presenter is GUS, our cartoon handyman mascot. Gus NEVER talks: no voice-over, everything is TEXT on screen.

{(ICI / 'contexte/regles.md').read_text()}

{(ICI / 'contexte/strategie.md').read_text()}

{apprentissage()}

FORMAT (copy it):
- accroche = promise + who it's for, in one line, like "If I started a cleaning business from zero, here's exactly
  what I'd do" or "10 ways your quotes lose you jobs (even if your price is fair)". Max 90 chars. Wrap the 1-2 key
  words in *asterisks* (they turn orange).
- pour_qui = one short line under the hook introducing the RECURRING EXAMPLE: one hypothetical owner with a first name,
  a trade and a city (e.g. "Follow Mia, a cleaner in Phoenix"). Reuse that person in every step's visual.
- surtitre = 2-4 words, the topic (e.g. "Cleaning business · from zero").
- etapes = 4 to 6 numbered steps. Each: titre (max 7 words, 1-2 *key words*), bulle (max 6 words, one *key word*,
  the punchline), visuel (what the screen shows for the example: telephone = a text conversation (lignes with x and
  de=client|moi), carte = a small card of label/value rows (t, v; set surligne=true on the ONE row that matters),
  calcul = the money math as rows + total, liste = 3 short checklist items (t)), geste = Gus's gesture
  (pointe = points at the content, mains = open hands explaining, choque, decu, pouce, rire, tel = holding a ringing phone).
- question_fin = one question for the comments ("Which step are *you* on?").
- cta_site = true for at most 1 video in 3 (adds "More on our website, link in bio"); otherwise false.
- NEVER "comment X", "DM me", "I'll send you". NEVER write the % sign or "percent" anywhere (not even for a deposit
  or a markup): use dollar amounts ("$300 deposit on a $1,200 job") or words ("a third up front").
- Visual text must be SHORT (rows max 5 words). Numbers in digits with $.
- legendes: instagram (hook + 3 short lines + the question), facebook (conversational), tiktok (max 150 chars),
  youtube_titre (max 90 chars, ends with #shorts), youtube_description (2 lines + the link). lien = one of: {', '.join(liens[:30])}.

TRENDING among owners right now (for topic ideas, broad topics get far more shares):
{yt_txt or '- (none)'}

HOOKS ALREADY USED (never repeat or paraphrase):
{chr(10).join('- ' + a for a in recentes[:60]) or '- (none)'}

Write {len(etapes)} videos, in this order:
{demandes}
Return JSON {{"videos": [...]}}."""


def plan_de(v):
    segs = [{"duree": 3.4, "surtitre": v["surtitre"], "titre": v["accroche"], "sous": v["pour_qui"], "geste": "salut"}]
    for k, e in enumerate(v["etapes"][:6]):
        n = len(e["visuel"].get("lignes") or [])
        segs.append({"duree": round(3.6 + 0.35 * n, 1), "numero": k + 1, "titre": e["titre"], "visuel": e["visuel"],
                     "bulle": e["bulle"], "geste": e.get("geste", "pointe")})
    fin = {"duree": 3.4, "surtitre": "Your turn", "titre": v["question_fin"], "sous": "Tell me in the comments 👇", "geste": "rire"}
    if v.get("cta_site"):
        fin["sous"] = "More on our website · link in bio"
    segs.append(fin)
    return {"total": len(v["etapes"][:6]), "segments": segs}


def rendre(plan, sortie):
    """Images (Chrome + Three.js) → mp4 1080×1920 muet → musique."""
    import imageio_ffmpeg
    from rendre import avec_musique
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "plan.json").write_text(json.dumps(plan))
        subprocess.run(["node", str(ICI / "mascotte3d/rendre.mjs"), str(Path(tmp) / "plan.json"), str(Path(tmp) / "img"), "24"], check=True)
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-framerate", "24", "-i", str(Path(tmp) / "img/f%04d.png"),
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "20",
                        "-preset", "medium", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(sortie)], check=True)
        shutil.copy(Path(tmp) / "img/f0040.png", Path(sortie).with_suffix(".png"))
    avec_musique(sortie, {"format": "glitch"}, garder_son=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=CONFIG.get("glitch_par_jour", 2))
    ap.add_argument("--local", action="store_true", help="rend dans sortie/ sans rien enregistrer")
    a = ap.parse_args()
    etapes = random.choices(list(POIDS), weights=list(POIDS.values()), k=a.n)
    if a.n >= 2 and "haut" not in etapes:
        etapes[0] = "haut"  # au moins une vidéo large par nuit
    yt, _ = tendances()
    liens = liens_du_site()
    videos = gemini(consigne(etapes, yt, liens, accroches_recentes()), SCHEMA)["videos"]
    from rendre import planifier
    from video import vers_github
    prets = []
    for v in videos:
        plan = plan_de(v)
        accroche = v["accroche"].replace("*", "")[:110]
        ligne = {"type": "short", "format": "glitch", "look": "glitch", "theme": v["etape"], "accroche": accroche,
                 # Le texte des visuels est mis dans « dit » pour que regles.verifier() le contrôle aussi.
                 "scenes": [{"dit": " | ".join([s["titre"]] + [str(l.get(k, "")) for l in (s.get("visuel") or {}).get("lignes", [])
                                                                for k in ("t", "v", "x") if l.get(k)]).replace("*", ""),
                             "sous": (s.get("bulle") or s.get("sous") or "").replace("*", ""), "v": {"t": "glitch"}}
                            for s in plan["segments"]],
                 "slides": [], "voix": "", "legendes": v["legendes"], "hashtags": [h.strip("#")[:30] for h in v["hashtags"]][:6],
                 "lien": v["lien"], "inspiration": {"format": "pro.glitch", "etape": v["etape"], "plan": plan}}
        fautes = verifier(ligne)
        for essai in range(2):  # rejetée par les règles : on la fait réécrire avec la faute, au lieu de la perdre
            if not fautes:
                break
            print(f"  réécriture ({'; '.join(fautes)})")
            un = {**SCHEMA, "properties": {"videos": {**SCHEMA["properties"]["videos"], "maxItems": 1}}}
            v = gemini(consigne([v["etape"]], yt, liens, accroches_recentes()) + f"\n\nYOUR PREVIOUS DRAFT WAS REJECTED: "
                       f"{'; '.join(fautes)}. Rewrite this video ({accroche}) without that problem.", un)["videos"][0]
            plan = plan_de(v)
            accroche = v["accroche"].replace("*", "")[:110]
            ligne.update({"theme": v["etape"], "accroche": accroche, "legendes": v["legendes"],
                          "hashtags": [h.strip("#")[:30] for h in v["hashtags"]][:6], "lien": v["lien"],
                          "inspiration": {"format": "pro.glitch", "etape": v["etape"], "plan": plan},
                          "scenes": [{"dit": " | ".join([x["titre"]] + [str(l.get(k, "")) for l in (x.get("visuel") or {}).get("lignes", [])
                                                                        for k in ("t", "v", "x") if l.get(k)]).replace("*", ""),
                                      "sous": (x.get("bulle") or x.get("sous") or "").replace("*", ""), "v": {"t": "glitch"}}
                                     for x in plan["segments"]]})
            fautes = verifier(ligne)
        print(("REJETÉ " if fautes else "OK     ") + f"[{v['etape']}] {accroche}" + (f" → {fautes}" if fautes else ""))
        if fautes:
            if not a.local:
                sb_insert("social_posts", [{**ligne, "statut": "rejete", "raison_rejet": "; ".join(fautes)}])
            continue
        dossier = ICI / "sortie"; dossier.mkdir(exist_ok=True)
        mp4 = dossier / f"glitch-{dt.datetime.now():%H%M%S}-{len(prets)}.mp4"
        try:
            rendre(plan, mp4)
        except Exception as e:
            print(f"  rendu raté : {e}")
            continue
        if a.local:
            print(f"  → {mp4}"); prets.append(str(mp4)); continue
        p = sb_insert("social_posts", [{**ligne, "statut": "brouillon"}])[0]
        base = f"{dt.date.today():%Y/%m}/{p['id']}"
        video = vers_github(mp4) or sb_televerser(f"{base}/video.mp4", mp4, "video/mp4")
        miniature = sb_televerser(f"{base}/miniature.png", mp4.with_suffix(".png"), "image/png")
        sb_update("social_posts", f"id=eq.{p['id']}", {"statut": "a_approuver", "medias": {
            "video": video, "vertical": [miniature], "carre": [miniature], "voix": False, "chemin": base}})
        prets.append(p["id"])
        print(f"  prête : {video}")
    if prets and not a.local:
        print(f"{len(planifier(prets, 'short'))} publications planifiées (en attente d'approbation)")


if __name__ == "__main__":
    main()
