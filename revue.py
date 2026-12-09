"""Revue hebdomadaire de nos publications (8 déc. 2026, demande de Philippe).

« Une fois par semaine, fais en revue les publications. Garde en mémoire celles qui ont bien
performé et celles qui ont mal performé. Pas pour les copier : au fil du temps, trouver une
formule qui montre ce qui marche auprès de notre audience et ce qui ne marche pas. »

Tourne chaque nuit dans produire.yml, après stats.py, mais ne travaille qu'une fois par semaine
(une ligne par lundi dans social_lecons). Gemini gratuit : aucun jeton Claude.
La formule cumulée est injectée dans les générateurs par lib.apprentissage().

    python3 revue.py [--forcer]
"""
import datetime as dt
import json
import statistics
import sys

from lib import gemini, sb_insert, sb_select

SCHEMA = {"type": "object", "properties": {
    "ce_qui_marche": {"type": "array", "items": {"type": "string"}},
    "ce_qui_ne_marche_pas": {"type": "array", "items": {"type": "string"}},
    "a_tester": {"type": "array", "items": {"type": "string"}},
    "formule": {"type": "string"}},
    "required": ["ce_qui_marche", "ce_qui_ne_marche_pas", "a_tester", "formule"]}


def score(s):
    s = s or {}
    return float(s.get("vues", 0)) + 20 * float(s.get("likes", 0)) + 40 * float(s.get("commentaires", 0)) \
        + 60 * float(s.get("partages", 0)) + 60 * float(s.get("sauvegardes", 0))


def main():
    aujourdhui = dt.date.today()
    lundi = aujourdhui - dt.timedelta(days=aujourdhui.weekday())
    if "--forcer" not in sys.argv and sb_select("social_lecons", f"semaine=eq.{lundi}&select=id"):
        print(f"revue déjà faite pour la semaine du {lundi}")
        return
    # Une publication se juge après quelques jours : celles de 3 à 30 jours.
    debut = (aujourdhui - dt.timedelta(days=30)).isoformat()
    fin = (aujourdhui - dt.timedelta(days=3)).isoformat()
    pubs = sb_select("social_publications", f"statut=eq.publie&publie_le=gte.{debut}&publie_le=lte.{fin}T23:59:59"
                     "&stats=not.is.null&select=post_id,plateforme,stats,publie_le") or []
    pubs = [p for p in pubs if p["stats"]]
    if len(pubs) < 6:
        print(f"seulement {len(pubs)} publications mesurées : revue remise à la semaine prochaine")
        return
    # Chaque réseau a son échelle : on compare au médian du réseau (1,0 = dans la moyenne).
    par_reseau = {}
    for p in pubs:
        par_reseau.setdefault(p["plateforme"], []).append(score(p["stats"]))
    medianes = {r: max(1.0, statistics.median(v)) for r, v in par_reseau.items()}
    posts = {x["id"]: x for x in sb_select("social_posts", "select=id,format,type,look,theme,accroche,voix,slides,scenes&id=in.("
                                                           + ",".join({p["post_id"] for p in pubs}) + ")") or []}
    lignes = []
    for p in pubs:
        x = posts.get(p["post_id"])
        if not x:
            continue
        lignes.append({"indice": round(score(p["stats"]) / medianes[p["plateforme"]], 2), "reseau": p["plateforme"],
                       "format": x.get("format"), "type": x.get("type"), "look": x.get("look"), "theme": x.get("theme"),
                       "accroche": x.get("accroche"), "voix": bool(x.get("voix")),
                       "longueur": len(x.get("slides") or x.get("scenes") or []), "stats": p["stats"]})
    lignes.sort(key=lambda l: -l["indice"])
    avant = sb_select("social_lecons", "select=semaine,formule&order=semaine.desc&limit=1") or []
    formule_avant = avant[0]["formule"] if avant else "(première revue : aucune formule encore)"
    prompt = f"""You are the head of content for Crescendo, a CRM for home-service business owners (plumbers, cleaners,
roofers, HVAC). Below: every post we published in the last month, with a performance index (1.0 = median of
its network, 3.0 = three times the median) and its raw stats.

Find PATTERNS, not posts: which hook types, formats, topics, looks, lengths, voice/no voice, networks work
with OUR audience and which don't. Each lesson must be a general principle that would apply to a NEW idea.
Never tell us to repost or remake a post. Say how sure you are when the sample is small (fewer than 3 posts
behind a lesson = "weak signal").

Then update THE FORMULA: our cumulative recipe of what works for this audience, built week after week.
Start from last week's formula, keep what this week confirms, drop or soften what it contradicts, add new
weak signals as hypotheses. At most 1200 characters, plain English, short bullet lines.

Last week's formula:
{formule_avant}

This month's posts (best first):
{json.dumps(lignes, ensure_ascii=False)[:30000]}"""
    r = gemini(prompt, schema=SCHEMA, temperature=0.3)
    bilan = json.loads(r) if isinstance(r, str) else r
    # Un post publié sur 3 réseaux = sa meilleure note (Facebook à 0 partout ne doit pas le classer « pire »).
    note = {}
    for l in lignes:
        note[l["accroche"]] = max(note.get(l["accroche"], 0), l["indice"])
    rang = sorted(note, key=note.get, reverse=True)
    bilan["meilleures"] = rang[:5]
    bilan["pires"] = [x for x in rang[-5:] if x not in rang[:5]]
    sb_insert("social_lecons", [{"semaine": str(lundi), "publications": len(lignes), "bilan": bilan,
                                 "formule": bilan.pop("formule")[:1500]}], upsert="semaine")
    print(f"revue du {lundi} : {len(lignes)} publications, {len(bilan['ce_qui_marche'])} leçons positives")


if __name__ == "__main__":
    main()
