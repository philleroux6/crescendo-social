"""Rédaction : la veille du moment → N concepts de posts, de formats différents.

Gemini (niveau gratuit) écrit ; regles.py rejette tout ce qui viole une règle maison.
Usage : python generer.py [--nombre 4] [--essai]   (--essai : affiche sans rien écrire)
"""
import argparse
import datetime as dt
import json
import re

from lib import CONFIG, ICI, gemini, http, sb_insert, sb_select
from regles import verifier

FORMATS = {
    "liste": "numbered tips (one tip per slide, a title + 1-2 short lines)",
    "erreurs": "costly mistakes owners make (one mistake per slide + the fix)",
    "mythe": "myth vs truth (each slide: 'Myth: …' as title, the truth as text)",
    "avant_apres": "without a system vs with a system (contrast slides)",
    "calcul": "money math: simple arithmetic that shows what a problem really costs (show the math)",
    "checklist": "a checklist the owner can screenshot and use this week",
    "histoire": "a short HYPOTHETICAL story ('Picture a roofer who…') with a lesson",
    "question": "a debate question for the comments, with 2-4 sides presented fairly",
    "drole": "funny and relatable: 'what customers say vs what they mean', 'the 5 stages of a no-show', POV slides",
    "guide": "a step-by-step how-to the owner can follow today (one step per slide)",
    "calculatrice": "walk through one of our free calculators with an example the viewer can redo (link the tool)",
    "prix": "a job with its price on screen as the hook ('$1,500 to move a 3-ton rock'), then what it really pays after costs",
    "price_check": "numbered series 'Price check #N': a hypothetical owner's hourly rate vs his real cost, the math, the price to charge",
}

# Habillages (habillages.py) : chaque concept a son propre look natif, jamais le même gabarit.
LOOKS_TXT = {
    "notes": "an iPhone Notes screenshot (lists, 'things customers say', confessions of an owner)",
    "texto": "an iMessage text thread between a customer and the owner (funny or painfully real). Each slide after "
             "the first = ONE text bubble: texte = the message, de = 'client' or 'moi' (the owner). titre = short label",
    "recu": "a printed receipt / job ticket: slides after the first = line items (titre = item, texte = amount like '$750'); "
            "the LAST slide = the total (titre = 'Left for the owner', texte = amount)",
    "tableau": "a chalkboard with the math written by hand (price checks, money math)",
    "postits": "sticky notes on a plywood wall, one step per note (guides, checklists)",
    "publication": "a text post screenshot (X / Threads style): a short opinion or list, conversational",
    "annote": "a real screenshot of the CRM circled in red marker, with 2-3 handwritten notes (system format only)",
    "cahier": "a lined notebook page written in pen (lessons, price checks, a plan for the week)",
    "marque": "our branded slides (use rarely)",
}
CHAINE = {"type": "STRING"}
SCHEMA = {
    "type": "OBJECT",
    "properties": {"concepts": {"type": "ARRAY", "items": {
        "type": "OBJECT",
        "properties": {
            "format": {"type": "STRING", "enum": list(FORMATS)},
            "theme": CHAINE,
            "accroche": CHAINE,
            "slides": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
                "titre": CHAINE, "texte": CHAINE, "voix": CHAINE, "de": {"type": "STRING", "enum": ["client", "moi"]}},
                "required": ["titre", "texte", "voix"]}},
            "look": {"type": "STRING", "enum": list(LOOKS_TXT)},
            "legendes": {"type": "OBJECT", "properties": {k: CHAINE for k in (
                "instagram", "facebook", "tiktok", "youtube_titre", "youtube_description", "x",
                "threads", "pinterest_titre", "pinterest_description", "gbp")},
                "required": ["instagram", "facebook", "tiktok", "youtube_titre", "youtube_description",
                             "x", "threads", "pinterest_titre", "pinterest_description", "gbp"]},
            "hashtags": {"type": "ARRAY", "items": CHAINE},
            "lien": CHAINE,
            "inspiration_ref": CHAINE,
            "source": CHAINE,
        },
        "required": ["format", "theme", "accroche", "slides", "legendes", "hashtags", "lien", "inspiration_ref"],
    }}},
    "required": ["concepts"],
}


