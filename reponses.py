"""V14 du plan volume v3 (10 déc. 2026) : réponses publiques depuis les comptes Crescendo.

Deux sources :
  1. Les questions trouvées par le radar (crescendo.radar_pistes, canal « public », score ≥ 60) :
     Reddit, Quora, commentaires YouTube, publications de groupes Facebook.
  2. Les contenus des concurrents : vidéos YouTube récentes « Jobber review », « Housecall Pro vs… »,
     où l'on parle à leurs spectateurs (commentaire sous la vidéo).

Comptes : u/CrescendoCRM (Reddit, Composio), le compte Quora de Crescendo (cookie), la chaîne
YouTube « Crescendo CRM » (@crescendocrm, Composio), la page Crescendo CRM sur Facebook (Mac).
Jamais un compte perso (règle de Philippe, 9 déc.).

Décision de Philippe (10 déc. 2026, « je ne veux pas avoir besoin de cocher, publie tout seul ») :
les réponses V14 entrent directement en statut `approuve` (config reponses.auto, défaut true ; false =
retour à la coche dans /crm/contenu). Même file que Reddit/Quora (crescendo.reddit_commentaires). Ensuite :
  - reddit  : publiées par reddit.py publier (existant) ;
  - quora   : publiées par quora.py publier (existant) ;
  - youtube : publiées ici (1 par passage, 40 min d'écart, plafond config reponses.youtube_max_jour) ;
  - facebook: mises dans la file de gestes (facebook/repondre), le Mac commente depuis la page
              (exécutant dans groupes.py, plafonds et pause 48 h du socle).

Texte : utile et précis, sans lien, sans nom de Crescendo ni de logiciel à vendre (le nom du compte
suffit), dans la langue de la personne, aucun faux vécu.

    python3 reponses.py proposer [--essai]   # la nuit (produire.yml)
    python3 reponses.py publier              # toutes les 15 min (publier.yml)
"""
import datetime as dt
import random
import re
import sys
import urllib.parse

from lib import CONFIG, gemini, sb_insert, sb_select, sb_update
from publier import outil

C = CONFIG.get("reponses", {})
AUTO = C.get("auto", True)


def statut_initial():
    if AUTO:
        return {"statut": "approuve", "approuve_le": dt.datetime.now(dt.timezone.utc).isoformat()}
    return {"statut": "propose"}
TABLE = "reddit_commentaires"
PLATEFORMES = ("reddit", "quora", "youtube", "facebook")
SOURCE_VERS_PLATEFORME = {"reddit": "reddit", "quora": "quora", "youtube": "youtube", "facebook_groupe": "facebook"}
MAX_NUIT = C.get("max_nuit", 20)
# Par nuit et par réseau, calé sur ce que chaque publieur sort en un jour (Quora 3/j, YouTube 8/j, page FB 4/j).
PAR_RESEAU = {"reddit": 5, "quora": 3, "youtube": 6, "facebook": 4, **C.get("par_reseau", {})}
CHAINE = C.get("youtube_chaine", "UCysNh2bRxHFRmVJlowulYAA")      # Crescendo CRM : on ne commente pas nos vidéos
INTERDIT = re.compile(r"crescendo|https?://|www\.|\.(com|ca|io)\b|\bdm me\b|écrivez-moi en privé", re.I)

SCHEMA = {"type": "object", "properties": {
    "repondre": {"type": "boolean"}, "langue": {"type": "string"}, "texte": {"type": "string"}},
    "required": ["repondre", "langue", "texte"]}


