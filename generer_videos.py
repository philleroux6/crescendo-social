"""Rédaction des vidéos : shorts 9:16 chaque jour, une vidéo longue YouTube par semaine.

Gemini (gratuit) écrit un script scène par scène : ce que dit la voix (nombres en lettres),
le sous-titre (nombres en chiffres) et le visuel (chiffre animé, vrai écran du CRM, liste,
gros texte, chapitre). regles.py rejette tout ce qui viole une règle maison. video.py rend.
Pas de « Comment CALLS » (Philippe, 2 déc. 2026) : la plupart des shorts finissent sans appel à l'action ;
environ 1 sur 3 a un appel doux (« plus d'infos sur notre site, lien en bio / en description »).

Usage : python generer_videos.py [--shorts 6] [--longue] [--essai]
"""
import argparse
import datetime as dt
import json

from generer import accroches_recentes, liens_du_site, tendances
from lib import apprentissage, CONFIG, ICI, gemini, sb_insert
from regles import verifier

META = json.loads((ICI / "video/public/ecrans/meta.json").read_text())["ecrans"]
ECRANS = {
    "accueil": "dashboard: money owed, open quotes, jobs today, alerts", "demandes": "inbox of every lead (calls, texts, web form, Facebook)",
    "conversation": "text conversation with a customer (missed-call text-back)", "pipeline": "sales pipeline columns New/Quoted/Won",
    "soumissions": "quote builder from the price book, e-signature, automatic follow-up texts", "soumission-client": "what the customer sees: good/better/best options to pick and sign",
    "calendrier": "team calendar of the month", "job": "one job card: address, notes, call, directions, on-my-way text",
    "itineraire": "the day's route on a map", "factures": "invoices sent, pay-by-card link, export", "comptabilite": "receipt scanning, export to the accountant",
    "clients": "customer list and search", "dossier": "full customer history in one place", "avis": "Google review requests sent after each job",
    "references": "referral rewards from happy customers", "rapports": "business reports", "automatisations": "automations on/off",
    "site": "the business website", "temps": "time sheets", "catalogue": "price book",
}
ECRANS = {k: v for k, v in ECRANS.items() if k in META}
CIBLES = "\n".join(f"- {k}: {d}. targets: {', '.join(META[k]['cibles']) or '(none, use null)'}" for k, d in ECRANS.items())

CHAINE = {"type": "STRING"}
NOMBRE = {"type": "NUMBER"}
VISUEL = {"type": "OBJECT", "properties": {
    "t": {"type": "STRING", "enum": ["accroche", "chiffre", "ecran", "liste", "chapitre"]},
    "texte": CHAINE, "de": NOMBRE, "a": NOMBRE, "prefixe": CHAINE, "suffixe": CHAINE, "decimales": {"type": "INTEGER"},
    "etiquette": CHAINE, "ecran": CHAINE, "cible": CHAINE, "items": {"type": "ARRAY", "items": CHAINE},
    "n": {"type": "INTEGER"}, "titre": CHAINE}, "required": ["t"]}
SCENE = {"type": "OBJECT", "properties": {"dit": CHAINE, "sous": CHAINE, "v": VISUEL}, "required": ["dit", "sous", "v"]}
LEGENDES = {"type": "OBJECT", "properties": {k: CHAINE for k in (
    "instagram", "facebook", "tiktok", "youtube_titre", "youtube_description", "x", "threads")},
    "required": ["instagram", "facebook", "tiktok", "youtube_titre", "youtube_description", "x", "threads"]}
VIDEO = {"type": "OBJECT", "properties": {
    "format": CHAINE, "theme": CHAINE, "accroche": CHAINE, "scenes": {"type": "ARRAY", "items": SCENE},
    "legendes": LEGENDES, "hashtags": {"type": "ARRAY", "items": CHAINE}, "lien": CHAINE, "inspiration_ref": CHAINE},
    "required": ["format", "theme", "accroche", "scenes", "legendes", "hashtags", "lien", "inspiration_ref"]}