def tendances():
    depuis = (dt.datetime.utcnow() - dt.timedelta(days=CONFIG["veille"]["jours"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    yt = sb_select("social_veille", f"source=eq.youtube&publie_le=gte.{depuis}&order=score.desc&limit=30"
                   "&select=ref,titre,auteur,requete,vues,likes,commentaires,score,donnees")
    rd = sb_select("social_veille", f"source=eq.reddit&cree_le=gte.{depuis}&order=score.desc&limit=30"
                   "&select=ref,titre,auteur,score")
    return yt, rd


def liens_du_site():
    try:
        xml = http(CONFIG["site"] + "/sitemap.xml", brut=True).decode()
    except Exception:
        return list(CONFIG["liens"].values())
    urls = sorted(set(re.findall(r"<loc>(https://crescendoconsultation\.ca/ca/(?:guides|tools)[^<]*)</loc>", xml)))
    return urls[:60] or list(CONFIG["liens"].values())


def accroches_recentes():
    return [p["accroche"] for p in sb_select("social_posts", "select=accroche&order=cree_le.desc&limit=80")]


def prompt(nombre, yt, rd, liens, recentes, nos_meilleurs):
    try:
        looks_recents = ", ".join(r["look"] for r in sb_select("social_posts", "select=look&look=not.is.null&order=cree_le.desc&limit=6")) or "none"
    except Exception:
        looks_recents = "none"
    formats = "\n".join(f"- {k}: {v}" for k, v in FORMATS.items())
    yt_txt = "\n".join(f"- [{v['ref']}] \"{v['titre']}\" ({v['auteur']}) {v['vues']:,} views, "
                       f"engagement {v['donnees'].get('engagement')}, {'SHORT' if v['donnees'].get('court') else 'long'}"
                       for v in yt)
    bloc_meilleurs = ("OUR OWN POSTS THAT PERFORMED BEST (make variations of these):\n" + nos_meilleurs) if nos_meilleurs else ""
    rd_txt = "\n".join(f"- [{r['ref']}] {r['auteur']}: \"{r['titre']}\"" for r in rd)
    return f"""You are the content lead of Crescendo CRM, a faceless brand account that posts on
Instagram, TikTok, YouTube Shorts, Facebook, X, Threads, Pinterest and Google.

{(ICI / 'contexte/produit.md').read_text()}

{(ICI / 'contexte/regles.md').read_text()}

{(ICI / 'contexte/strategie.md').read_text()}

WHAT IS GETTING ENGAGEMENT RIGHT NOW (last {CONFIG['veille']['jours']} days, ranked by views per day × engagement):
YouTube:
{yt_txt or '- (none today)'}

Reddit, top threads of the week among owners:
{rd_txt or '- (none today)'}

{bloc_meilleurs}

RECENT HOOKS ALREADY USED (do not repeat or paraphrase them):
{chr(10).join('- ' + a for a in recentes) or '- (none yet)'}

Pages you may link to (pick the most relevant one for each concept):
{chr(10).join(liens)}

TASK: write {nombre} post concepts. Each one rides a topic that is hot in the trends above
(set inspiration_ref to the [ref] it comes from) but delivers OUR angle for home service owners.
Use {nombre} DIFFERENT formats among:
{formats}

LOOK (visual style) of each concept: pick the one that fits the idea best. Every concept today must have a DIFFERENT
look, and avoid the looks used in the last posts ({looks_recents}). Looks:
{chr(10).join(f"- {k}: {v}" for k, v in LOOKS_TXT.items())}

For each concept:
- accroche: the hook, max 70 characters, also used as the title of slide 1.
- slides: 4 to 7 slides. Slide 1 = the hook (titre = accroche, texte = one teaser line).
  titre max 60 characters, texte max 160 characters. Do NOT add a final call-to-action slide.
  voix = a 1-2 sentence plain description of the slide (there is NO narrator: the slide text must
  carry everything on its own, muted).
- legendes: instagram (hook + 3-6 short lines + 'Link in bio' + question to drive comments),
  facebook (longer, conversational, with the link at the end), tiktok (max 150 chars),
  youtube_titre (max 90 chars, ends with #shorts), youtube_description (2-3 lines + link),
  x (max 240 chars incl. link), threads (max 450 chars), pinterest_titre (max 90),
  pinterest_description (max 400, keyword rich), gbp (max 900, helpful tip + invitation to visit the site, no hashtags).
- hashtags: 3-6, without the # sign.
- lien: one URL from the list above.
- source: URL of a source if the concept quotes a number not computed in the post, else "".
Return JSON only."""


def nos_meilleurs():
    pubs = sb_select("social_publications", "statut=eq.publie&stats=neq.{}&select=post_id,plateforme,stats&limit=500")
    if not pubs:
        return ""
    def poids(s):
        return float(s.get("vues", 0)) + 20 * float(s.get("likes", 0)) + 40 * float(s.get("commentaires", 0))
    par_post = {}
    for p in pubs:
        par_post[p["post_id"]] = par_post.get(p["post_id"], 0) + poids(p["stats"])
    top = sorted(par_post, key=par_post.get, reverse=True)[:5]
    if not top:
        return ""
    posts = sb_select("social_posts", "select=id,format,accroche&id=in.(" + ",".join(top) + ")")
    return "\n".join(f"- [{p['format']}] {p['accroche']}" for p in posts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nombre", type=int, default=CONFIG["concepts_par_jour"])
    ap.add_argument("--essai", action="store_true")
    a = ap.parse_args()
    yt, rd = tendances()
    liens = liens_du_site()
    texte = prompt(a.nombre, yt, rd, liens, accroches_recentes(), nos_meilleurs())
    concepts = gemini(texte, SCHEMA)["concepts"]
    permis = set(liens) | set(CONFIG["liens"].values()) | {CONFIG["lien_defaut"]}
    refs = {v["ref"]: v for v in yt} | {r["ref"]: r for r in rd}
    gardes = []
    for c in concepts:
        c["hashtags"] = [re.sub(r"[^A-Za-z0-9]", "", h) for h in c.get("hashtags", [])][:6]
        c["voix"] = " ".join(s.get("voix", "") for s in c["slides"]).strip()
        if c.get("lien") not in permis:
            c["lien"] = CONFIG["lien_defaut"]
        for k, v in c["legendes"].items():  # aucun lien inventé dans les légendes
            c["legendes"][k] = re.sub(r"https?://\S+", lambda m: m.group(0) if m.group(0).rstrip(".,)") in permis else c["lien"], v)
        fautes = verifier(c)
        insp = refs.get(c.get("inspiration_ref"), {"ref": c.get("inspiration_ref")})
        ligne = {"look": c.get("look") if c.get("look") in LOOKS_TXT else "marque", "format": c["format"], "theme": c["theme"], "accroche": c["accroche"], "slides": c["slides"],
                 "voix": c["voix"], "legendes": c["legendes"], "hashtags": c["hashtags"], "lien": c["lien"],
                 "inspiration": {"ref": insp.get("ref"), "titre": insp.get("titre"), "source": c.get("source", "")},
                 "statut": "rejete" if fautes else "brouillon", "raison_rejet": "; ".join(fautes) or None}
        print(("REJETÉ " if fautes else "OK     ") + f"[{c['format']}/{c.get('look')}] {c['accroche']}" + (f"  → {fautes}" if fautes else ""))
        gardes.append(ligne)
    if a.essai:
        (ICI / "sortie").mkdir(exist_ok=True)
        (ICI / "sortie/posts.json").write_text(json.dumps(gardes, indent=2, ensure_ascii=False))
        print("→ sortie/posts.json")
        return
    sb_insert("social_posts", gardes)


if __name__ == "__main__":
    main()
