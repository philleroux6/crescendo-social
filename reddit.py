"""Réchauffement Reddit de u/CrescendoCRM (2 déc. 2026).

Règle de Philippe : RIEN n'est publié sans son approbation.
  proposer : chaque nuit, trouve 3 fils récents où quelqu'un pose une vraie question
             (r/HVAC, r/Plumbing, r/sweatystartup…) et rédige une réponse utile,
             sans lien ni mention de Crescendo. Statut `propose` → page d'approbation.
  publier  : publie AU PLUS 1 commentaire approuvé par passage (toutes les 15 min),
             espacés d'au moins 40 min, pour ne pas ressembler à un robot.

    python3 reddit.py proposer | publier
"""
import datetime as dt
import random
import re
import sys

from lib import CONFIG, gemini, sb_insert, sb_select, sb_update
from publier import outil

R = CONFIG.get("reddit", {})
SUBS = R.get("subs", ["HVAC", "Plumbing", "sweatystartup"])
QUESTION = re.compile(r"\?|^(how|what|should|any|is it|does|do you|advice|help|which|why|anyone)\b", re.I)

SCHEMA = {"type": "object", "properties": {
    "repondre": {"type": "boolean"}, "texte": {"type": "string"}}, "required": ["repondre", "texte"]}


def consigne(sub, titre, corps, commentaires):
    return f"""You write ONE Reddit comment for r/{sub} from a brand-new account that must earn trust.
Answer the question below the way a knowledgeable, down-to-earth person in the trades or in small
service-business operations would. Rules (all mandatory):
- Genuinely useful and specific: steps, numbers to check, what to ask, common mistakes.
- 2 to 6 short sentences, casual Reddit tone, plain words. No headings. A short list only if it truly helps.
- NEVER mention Crescendo, any CRM, software you sell, a website, a link, or "DM me".
- NEVER invent personal experience ("I've run a shop for 20 years"): no fake stories, no fake credentials.
- No AI tells: no "Great question", no "Hope this helps", no em dashes, no "It's important to note".
- Do not repeat what the top comments already said; add something new or don't answer.
- If it's a licensed technical job (gas, electrical, refrigerant) say when to call a pro; never give unsafe advice.
- If you cannot add real value, or the thread is a rant/meme/self-promo, set repondre=false.

THREAD TITLE: {titre}
THREAD BODY: {corps[:2500]}
TOP COMMENTS SO FAR:
{commentaires[:2500] or '(none)'}

{gouts()}

Return JSON: {{"repondre": true|false, "texte": "the comment"}}"""