VISUELS = f"""VISUALS (field v of each scene; change the visual type at almost every scene, never 3 in a row of the same type):
- {{"t":"accroche","texte":"Big text\\nsecond line with *highlighted words*"}} : max 8 words per line, 1-3 lines, *stars* = highlight.
- {{"t":"chiffre","de":0,"a":562,"prefixe":"$","suffixe":"/week","decimales":0,"etiquette":"given away"}} : animated counter. ONLY numbers computed in the video itself (an example calculation), never a statistic.
- {{"t":"ecran","ecran":"soumissions","cible":"relancer"}} : a REAL screen of the Crescendo CRM (demo account), zooming on the target. Available screens and targets:
{CIBLES}
- {{"t":"liste","items":["Day 1 · Quote sent","!Day 4 · They hired someone else"]}} : 2-5 short items appearing one by one, "!" = bad outcome in red.
"""

REGLES_TEXTE = """WRITING RULES:
- dit = what the narrator says, spoken North American English, 6-24 words per scene, ALL numbers written in words
  ("five hundred sixty-two dollars"), no symbols. sous = the same sentence as on-screen subtitles, with digits ("$562").
- Scene 1 = the hook: max 12 words, a concrete number, pain or contrarian claim about ONE trade (HVAC, plumbing, roofing,
  cleaning, landscaping, pressure washing, electrical, pest control, handyman...). The first 2 seconds decide everything.
- NO VOICE-OVER: the video plays muted with big on-screen text. 'sous' is what viewers READ, so it must be punchy
  and complete on its own (max 12 words per scene). 'dit' = the same idea in plain words (kept as alt text).
- Only the 'systeme' format shows the CRM (2+ 'ecran' scenes). Other formats: at most 1 'ecran' scene, often none.
- No call-to-action scene at the end and NEVER "comment X / I'll DM you / I'll send you Y". No links in the script.
- Never: prices of Crescendo, free trial, testimonials or 'our customers', people's names, phone numbers.
- NO statistics and NO percentages at all ("80% of callers", "increases bookings by 40%", "studies show"): only example math with the assumptions said out loud
  ("say you miss two calls a day, at four hundred dollars a job...")."""


def prompt_shorts(n, yt, liens, recentes):
    yt_txt = "\n".join(f"- [{v['ref']}] \"{v['titre']}\" ({v['vues']:,} views)" for v in yt)
    return f"""You are the content lead of Crescendo, a faceless brand making short vertical videos (TikTok, Reels,
YouTube Shorts) for home service business owners.

{(ICI / 'contexte/produit.md').read_text()}

{(ICI / 'contexte/regles.md').read_text()}

{(ICI / 'contexte/strategie.md').read_text()}

{apprentissage()}

TRENDING NOW among owners (YouTube, last {CONFIG['veille']['jours']} days):
{yt_txt or '- (none today)'}

HOOKS ALREADY USED (never repeat or paraphrase):
{chr(10).join('- ' + a for a in recentes) or '- (none)'}

TASK: write {n} shorts of 25-40 seconds (7-10 scenes, 70-110 spoken words in total), each riding a trending topic
(inspiration_ref = its [ref]) with OUR angle. Use different formats among: calcul (money math), avant_apres
(without vs with a system), erreurs (3 costly mistakes), mythe (myth vs truth), histoire (a short HYPOTHETICAL story),
liste (3 quick tips), drole (funny, relatable owner life: customers say vs mean, stages of a no-show, POV),
guide (step-by-step how-to), calculatrice (walk through a free calculator with an example), prix (a job's price on screen as the hook, then what it really pays),
price_check (series: an owner's rate vs his real cost per hour, the price to charge), systeme (one CRM feature,
result first). At most 1 short in 4 may be 'systeme'. format = one of those words.

{VISUELS}
{REGLES_TEXTE}

Per short also: accroche (max 70 chars, = scene 1 subtitle idea), theme, legendes (instagram: hook + 3-5 short lines, ending with a question
to spark comments OR (1 time in 3 at most) a soft 'More on our website, link in bio'; facebook: conversational, same rule
with 'link in the comments' replaced by the website; NEVER 'comment X', 'DM me', 'I'll send you';
tiktok max 150 chars; youtube_titre max 90 chars ending with #shorts; youtube_description 2 lines + the link; x max 240
chars incl. link; threads max 450), hashtags (3-6, no #), lien (one URL from: {', '.join(liens[:40])}).
Return JSON: {{"videos": [...]}}"""


