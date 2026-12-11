"""Réponses Quora du compte Crescendo (4 déc. 2026), même principe que reddit.py.

Règle de Philippe : RIEN n'est publié sans son approbation.
  proposer : chaque nuit, trouve des questions Quora récentes d'entrepreneurs en services
             résidentiels (prix, clients, soumissions, embauche…) et rédige une réponse utile,
             sans lien ni mention de Crescendo. Statut `propose` (plateforme='quora') → page d'approbation.
  publier  : publie AU PLUS 1 réponse approuvée par passage, au moins 3 h après la précédente,
             au plus 3 par jour.
  verifier : teste la session (cookie) et affiche le compte connecté.

Quora n'a pas d'API publique : on passe par son point GraphQL interne avec le cookie de session
du compte (secret GitHub QUORA_COOKIES = « m-b=…; m-lat=… » copié du navigateur connecté).
Le formkey se lit dans la page, le hash de la mutation dans les fichiers JS de Quora
(il change quand Quora déploie : on le redécouvre tout seul, sinon config.json → quora.hashes).
Si la session est morte, Philippe reçoit un courriel pour recoller le cookie.

    python3 reddit.py …   (Reddit)      python3 quora.py proposer | publier | verifier
"""
import datetime as dt
import json
import os
import random
import re
import sys

from lib import CONFIG, courriel_philippe, gemini, sb_insert, sb_select, sb_update

Q = CONFIG.get("quora", {})
TABLE = "reddit_commentaires"          # file commune Reddit + Quora (colonne plateforme)
FILTRE = "plateforme=eq.quora"
BASE = "https://www.quora.com"
MUTATION = "AnswerEditorMutation_answerCreate_Mutation"

SCHEMA = {"type": "object", "properties": {
    "repondre": {"type": "boolean"}, "sujet": {"type": "string"}, "texte": {"type": "string"}},
    "required": ["repondre", "sujet", "texte"]}


# ---------- session Quora ----------

def session():
    from curl_cffi import requests as cr   # imite Chrome (Cloudflare bloque requests/urllib)
    s = cr.Session(impersonate=os.environ.get("QUORA_NAVIGATEUR", "chrome"))
    brut = os.environ.get("QUORA_COOKIES", "").strip()
    if brut.startswith("{"):
        for k, v in json.loads(brut).items():
            s.cookies.set(k, v, domain=".quora.com")
    else:
        for morceau in brut.split(";"):
            if "=" in morceau:
                k, v = morceau.strip().split("=", 1)
                s.cookies.set(k, v, domain=".quora.com")
    return s


def formkey(html):
    for motif in (r'"formkey"\s*:\s*"([0-9a-f]{32})"', r"formkey['\"]?\s*[:=]\s*['\"]([0-9a-f]{32})",
                  r'name="formkey" value="([0-9a-f]{32})"'):
        m = re.search(motif, html)
        if m:
            return m.group(1)
    return None


def connecte(html):
    """Vrai si la page est servie à un compte connecté (pas la page de connexion)."""
    return bool(formkey(html)) and not re.search(r'"viewer"\s*:\s*\{\s*"uid"\s*:\s*null', html) \
        and '"isLoggedIn":false' not in html.replace(" ", "")


def trouver_hash(s, html, nom):
    """Hash persistant de la mutation : config.json → quora.hashes (capturé une fois dans le
    navigateur connecté), sinon on le cherche dans les fichiers JS chargés par la page."""
    fixe = (Q.get("hashes") or {}).get(nom)
    if fixe:
        return fixe
    # La page liste tous ses morceaux JS (rspack) ; la mutation est dans « Modals-Editor ».
    urls = list(dict.fromkeys(re.findall(r"(https://qsbr\.cf2\.quoracdn\.net/[^\"'\\\s]+\.(?:webpack|js))", html)))
    urls.sort(key=lambda u: 0 if "Editor" in u else 1 if "nswer" in u else 2)
    for url in urls[:40]:
        try:
            js = s.get(url, timeout=30).text
        except Exception:
            continue
        i = js.find(nom)
        while i != -1:
            fenetre = js[max(0, i - 3000): i + 3000]
            m = re.findall(r'["\']([0-9a-f]{64})["\']', fenetre)
            if m:
                return min(m, key=lambda h: abs(fenetre.find(h) - 3000))
            i = js.find(nom, i + 1)
    return None