def enfants(obj):
    """Les éléments d'une liste Reddit (`children`), où qu'ils soient dans la réponse."""
    if isinstance(obj, dict):
        if isinstance(obj.get("children"), list):
            yield from obj["children"]
        for k, v in obj.items():
            if k != "children":
                yield from enfants(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from enfants(v)


def gouts():
    """Commentaires que Philippe a approuvés / refusés : il nous apprend son goût."""
    ok = sb_select("reddit_commentaires", "plateforme=eq.reddit&statut=in.(approuve,publie)&select=texte&order=cree_le.desc&limit=6") or []
    non = sb_select("reddit_commentaires", "plateforme=eq.reddit&statut=eq.refuse&select=texte&order=cree_le.desc&limit=6") or []
    b = []
    if ok:
        b.append("COMMENTS THE OWNER APPROVED (match this style):\n" + "\n".join(f"- {r['texte'][:300]}" for r in ok))
    if non:
        b.append("COMMENTS THE OWNER REJECTED (avoid this style):\n" + "\n".join(f"- {r['texte'][:300]}" for r in non))
    return "\n\n".join(b)


def auto():
    """Philippe (10 déc. 2026) : « tout tout seul » : publié sans coche (config reddit.auto, défaut true)."""
    if R.get("auto", True):
        return {"statut": "approuve", "approuve_le": dt.datetime.now(dt.timezone.utc).isoformat()}
    return {}


def proposer():
    deja = {r["fil_id"] for r in sb_select("reddit_commentaires", "plateforme=eq.reddit&select=fil_id&order=cree_le.desc&limit=500") or []}
    maintenant = dt.datetime.now(dt.timezone.utc).timestamp()
    candidats = []
    for sub in SUBS:
        try:
            rep = outil("REDDIT_RETRIEVE_REDDIT_POST", {"subreddit": sub, "sort": "new", "max_results": 25})
        except Exception as e:
            print(f"  r/{sub} illisible : {str(e)[:150]}")
            continue
        for x in enfants(rep):
            if isinstance(x, dict):
                d = x.get("data", x)
                age_h = (maintenant - float(d.get("created_utc") or 0)) / 3600
                if (d.get("id") in deja or d.get("stickied") or d.get("locked") or d.get("over_18")
                        or not d.get("is_self", True) or not 1 <= age_h <= 20 or int(d.get("num_comments") or 0) > 25
                        or not QUESTION.search(d.get("title") or "")):
                    continue
                candidats.append((sub, d))
    random.shuffle(candidats)
    gardes, par_sub = 0, {}
    for sub, d in candidats:
        if gardes >= R.get("par_jour", 3) or par_sub.get(sub, 0) >= 2:
            continue
        try:
            com = outil("REDDIT_RETRIEVE_POST_COMMENTS", {"article": d["id"], "sort": "top", "limit": 8, "depth": 1})
            textes = [c.get("data", c).get("body", "") for c in enfants(com)
                      if isinstance(c, dict) and c.get("kind", "t1") == "t1" and c.get("data", c).get("body")]
            r = gemini(consigne(sub, d.get("title", ""), d.get("selftext", ""), "\n".join(f"- {t[:400]}" for t in textes[:6])),
                       SCHEMA, temperature=0.7)
        except Exception as e:
            print(f"  {d.get('id')} : {str(e)[:150]}")
            continue
        texte = (r.get("texte") or "").strip().replace("—", ",")
        if not r.get("repondre") or len(texte) < 40 or re.search(r"crescendo|https?://|www\.|\bcrm\b", texte, re.I):
            continue
        sb_insert("reddit_commentaires", [{"subreddit": sub, "fil_id": d["id"], "fil_titre": d.get("title"),
                                           "fil_url": "https://www.reddit.com" + d.get("permalink", f"/comments/{d['id']}"),
                                           "texte": texte, **auto()}])
        gardes += 1
        par_sub[sub] = par_sub.get(sub, 0) + 1
        print(f"  proposé r/{sub} : {d.get('title', '')[:70]}")
    # Une proposition non traitée en 2 jours ne vaut plus rien (fil trop vieux).
    sb_update("reddit_commentaires", f"plateforme=eq.reddit&statut=eq.propose&cree_le=lt.{(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).isoformat()}",
              {"statut": "expire"})
    print(f"{gardes} commentaire(s) Reddit proposé(s)")


def publier():
    maintenant = dt.datetime.now(dt.timezone.utc)
    dernier = sb_select("reddit_commentaires", "plateforme=eq.reddit&statut=eq.publie&select=publie_le&order=publie_le.desc&limit=1")
    if dernier and maintenant - dt.datetime.fromisoformat(dernier[0]["publie_le"]) < dt.timedelta(minutes=40):
        return print("reddit : dernier commentaire il y a moins de 40 min, on attend")
    c = sb_select("reddit_commentaires", "plateforme=eq.reddit&statut=eq.approuve&select=id,fil_id,texte&order=approuve_le.asc&limit=1")
    if not c:
        return print("reddit : rien d'approuvé à publier")
    c = c[0]
    try:
        rep = outil("REDDIT_POST_REDDIT_COMMENT", {"thing_id": f"t3_{c['fil_id']}", "text": c["texte"]})
        lien = re.search(r'"permalink"\s*:\s*"([^"]+)"', __import__("json").dumps(rep))
        sb_update("reddit_commentaires", f"id=eq.{c['id']}", {
            "statut": "publie", "publie_le": maintenant.isoformat(),
            "url_commentaire": ("https://www.reddit.com" + lien.group(1)) if lien and lien.group(1).startswith("/") else (lien.group(1) if lien else None)})
        print(f"reddit : commentaire publié sur {c['fil_id']}")
    except Exception as e:
        # Limite passagère (« doing that a lot », quota) : la réponse reste approuvée et repart au prochain passage.
        passager = re.search(r"rate limit|doing that a lot|take a break|quota|429", str(e), re.I)
        sb_update("reddit_commentaires", f"id=eq.{c['id']}", {"statut": "approuve" if passager else "echec", "erreur": str(e)[:500]})
        print(f"reddit : échec {str(e)[:200]}")


if __name__ == "__main__":
    {"proposer": proposer, "publier": publier}[sys.argv[1]]()