def consigne(plateforme, ou, titre, texte, brouillon, longueur, sous_video=False):
    quoi = ("a top-level comment under this video, speaking to the people who watch it (owners comparing software)"
            if sous_video else f"a public reply on {plateforme} to the post/comment below")
    return f"""You write {quoi}, from the business account of a small team that builds systems for
home-service businesses (cleaning, plumbing, HVAC, landscaping, roofing...). The account name already says
who we are: the text must simply be the most useful reply in the thread.
Rules (all mandatory):
- Write in the SAME LANGUAGE as the post/comment below (English post = English, French post = Québec French).
  Set langue to "en" or "fr".
- Genuinely useful and specific to THIS post: what to check, numbers to compare, steps, common mistakes.
- {longueur}, plain words, no headings, no emoji, no hashtags.
- NEVER mention Crescendo, a CRM or software we sell, a website, a link, a phone number, a price we charge, or "DM me".
  Never quote any price or plan cost (ours or anyone's). Do not recommend a competitor (Jobber, Housecall Pro,
  ServiceTitan...); you may name one only if the post already does, fairly and without numbers.
- NEVER invent personal experience, clients, results or credentials. No fake stories.
- No AI tells: no "Great question", no "Hope this helps", no em dashes, no "It's important to note".
- Licensed technical work (gas, electrical, refrigerant): say when to call a pro; never unsafe advice.
- If the post is a rant, a joke, spam, a sales pitch, or you cannot add real value, set repondre=false.

WHERE: {ou}
TITLE: {titre}
POST / COMMENT:
\"\"\"{(texte or '')[:2500]}\"\"\"
{f'DRAFT FROM OUR RADAR (may be in the wrong language or too salesy, rewrite freely):{chr(10)}{brouillon[:800]}' if brouillon else ''}

{gouts()}

Return JSON: {{"repondre": true|false, "langue": "en"|"fr", "texte": "..."}}"""


def gouts():
    """Les choix de Philippe servent d'exemples (même principe que reddit.py et quora.py)."""
    filtre = "plateforme=in.(youtube,facebook)"
    ok = sb_select(TABLE, f"{filtre}&statut=in.(approuve,en_file,publie)&select=texte&order=cree_le.desc&limit=5") or []
    non = sb_select(TABLE, f"{filtre}&statut=eq.refuse&select=texte&order=cree_le.desc&limit=5") or []
    b = []
    if ok:
        b.append("REPLIES THE OWNER APPROVED (match this style):\n" + "\n".join(f"- {r['texte'][:300]}" for r in ok))
    if non:
        b.append("REPLIES THE OWNER REJECTED (avoid this style):\n" + "\n".join(f"- {r['texte'][:300]}" for r in non))
    return "\n\n".join(b)


def ecrire(plateforme, ou, titre, texte, brouillon=None, sous_video=False):
    longueur = "80 to 220 words, short paragraphs" if plateforme == "quora" else "2 to 5 short sentences"
    r = gemini(consigne(plateforme, ou, titre, texte, brouillon, longueur, sous_video), SCHEMA, temperature=0.7)
    t = (r.get("texte") or "").strip().replace("—", ",").replace("–", ",")
    if not r.get("repondre") or len(t) < 60 or INTERDIT.search(t):
        return None
    return t


# ---------------------------------------------------------------- 1. pistes du radar
def fil_id(plateforme, piste):
    url = piste["url"]
    if plateforme == "reddit":
        m = re.search(r"/comments/([a-z0-9]+)", url)
        return m.group(1) if m else None
    if plateforme == "youtube":
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        v, lc = (q.get("v") or [None])[0], (q.get("lc") or [None])[0]
        return f"reponse:{lc}|{v}" if v and lc else None
    if plateforme == "facebook":
        return piste.get("ref") or url
    if plateforme == "quora":
        try:
            import quora
            qid = quora.lire_question(quora.session(), url)[0]
            return qid
        except BaseException as e:   # session() sort par SystemExit sans cookie
            print(f"  quora {url[:70]} : qid illisible ({str(e)[:80]})")
            return None