def alerte_session(raison):
    print(f"quora : session invalide ({raison})")
    try:
        courriel_philippe("🔑 Quora : recolle le cookie de connexion",
                          "Le robot Quora n'est plus connecté au compte Crescendo "
                          f"({raison}).\n\nOuvre quora.com connecté au compte Crescendo, puis dis à Claude "
                          "« recolle le cookie Quora » : il met à jour le secret QUORA_COOKIES.\n"
                          "Rien n'est perdu : les réponses approuvées attendent.")
    except Exception as e:
        print(f"  courriel non envoyé : {str(e)[:120]}")


# ---------- trouver des questions (gratuit : questions de départ + « questions liées ») ----------

def _objets(html):
    """Les blocs JSON que Quora pousse dans la page (window.…push("…"))."""
    objs = []
    for x in re.findall(r'\.push\("((?:[^"\\]|\\.)*)"\)', html):
        try:
            objs.append(json.loads(json.loads('"' + x + '"')))
        except Exception:
            pass
    return objs


def _parcourir(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _parcourir(v)
    elif isinstance(o, list):
        for v in o:
            yield from _parcourir(v)


def _texte(doc):
    try:
        return "\n".join(" ".join(sp.get("text", "") for sp in se.get("spans", [])) for se in json.loads(doc)["sections"]).strip()
    except Exception:
        return ""


def lire_question(s, url):
    """(qid, titre, nb_reponses, extraits des réponses, questions liées) depuis la page."""
    html = s.get(url, timeout=30).text
    chemin = "/" + url.split("quora.com/", 1)[-1].split("?")[0].strip("/")
    qid, titre, nb, textes, liees = None, None, 0, [], []
    for d in (x for o in _objets(html) for x in _parcourir(o)):
        if d.get("qid") and d.get("url") == chemin or (d.get("qid") and qid is None and d.get("__typename") == "Question" and not d.get("url")):
            qid = qid or d["qid"]
            titre = titre or _texte(d.get("title", "")) or None
            nb = max(nb, int(d.get("answerCount") or 0))
        u = d.get("url") or ""
        if d.get("qid") and u.startswith("/") and u != chemin and "-" in u:
            liees.append(BASE + u)
        p = d.get("permaUrl") or ""
        if p.startswith(chemin + "/answer/") and d.get("content"):
            textes.append(_texte(d["content"]))
    if qid is None:
        m = re.search(r'\\?"qid\\?"\s*:\s*(\d+)', html)
        qid = int(m.group(1)) if m else None
    if not titre:
        m = re.search(r"<title>(.*?)(?: - Quora)?</title>", html, re.S)
        titre = re.sub(r"\s+", " ", m.group(1)).strip() if m else chemin.strip("/").replace("-", " ")
    nb = max(nb, len(textes))
    return (str(qid) if qid else None, titre, nb, [t for t in textes if t][:6], list(dict.fromkeys(liees)))


def explorer(s, deja, limite=40):
    """Questions candidates : départs de config.json + leurs questions liées (1 niveau)."""
    departs = list(Q.get("departs", []))
    # Les questions que Philippe a approuvées deviennent des départs : le robot va vers son goût.
    departs += [r["fil_url"] for r in sb_select(TABLE, f"{FILTRE}&statut=in.(approuve,publie)&select=fil_url&order=cree_le.desc&limit=10") or []]
    random.shuffle(departs)
    vues, file = [], []
    for u in departs[:6]:
        try:
            *_, liees = lire_question(s, u)
        except Exception as e:
            print(f"  {u} : {str(e)[:120]}")
            continue
        file += [u] + liees
    for u in dict.fromkeys(file):
        if u not in deja and re.search(Q.get("metier", "."), u, re.I) and re.search(Q.get("affaires", "."), u, re.I):
            vues.append(u)
    random.shuffle(vues)
    return vues[:limite]


def consigne(question, extraits):
    return f"""You write ONE Quora answer from the account of a small team that builds systems for
home-service businesses (cleaning, plumbing, HVAC, landscaping, roofing…). It must earn trust.
Rules (all mandatory):
- Genuinely useful and specific: steps, numbers to check, what to ask, common mistakes, a simple example.
- 80 to 220 words, plain words, short paragraphs. A short list only if it truly helps. No headings.
- NEVER mention Crescendo, any CRM or software you sell, a website, a link, or "DM me".
- NEVER invent personal experience ("I ran a cleaning company for 10 years"), no fake stories, no fake credentials or results.
- No AI tells: no "Great question", no "Hope this helps", no "In conclusion", no em dashes, no "It's important to note".
- Do not repeat what the other answers already say; add something new or set repondre=false.
- Licensed technical work (gas, electrical, refrigerant): say when to call a pro; never unsafe advice.
- If the question is off-topic for home-service business owners, spammy, or you cannot add real value, set repondre=false.
- sujet = 1 to 3 words naming the topic (e.g. "Pricing", "Hiring", "Getting clients").

QUESTION: {question}
OTHER ANSWERS (excerpts):
{chr(10).join(f'- {t[:400]}' for t in extraits) or '(none)'}

{gouts()}

Return JSON: {{"repondre": true|false, "sujet": "...", "texte": "the answer"}}"""


def gouts():
    ok = sb_select(TABLE, f"{FILTRE}&statut=in.(approuve,publie)&select=texte&order=cree_le.desc&limit=5") or []
    non = sb_select(TABLE, f"{FILTRE}&statut=eq.refuse&select=texte&order=cree_le.desc&limit=5") or []
    b = []
    if ok:
        b.append("ANSWERS THE OWNER APPROVED (match this style):\n" + "\n".join(f"- {r['texte'][:300]}" for r in ok))
    if non:
        b.append("ANSWERS THE OWNER REJECTED (avoid this style):\n" + "\n".join(f"- {r['texte'][:300]}" for r in non))
    return "\n\n".join(b)


def proposer():
    if not os.environ.get("QUORA_COOKIES"):
        return print("quora : pas de cookie (secret QUORA_COOKIES), rien proposé")
    s = session()
    accueil = s.get(BASE, timeout=30).text
    if not connecte(accueil):
        return alerte_session("page d'accueil non connectée")
    deja = {r["fil_url"] for r in sb_select(TABLE, f"{FILTRE}&select=fil_url&order=cree_le.desc&limit=1000") or []}
    urls = explorer(s, deja)
    gardes = 0
    for url in urls:
        if gardes >= Q.get("par_jour", 3):
            break
        try:
            qid, titre, nb, extraits, _ = lire_question(s, url)
            if not qid or nb > Q.get("max_reponses", 40):
                continue
            r = gemini(consigne(titre, extraits), SCHEMA, temperature=0.7)
        except Exception as e:
            print(f"  {url} : {str(e)[:150]}")
            continue
        texte = (r.get("texte") or "").strip().replace("—", ",")
        if not r.get("repondre") or len(texte) < 120 or re.search(r"crescendo|https?://|www\.|\bcrm\b", texte, re.I):
            continue
        sb_insert(TABLE, [{"plateforme": "quora", "subreddit": (r.get("sujet") or "Quora")[:40], "fil_id": qid,
                           "fil_titre": titre, "fil_url": url, "texte": texte,
                           **({"statut": "approuve", "approuve_le": dt.datetime.now(dt.timezone.utc).isoformat()}
                              if Q.get("auto", True) else {})}])   # Philippe, 10 déc. : « tout tout seul »
        gardes += 1
        print(f"  proposé Quora : {titre[:80]}")
    sb_update(TABLE, f"{FILTRE}&statut=eq.propose&cree_le=lt.{(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=5)).isoformat()}",
              {"statut": "expire"})
    print(f"{gardes} réponse(s) Quora proposée(s)")


# ---------- publier ----------

def sections(texte):
    """Texte brut → document Quora (un paragraphe par bloc, **gras** gardé)."""
    blocs = []
    for para in [p.strip() for p in re.split(r"\n\s*\n|\n(?=[-•\d])", texte) if p.strip()]:
        spans = []
        for i, morceau in enumerate(re.split(r"\*\*(.+?)\*\*", para)):
            if morceau:
                spans.append({"text": morceau, "modifiers": {"bold": True} if i % 2 else {}})
        blocs.append({"spans": spans, "indent": 0, "quoted": False, "type": "plain", "is_rtl": False})
    return {"sections": blocs}


def publier():
    if not os.environ.get("QUORA_COOKIES"):
        return print("quora : pas de cookie, rien publié")
    maintenant = dt.datetime.now(dt.timezone.utc)
    recents = sb_select(TABLE, f"{FILTRE}&statut=eq.publie&publie_le=gt.{(maintenant - dt.timedelta(hours=24)).isoformat()}"
                               "&select=publie_le&order=publie_le.desc") or []
    if recents and maintenant - dt.datetime.fromisoformat(recents[0]["publie_le"]) < dt.timedelta(hours=Q.get("ecart_heures", 3)):
        return print("quora : dernière réponse trop récente, on attend")
    if len(recents) >= Q.get("max_jour", 3):
        return print("quora : plafond du jour atteint")
    c = sb_select(TABLE, f"{FILTRE}&statut=eq.approuve&select=id,fil_id,fil_url,texte&order=approuve_le.asc&limit=1")
    if not c:
        return print("quora : rien d'approuvé à publier")
    c = c[0]
    s = session()
    html = s.get(c["fil_url"], timeout=30).text
    fk = formkey(html)
    if not fk or not connecte(html):
        return alerte_session("formkey introuvable sur la page de la question")
    h = trouver_hash(s, html, MUTATION)
    if not h:
        sb_update(TABLE, f"id=eq.{c['id']}", {"erreur": "hash de la mutation introuvable (Quora a changé ?)"})
        return print("quora : hash introuvable, réponse gardée en approuvé")
    corps = {"queryName": MUTATION, "extensions": {"hash": h},
             # Variables à plat, comme l'éditeur de Quora (chunk Modals-Editor, 4 déc. 2026).
             "variables": {"qid": int(c["fil_id"]), "content": json.dumps(sections(c["texte"])),
                           "tribeId": None, "businessUid": None, "businessCustomAction": None,
                           "accessOption": None, "captcha": None}}
    try:
        entetes = {"quora-formkey": fk, "content-type": "application/json", "origin": BASE, "referer": c["fil_url"]}
        # Quora : les Query passent par gql_para_POST, les Mutation par gql_POST (bundle « common », 4 déc.).
        r = s.post(f"{BASE}/graphql/gql_POST?q={MUTATION}", json=corps, timeout=60, headers=entetes)
        rep = r.json()
        sortie = ((rep.get("data") or {}).get("answerSubmit") or {})
        if r.status_code != 200 or rep.get("errors") or not (sortie.get("success") or sortie.get("status") == "success"):
            raise RuntimeError(f"HTTP {r.status_code} {json.dumps(rep)[:300]}")
        lien = re.search(r'"(?:url|permaUrl)"\s*:\s*"([^"]*/answer/[^"]+)"', json.dumps(rep))
        sb_update(TABLE, f"id=eq.{c['id']}", {
            "statut": "publie", "publie_le": maintenant.isoformat(), "erreur": None,
            "url_commentaire": (BASE + lien.group(1) if lien and lien.group(1).startswith("/") else lien.group(1)) if lien else None})
        print(f"quora : réponse publiée sur {c['fil_url']}")
    except Exception as e:
        sb_update(TABLE, f"id=eq.{c['id']}", {"statut": "echec", "erreur": str(e)[:500]})
        print(f"quora : échec {str(e)[:200]}")


def verifier():
    s = session()
    html = s.get(BASE, timeout=30).text
    print("connecté :", connecte(html), "| formkey :", bool(formkey(html)))
    nom = re.search(r'/profile/([\w-]+)', s.get(f"{BASE}/settings", timeout=30).text)
    print("compte :", nom.group(1) if nom else "?")
    print("hash mutation :", trouver_hash(s, html, MUTATION))


if __name__ == "__main__":
    {"proposer": proposer, "publier": publier, "verifier": verifier}[sys.argv[1] if len(sys.argv) > 1 else "verifier"]()