def prompt_longue(yt, liens, recentes):
    yt_txt = "\n".join(f"- [{v['ref']}] \"{v['titre']}\" ({v['vues']:,} views)" for v in yt)
    return f"""You are the content lead of Crescendo, a faceless YouTube channel for home service business owners.

{(ICI / 'contexte/produit.md').read_text()}

{(ICI / 'contexte/regles.md').read_text()}

{(ICI / 'contexte/strategie.md').read_text()}

{apprentissage()}

TRENDING NOW: {yt_txt or '(none)'}
TITLES ALREADY USED: {'; '.join(recentes[:30])}

TASK: write ONE long YouTube video of 8-10 minutes. HARD MINIMUM: 1,300 spoken words in total (count them), 50-70 scenes,
each chapter at least 250 words and 10 scenes: an evergreen, searchable
topic (e.g. "How to stop losing jobs to faster competitors", "The complete quote follow-up system for contractors",
"How HVAC companies book more jobs without more ads"). Structure: hook (why this matters, what they'll get) → 4 or 5
chapters → recap. Each chapter opens with a scene whose v is {{"t":"chapitre","n":<number>,"titre":"<chapter title>"}}
(dit = a short transition sentence). Inside chapters: a concrete example per trade, simple worked math, and real
screens of the system. format = "longue".

{VISUELS}
{REGLES_TEXTE.replace('6-24 words per scene', '10-40 words per scene').replace('Scene 1 = the hook: max 12 words', 'Scene 1 = the hook: max 25 words')}

Also: accroche = the YouTube title idea (max 70 chars), legendes (youtube_titre max 90 chars WITHOUT #shorts, searchable;
youtube_description 4-6 lines with chapter list and the link; facebook: conversational teaser; instagram, tiktok, x,
threads: short teasers), hashtags (3-6), lien (one of: {', '.join(liens[:40])}).
Return JSON: {{"videos": [ONE video]}}"""


def nettoyer_visuel(v, sous):
    """Visuel invalide (écran inconnu, cible inventée, chiffre manquant) → gros texte avec le sous-titre."""
    t = v.get("t")
    if t == "ecran":
        if v.get("ecran") not in META:
            return {"t": "accroche", "texte": sous}
        cibles = META[v["ecran"]]["cibles"]
        return {"t": "ecran", "ecran": v["ecran"], "cible": v.get("cible") if v.get("cible") in cibles else None}
    if t == "chiffre":
        if not isinstance(v.get("a"), (int, float)):
            return {"t": "accroche", "texte": sous}
        return {k: v[k] for k in ("t", "de", "a", "prefixe", "suffixe", "decimales", "etiquette") if v.get(k) is not None} | {"de": v.get("de") or 0}
    if t == "liste" and v.get("items"):
        return {"t": "liste", "items": [str(i)[:48] for i in v["items"][:5]]}
    if t == "chapitre" and v.get("titre"):
        return {"t": "chapitre", "n": int(v.get("n") or 1), "titre": v["titre"][:48]}
    return {"t": "accroche", "texte": (v.get("texte") or sous)[:120]}


# Appel à l'action DOUX et rare (Philippe, 2 déc. 2026) : jamais « Comment CALLS / on t'envoie X ».
FIN_SHORT = {"dit": "More tips like this on our website, link in bio.",
             "sous": "More on our website. Link in bio.",
             "v": {"t": "fin", "titre": "More on our website", "lien": "Link in bio"}}