def depuis_radar(deja, n):
    pistes = sb_select("radar_pistes", "select=id,source,ref,url,auteur,titre,texte,reponse,langue,score"
                                       "&canal=eq.public&statut=eq.nouveau&score=gte.60&url=not.is.null"
                                       "&source=in.(reddit,quora,youtube,facebook_groupe)&order=score.desc&limit=200") or []
    # Alterner les plateformes (meilleure note d'abord dans chacune), sinon Quora prend toute la nuit.
    par_source = {}
    for p in pistes:
        par_source.setdefault(p["source"], []).append(p)
    pistes = [x for rang in __import__("itertools").zip_longest(*par_source.values()) for x in rang if x]
    faits, par_pf = 0, {}
    for p in pistes:
        if faits >= n:
            break
        if p["url"] in deja:
            continue
        pf = SOURCE_VERS_PLATEFORME[p["source"]]
        if par_pf.get(pf, 0) >= PAR_RESEAU[pf]:
            continue
        fid = fil_id(pf, p)
        if not fid:
            continue
        ou = {"reddit": "Reddit thread", "quora": "Quora question", "youtube": f"reply to a YouTube comment under the video « {p.get('titre')} »",
              "facebook": f"Facebook group « {p.get('titre')} »"}[pf]
        try:
            t = ecrire(pf, ou, p.get("titre") or "", p.get("texte") or "", p.get("reponse"))
        except Exception as e:
            print(f"  {pf} {p['url'][:70]} : {str(e)[:120]}")
            continue
        deja.add(p["url"])
        if not t:
            print(f"  passé (rien d'utile à ajouter) : {p['url'][:80]}")
            continue
        etiquette = {"reddit": (re.search(r"/r/([^/]+)", p["url"]) or [None, "reddit"])[1], "quora": "Radar",
                     "youtube": "Commentaire", "facebook": (p.get("titre") or "Groupe")[:40]}[pf]
        sb_insert(TABLE, [{"plateforme": pf, "subreddit": etiquette, "fil_id": fid, "fil_url": p["url"],
                           "fil_titre": (p.get("titre") or "")[:300], "texte": t, **statut_initial()}])
        faits += 1
        par_pf[pf] = par_pf.get(pf, 0) + 1
        print(f"  proposé {pf} (radar {p['score']}) : {(p.get('titre') or p['url'])[:80]}")
    return faits


# ---------------------------------------------------------------- 2. vidéos des concurrents
RECHERCHES = C.get("youtube_concurrents", [
    "Jobber review", "Housecall Pro review", "ServiceTitan review", "Jobber vs Housecall Pro",
    "Workiz review", "GorillaDesk review", "Jobber alternative", "Housecall Pro alternative",
    "best CRM for cleaning business", "best field service management software",
    "best software for HVAC business", "best app for lawn care business", "best plumbing business software",
    "logiciel gestion entreprise entretien ménager", "Jobber avis"])


def depuis_concurrents(deja, n):
    if n <= 0:
        return 0
    if not __import__("os").environ.get("COMPOSIO_CLE"):
        print("concurrents : pas de COMPOSIO_CLE, recherche YouTube sautée")
        return 0
    jour = dt.date.today().toordinal()
    requetes = [RECHERCHES[(jour * 3 + i) % len(RECHERCHES)] for i in range(C.get("recherches_nuit", 3))]
    apres = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=C.get("jours_video", 120))).strftime("%Y-%m-%dT%H:%M:%SZ")
    videos = []
    for q in requetes:
        try:
            r = outil("YOUTUBE_SEARCH_YOU_TUBE", {"q": q, "type": "video", "maxResults": 8, "order": "relevance",
                                                  "publishedAfter": apres,
                                                  "relevanceLanguage": "fr" if re.search(r"[éè]|avis|logiciel", q) else "en"})
        except Exception as e:
            print(f"  recherche « {q} » : {str(e)[:120]}")
            continue
        for it in r.get("items", []):
            vid = (it.get("id") or {}).get("videoId")
            sn = it.get("snippet") or {}
            if vid and sn.get("channelId") != CHAINE:
                videos.append((q, vid, sn))
    random.shuffle(videos)
    faits = 0
    for q, vid, sn in videos:
        if faits >= n:
            break
        url = f"https://www.youtube.com/watch?v={vid}"
        if url in deja:
            continue
        deja.add(url)
        titre = sn.get("title", "")
        try:
            t = ecrire("youtube", f"YouTube video from the channel « {sn.get('channelTitle')} » (found with « {q} »)",
                       titre, sn.get("description", ""), sous_video=True)
        except Exception as e:
            print(f"  vidéo {vid} : {str(e)[:120]}")
            continue
        if not t:
            continue
        sb_insert(TABLE, [{"plateforme": "youtube", "subreddit": "Vidéo concurrent", "fil_id": f"video:{vid}|{sn.get('channelId')}",
                           "fil_url": url, "fil_titre": titre[:300], "texte": t, **statut_initial()}])
        faits += 1
        print(f"  proposé youtube (concurrent) : {titre[:80]}")
    return faits


