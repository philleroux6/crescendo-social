"""Radar Quora → pistes « Semi-chaud » du CRM (4 déc. 2026, demande de Philippe :
« le radar doit aussi faire Quora puisqu'il fait Reddit, il y a des acheteurs dans les 2 »).

Lecture anonyme et gratuite (même méthode que quora.py) : questions de départ + questions
liées, sur 2 niveaux. On garde les questions récentes (qid élevé : Quora ne montre pas la date)
d'entrepreneurs en services résidentiels qui parlent d'un problème que Crescendo règle.
Gemini (gratuit) note comme le reste du radar ; tout va dans crescendo.radar_pistes
(source « quora »). Le passage du radar sur Vercel (vers_pipeline) en fait des cartes
« Semi-chaud » : on répond en public sur Quora, jamais de message privé à froid.

    python3 radar_quora.py [--sec]
"""
import random
import re
import sys

from lib import CONFIG, gemini, sb_insert, sb_select
import quora

R = CONFIG.get("radar_quora", {})
BASE = quora.BASE

CONSIGNE = """You screen Quora questions for Crescendo, a software + setup service for home service
businesses (plumbing, HVAC, electrical, cleaning, landscaping, pressure washing, roofing, pest control,
handyman...). Crescendo gives them: a missed-call text-back, an AI receptionist, a CRM with pipeline,
quotes with good/better/best options and automatic follow-up texts, e-signature, scheduling, invoicing
with card payment, Google review requests, and a website.

For EACH question (and its existing answers), decide if the ASKER is a home service BUSINESS OWNER or
manager (or about to start one) with a problem Crescendo solves: getting customers, missed calls,
quotes going cold, scheduling, invoicing, reviews, software, website. Homeowners looking for a
contractor, employees, students, job seekers and generic trivia score 0.

score (0-100): 80+ = owner explicitly asking for a tool/solution or complaining about their software;
50-79 = owner describing the problem; below 50 = weak or not a fit.
probleme: one of appels_manques, relances_soumissions, horaire, facturation, avis, logiciel, site_web, embauche_admin, autre.
raison: one short sentence in French, why this score.
reponse: a genuinely helpful PUBLIC Quora answer in English, max 120 words, written like an experienced
operator, answering the actual question with concrete tips. NO link, NO company name, NO pitch, NO
prices, NO "DM me", no invented personal experience. Plain, human, no emojis, no hashtags.
dm: a short PRIVATE message (max 45 words) to send ONLY if they reply to the answer: offer a 2-minute
video showing how the setup works for their trade. No prices, no free trial. Sign "Philippe".
Return one object per item, same order, with its id."""

SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string"}, "score": {"type": "integer"}, "probleme": {"type": "string"},
    "raison": {"type": "string"}, "reponse": {"type": "string"}, "dm": {"type": "string"}},
    "required": ["id", "score", "probleme", "raison", "reponse", "dm"]}}


def questions_de(s, url):
    """Toutes les questions vues sur une page : {url, qid, titre, nb}, plus les réponses de la page."""
    html = s.get(url, timeout=30).text
    vues, textes = {}, []
    chemin = "/" + url.split("quora.com/", 1)[-1].split("?")[0].strip("/")
    for d in (x for o in quora._objets(html) for x in quora._parcourir(o)):
        if d.get("__typename") == "Question" and d.get("qid") and str(d.get("url", "")).startswith("/"):
            q = vues.setdefault(d["url"], {"url": BASE + d["url"], "qid": int(d["qid"]), "titre": "", "nb": 0})
            q["titre"] = q["titre"] or quora._texte(d.get("title", ""))
            q["nb"] = max(q["nb"], int(d.get("answerCount") or 0))
        if str(d.get("permaUrl", "")).startswith(chemin + "/answer/") and d.get("content"):
            textes.append(quora._texte(d["content"]))
    return list(vues.values()), [t for t in textes if t][:3]


def main():
    sec = "--sec" in sys.argv
    s = quora.session()
    connus = {r["ref"] for r in sb_select("radar_pistes", "source=eq.quora&select=ref&limit=5000") or []}
    departs = list(R.get("departs", [])) + list(CONFIG.get("quora", {}).get("departs", []))
    random.shuffle(departs)
    metier = re.compile(R.get("metier", CONFIG["quora"]["metier"]), re.I)
    signal = re.compile(R.get("signal"), re.I)
    qid_min = int(R.get("qid_min", 150_000_000))
    lues, a_lire, candidats = set(), departs[: R.get("departs_par_passage", 8)], {}
    for niveau in range(2):
        suivants = []
        for url in a_lire:
            if url in lues or len(lues) >= R.get("pages_max", 60):
                continue
            lues.add(url)
            try:
                qs, _ = questions_de(s, url)
            except Exception as e:
                print(f"  {url} : {str(e)[:120]}")
                continue
            for q in qs:
                cle = str(q["qid"])
                if cle in connus or cle in candidats or not metier.search(q["url"]):
                    continue
                suivants.append(q["url"])
                if q["qid"] >= qid_min and signal.search(q["url"] + " " + q["titre"]):
                    candidats[cle] = q
        a_lire = suivants
    print(f"{len(lues)} pages lues, {len(candidats)} question(s) candidates")
    if not candidats:
        return
    pistes = list(candidats.values())[: R.get("max_notes", 45)]
    items = []
    for q in pistes:
        try:
            _, rep = questions_de(s, q["url"])
        except Exception:
            rep = []
        q["texte"] = q["titre"] + ("\n\nEXISTING ANSWERS:\n" + "\n---\n".join(t[:500] for t in rep) if rep else "")
        items.append({"id": str(q["qid"]), "texte": q["texte"]})
    notes = {}
    for i in range(0, len(items), 15):
        lot = items[i:i + 15]
        texte = "\n\n".join(f"### id={x['id']}\n{x['texte'][:1500]}" for x in lot)
        try:
            for n in gemini(f"{CONSIGNE}\n\nITEMS:\n{texte}", SCHEMA, temperature=0.4):
                notes[str(n["id"])] = n
        except Exception as e:
            print("  ⚠ Gemini", str(e)[:150])
            break
    lignes = []
    for q in pistes:
        n = notes.get(str(q["qid"]))
        if not n:
            continue
        lignes.append({"source": "quora", "ref": str(q["qid"]), "url": q["url"], "auteur": None,
                       "titre": f"Quora · {q['titre'][:150]}", "texte": q["texte"][:4000], "canal": "public",
                       "score": n["score"], "probleme": n["probleme"], "raison": n["raison"],
                       "reponse": n["reponse"], "dm": n["dm"], "langue": "en", "marche": "us",
                       "statut": "nouveau" if n["score"] >= 50 else "ecarte"})
    for l in sorted(lignes, key=lambda x: -x["score"])[:10]:
        print(f"  {l['score']:3} {l['probleme']:22} {l['titre'][:80]!r}")
    if not sec and lignes:
        sb_insert("radar_pistes", lignes, upsert="source,ref")
    print(f"{sum(l['score'] >= 50 for l in lignes)} piste(s) Quora à traiter, {sum(l['score'] < 50 for l in lignes)} écartée(s)")


if __name__ == "__main__":
    main()