FIN_LONGUE = {"dit": "If you want to see this running on your own business, the link is in the description. Thanks for watching.",
              "sous": "If you want to see this running on your own business, the link is in the description. Thanks for watching.",
              "v": {"t": "fin", "titre": "See it on your business", "lien": "crescendoconsultation.ca/ca"}}


def preparer(v, type_):
    permis = set(liens_du_site()) | set(CONFIG["liens"].values()) | {CONFIG["lien_defaut"]}
    scenes = [{"dit": s["dit"].strip(), "sous": (s.get("sous") or s["dit"]).strip(), "v": nettoyer_visuel(s.get("v") or {}, s.get("sous") or s["dit"])}
              for s in v["scenes"] if s.get("dit", "").strip()]
    import random
    if type_ != "short" or random.random() < 0.33:  # la plupart des shorts finissent sans appel à l'action
        scenes.append(FIN_SHORT if type_ == "short" else FIN_LONGUE)
    lien = v.get("lien") if v.get("lien") in permis else CONFIG["lien_defaut"]
    legendes = {k: str(x) for k, x in (v.get("legendes") or {}).items()}
    return {"type": type_, "format": v.get("format") or type_, "theme": v.get("theme", ""), "accroche": v["accroche"][:110],
            "scenes": scenes, "slides": [], "voix": " ".join(s["dit"] for s in scenes), "legendes": legendes,
            "hashtags": [h.strip("#").replace(" ", "")[:30] for h in v.get("hashtags", [])][:6], "lien": lien,
            "inspiration": {"ref": v.get("inspiration_ref")}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shorts", type=int, default=CONFIG.get("shorts_par_jour", 6))
    ap.add_argument("--longue", action="store_true", help="force la vidéo longue (sinon : le jour prévu dans config.json)")
    ap.add_argument("--essai", action="store_true")
    a = ap.parse_args()
    yt, _ = tendances()
    liens = liens_du_site()
    recentes = accroches_recentes()
    lignes = []
    if a.shorts:
        for v in gemini(prompt_shorts(a.shorts, yt, liens, recentes), {"type": "OBJECT", "properties": {"videos": {"type": "ARRAY", "items": VIDEO}}, "required": ["videos"]})["videos"]:
            lignes.append(preparer(v, "short"))
    if a.longue or dt.date.today().strftime("%A").lower() == CONFIG.get("jour_video_longue", "monday"):
        schema = {"type": "OBJECT", "properties": {"videos": {"type": "ARRAY", "items": VIDEO}}, "required": ["videos"]}
        meilleure = None
        for essai in range(3):  # trop court ou hors règles : on redemande ; on garde la meilleure
            v = gemini(prompt_longue(yt, liens, recentes), schema)["videos"][0]
            mots = sum(len(s.get("dit", "").split()) for s in v["scenes"])
            fautes = verifier(preparer(v, "longue"))
            print(f"  vidéo longue, essai {essai + 1} : {mots} mots, {fautes or 'règles OK'}")
            note = (0 if fautes else 1, mots)
            if not meilleure or note > meilleure[0]:
                meilleure = (note, v)
            if not fautes and mots >= 1100:
                break
        lignes.append(preparer(meilleure[1], "longue"))
    for l in lignes:
        fautes = verifier(l)
        l["statut"], l["raison_rejet"] = ("rejete", "; ".join(fautes)) if fautes else ("brouillon", None)
        print(("REJETÉ " if fautes else "OK     ") + f"[{l['type']}/{l['format']}] {l['accroche']} ({len(l['scenes'])} scènes)" + (f" → {fautes}" if fautes else ""))
    if a.essai:
        (ICI / "sortie").mkdir(exist_ok=True)
        (ICI / "sortie/videos.json").write_text(json.dumps(lignes, indent=2, ensure_ascii=False))
        print("→ sortie/videos.json")
        return
    if lignes:
        sb_insert("social_posts", lignes)


if __name__ == "__main__":
    main()