def proposer(essai=False, n=MAX_NUIT):
    deja = {r["fil_url"] for r in sb_select(TABLE, "select=fil_url&order=cree_le.desc&limit=5000") or [] if r.get("fil_url")}
    if essai:
        global sb_insert
        sb_insert = lambda table, lignes, upsert=None: print("   [essai]", lignes[0]["texte"][:300])  # noqa: E731
    a = depuis_radar(deja, n)
    b = depuis_concurrents(deja, min(C.get("concurrents_nuit", 2), n - a))
    if not essai:
        limite = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=C.get("expire_jours", 7))).isoformat()
        sb_update(TABLE, f"plateforme=in.(youtube,facebook)&statut=eq.propose&cree_le=lt.{limite}", {"statut": "expire"})
    print(f"{a} réponse(s) aux pistes du radar + {b} commentaire(s) sous des vidéos de concurrents proposés")


# ---------------------------------------------------------------- publier
def publier_youtube():
    maintenant = dt.datetime.now(dt.timezone.utc)
    recents = sb_select(TABLE, f"plateforme=eq.youtube&statut=eq.publie&publie_le=gt.{(maintenant - dt.timedelta(hours=24)).isoformat()}"
                               "&select=publie_le&order=publie_le.desc") or []
    if len(recents) >= C.get("youtube_max_jour", 8):
        return print("youtube : plafond du jour atteint")
    if recents and dt.datetime.fromisoformat(recents[0]["publie_le"]) > maintenant - dt.timedelta(minutes=C.get("youtube_ecart_min", 40)):
        return print("youtube : trop tôt depuis le dernier commentaire")
    c = (sb_select(TABLE, "plateforme=eq.youtube&statut=eq.approuve&select=id,fil_id,texte&order=approuve_le.asc&limit=1") or [None])[0]
    if not c:
        return print("youtube : rien d'approuvé")
    genre, reste = c["fil_id"].split(":", 1)
    try:
        if genre == "reponse":
            parent, video = reste.split("|", 1)
            rep = outil("YOUTUBE_CREATE_COMMENT_REPLY", {"parentId": parent, "textOriginal": c["texte"]})
            url = f"https://www.youtube.com/watch?v={video}&lc={rep.get('id') or parent}"
        else:
            video, chaine = reste.split("|", 1)
            rep = outil("YOUTUBE_POST_COMMENT", {"videoId": video, "channelId": chaine, "textOriginal": c["texte"]})
            cid = rep.get("id") or ((rep.get("snippet") or {}).get("topLevelComment") or {}).get("id")
            url = f"https://www.youtube.com/watch?v={video}" + (f"&lc={cid}" if cid else "")
        sb_update(TABLE, f"id=eq.{c['id']}", {"statut": "publie", "publie_le": maintenant.isoformat(), "url_commentaire": url})
        print("youtube : publié", url)
    except Exception as e:
        # Quota du jour épuisé ou limite passagère : reste approuvée, repart au prochain passage.
        passager = re.search(r"quota|rate ?limit|429|backendError", str(e), re.I)
        sb_update(TABLE, f"id=eq.{c['id']}", {"statut": "approuve" if passager else "echec", "erreur": str(e)[:500]})
        print("youtube :", "en attente (quota)" if passager else "échec", str(e)[:200])


def publier_facebook():
    """Approuvées → file de gestes du Mac (facebook/repondre). La contrainte unique évite les doublons."""
    from gestes import sb_insert_ignorer
    for c in sb_select(TABLE, "plateforme=eq.facebook&statut=eq.approuve&select=id,fil_url,fil_titre,texte") or []:
        sb_insert_ignorer("file_gestes", [{"plateforme": "facebook", "type": "repondre", "systeme": 14, "cible": c["fil_url"],
                                           "cible_nom": (c.get("fil_titre") or "")[:120], "message": c["texte"], "priorite": 70}])
        # La page doit être membre pour commenter : on demande l'adhésion au groupe (ignoré si déjà en file).
        groupe = c["fil_url"].split("/posts/")[0].rstrip("/") + "/"
        sb_insert_ignorer("file_gestes", [{"plateforme": "facebook", "type": "rejoindre_groupe", "systeme": 14, "cible": groupe,
                                           "cible_nom": (c.get("fil_titre") or "")[:120], "priorite": 80}])
        sb_update(TABLE, f"id=eq.{c['id']}", {"statut": "en_file"})
        print("facebook : en file pour le Mac :", c["fil_url"][:90])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "proposer":
        n = next((int(x[4:]) for x in sys.argv if x.startswith("--n=")), MAX_NUIT)
        proposer("--essai" in sys.argv, n)
    elif cmd == "publier":
        publier_youtube()
        publier_facebook()
    else:
        print(__doc__)
