"""V12 du plan volume v3 (10 déc. 2026) : recruter des ORGANISATIONS de vente par les groupes Facebook.

Philippe : pas de vendeurs un à un ; des chefs d'équipe / propriétaires d'agences de vente, payés 900 $ CA par
client activé, à qui Crescendo fournit les prospects. Le système complet, sans geste de Philippe :

1. trouver_groupes() — 1 fois par JOUR (25 groupes neufs max) (appelé par reseaux.trouver, passage quotidien du navigateur) : recherche
   de groupes Facebook (RECHERCHES) depuis la page Crescendo CRM ; chaque groupe neuf entre dans
   crescendo.radar_groupes avec le statut « emploi » (le radar de prospects ne les lit pas).
2. volume-remplir (nuit) met les groupes « emploi » en file facebook/rejoindre_groupe (questions d'admission
   répondues par l'IA avec le motif « recrutement », groupes.py), puis facebook/publier_emploi une fois rejoints.
3. publier_emploi (ici) = même exécutant que publier_groupe : 1 publication par groupe par 7 jours, journal partagé.
4. Les candidats remplissent getcrescendo.ca/ca/careers/sales-partner : évalués par l'IA, liste de /crm/recrutement.

Usage manuel : python3 emploi.py chercher|lire [--essai] [--voir]
"""
import datetime as dt
import re
import sys
import urllib.parse

import gestes
from gestes import Blocage, executant, log, verifier_page

RECHERCHES = [
    "sales agency owners", "appointment setters and closers", "remote closers", "high ticket closers jobs",
    "commission only sales jobs", "remote sales jobs", "sales team leaders", "B2B sales jobs remote",
    "SaaS sales jobs", "outsourced sales agency", "call center owners", "BPO owners", "sales managers network",
    "remote appointment setter jobs", "cold calling jobs remote", "sales recruiters",
    "sales jobs Canada", "sales jobs USA", "sales jobs UK", "sales jobs Philippines", "work from home sales",
    "commission sales reps", "independent sales reps", "1099 sales reps", "telemarketing agency",
    "lead generation agency owners", "setter closer community", "remote sales careers", "sales hustlers",
    "emplois vente Québec", "vendeurs à commission", "représentants des ventes", "centre d'appels Montréal",
]
# 10 déc. 2026 (Philippe : « énorme volume de groupes chaque jour ») : recherche QUOTIDIENNE, plus hebdo.
PAR_SEMAINE = 25          # groupes neufs gardés par JOUR au plus (nom gardé pour compatibilité)
PAR_RECHERCHE = 6         # recherches faites par passage (rotation par jour)
EXCLUS = ("joins", "feed", "discover", "create", "notifications", "search")
PAR_REQUETE = 6           # une seule recherche ne remplit jamais le jour à elle seule

# Filtre de qualité (10 déc. 2026 : la 1re recherche quotidienne a ramené des groupes de ventes-débarras
# et une douzaine de « Sales team » internes). Le nom doit parler d'emploi / de vente comme métier.
BONS = re.compile(r"\b(closers?|setters?|appointment|recruit\w*|jobs?|hiring|careers?|emplois?|carri[eè]res?|remote|"
                  r"work from home|commission\w*|bpo|call cent\w*|centre d.appels?|telemarket\w*|lead gen\w*|"
                  r"sales (reps?|agents?|managers?|leaders?|professionals?|people|careers?|jobs?|agency|agencies|network|"
                  r"hustlers?|training|community|mastermind)|repr[ée]sentants?|vendeurs?|sdr|bdr|b2b|saas|high ticket|"
                  r"freelanc\w*|independent|1099|outsourc\w*|agency owners?)\b", re.I)
MAUVAIS = re.compile(r"garage|vendre|vends|vente de (tout|garage)|troc|donner|gratuit|costco|buy|sell(ing)?\b|swap|"
                     r"marketplace|yard|deals?|savings|coupons?|bargain|thrift|achat|kijiji|immobili|real estate|"
                     r"crypto|forex|mlm|network marketing|cash jobs|construction|charpent|menuis", re.I)


def bon_groupe(nom):
    nom = (nom or "").strip()
    return bool(nom) and bool(BONS.search(nom)) and not MAUVAIS.search(nom)


@executant("facebook", "publier_emploi")
def fb_publier_emploi(pw, g, voir=False):
    """Même geste que publier_groupe (texte en file, 1 fois/groupe/7 j via le journal partagé)."""
    from groupes import fb_publier
    return fb_publier(pw, g, voir)


def _marque():
    from navigateur import DOSSIER
    return DOSSIER / "emploi_groupes.semaine"


def semaine():
    """Marque de passage : le JOUR depuis le 10 déc. 2026 (une recherche par jour)."""
    return dt.date.today().isoformat()


def ids_de(page):
    """(id, nom) des groupes visibles dans une page de résultats."""
    liens = page.eval_on_selector_all('div[role="main"] a[href*="/groups/"]', "els => els.map(e => [e.href, e.innerText])")
    out = {}
    for href, nom in liens:
        m = re.search(r"/groups/([A-Za-z0-9._-]{4,80})/?$", href.split("?")[0])
        nom = (nom or "").strip().split("\n")[0]
        if not m or m.group(1) in EXCLUS:
            continue
        if nom and len(nom) >= 3 and not out.get(m.group(1)):
            out[m.group(1)] = nom[:120]
        out.setdefault(m.group(1), "")
    return out


def connus():
    return {x["cle"] for x in gestes.sb_select("radar_groupes", "select=cle&limit=100000")}


def inserer(lignes):
    from lib import _sb_entetes, env, http
    if lignes:
        http(f"{env('SUPABASE_URL')}/rest/v1/radar_groupes?on_conflict=cle", lignes,
             _sb_entetes({"Prefer": "resolution=ignore-duplicates,return=minimal"}), "POST")


def trouver_groupes(pw, essai=False, voir=False, forcer=False):
    from reseaux import attendre, contexte, page_de
    marque = _marque()
    if not forcer and marque.exists() and marque.read_text().strip() == semaine():
        return log("emploi : groupes déjà cherchés aujourd'hui")
    if not any(c["name"] == "c_user" for c in contexte(pw, "facebook", voir).cookies("https://www.facebook.com")):
        return log("facebook : PAS connecté (python3 navigateur.py connexion facebook)")
    page = page_de(pw, "facebook", voir)
    deja = connus()
    debut = (dt.date.today().toordinal() * PAR_RECHERCHE) % len(RECHERCHES)
    requetes = (RECHERCHES[debut:] + RECHERCHES[:debut])[:PAR_RECHERCHE]
    neufs = {}
    try:
        for q in requetes:
            if len(neufs) >= PAR_SEMAINE:
                break
            page.goto("https://www.facebook.com/search/groups/?q=" + urllib.parse.quote(q), wait_until="domcontentloaded")
            attendre(page, 5, 8)
            verifier_page(page, "facebook")
            for _ in range(3):
                page.mouse.wheel(0, 3000)
                attendre(page, 1.2, 2.2)
            trouves = ids_de(page)
            pris = 0
            for gid, nom in trouves.items():
                if pris >= PAR_REQUETE or not bon_groupe(nom):
                    continue
                if gid not in deja and gid not in neufs and len(neufs) < PAR_SEMAINE:
                    pris += 1
                    neufs[gid] = {"cle": gid, "url": f"https://www.facebook.com/groups/{gid}", "nom": nom or None,
                                  "marche": "monde", "metier": "recrutement", "statut": "emploi", "pertinence": 75,
                                  "trouve_par": f"V12 : {q}", "trouve_le": dt.datetime.now(dt.timezone.utc).isoformat()}
            log(f"emploi « {q} » : {len(trouves)} groupes vus, {len(neufs)} neufs au total")
    except Blocage as b:
        log(f"emploi : blocage pendant la recherche ({b})")
        if not essai:
            gestes.mettre_en_pause("facebook", b.motif, "recherche de groupes d'emploi")
    if essai:
        for n in list(neufs.values())[:15]:
            log(f"  (essai) {n['nom']} — {n['url']}")
        return log(f"emploi : {len(neufs)} groupes neufs (essai, rien d'écrit)")
    inserer(list(neufs.values()))
    marque.write_text(semaine())
    log(f"emploi : {len(neufs)} groupes d'emploi/vente ajoutés (rejoints puis publiés par la file)")


# ───────────────────────── Lecture des groupes d'emploi → pipeline de recrutement ─────────────────────────
# Philippe (11 déc. 2026) : « voir les groupes pour trouver les gens qui ont répondu à notre publication ou à une
# autre publication, mais qui seraient pertinents pour la nôtre, et les mettre dans le pipeline ».
# 1 passage par jour (dans reseaux.trouver) : jusqu'à LIRE_PAR_JOUR groupes d'emploi (publics, ou privés une fois membre), les
# publications récentes + leurs commentaires visibles. L'IA garde les chefs d'équipe de vente, propriétaires
# d'agences / centres d'appels / BPO, setters-closers qui cherchent une offre, et TOUTE personne qui montre de
# l'intérêt sous NOTRE annonce. Score ≥ SEUIL_CANDIDAT → crescendo.candidats (colonne « Reçu »). Le profil Facebook va dans le champ du lien (bouton de la fiche). Personne n'est contacté par le robot.

LIRE_PAR_JOUR = 15
SEUIL_CANDIDAT = 60
NOUS = re.compile(r"crescendo", re.I)

EXTRAIRE = r"""() => {
  // Structure vue le 11 déc. 2026 : div[role=feed] > un enfant par publication ; message dans
  // [data-ad-preview=message] ; auteur = h2/h3 a ; commentaires = div[role=article][aria-label="Commentaire de X il y a…"].
  const propre = (u) => { try { const x = new URL(u, location.href); x.search = ''; return x.href.replace(/\/$/, ''); } catch (e) { return null; } };
  const profil = (a) => {
    if (!a) return null;
    const m = a.href.match(/\/groups\/[^/]+\/user\/(\d+)/) || a.href.match(/profile\.php\?id=(\d+)/);
    if (m) return 'https://www.facebook.com/profile.php?id=' + m[1];
    const u = propre(a.href);
    return u && !/\/groups\/|\/hashtag\/|\/photo|\/watch|\/reel|\/events\//.test(u) ? u : null;
  };
  const nomDe = (l) => (l || '').replace(/^(Comment by|Reply by|Commentaire de|Réponse de)\s+/i, '')
    .replace(/\s+(il y a .*|\d+\s*\w+\s*ago|a (few|\d+) .* ago|an? \w+ ago)$/i, '').trim();
  const out = [];
  const feed = document.querySelector('div[role="feed"]');
  for (const post of feed ? feed.children : []) {
    const msg = post.querySelector('[data-ad-preview="message"], [data-ad-comet-preview="message"]');
    const tete = [...post.querySelectorAll('h2 a, h3 a')].find(a => a.innerText.trim());
    if (!msg && !tete) continue;
    const texte = (msg ? msg.innerText : '').trim();
    const lien = [...post.querySelectorAll('a[href*="/posts/"], a[href*="/permalink/"]')].map(a => propre(a.href))[0] || null;
    const coms = [];
    for (const c of post.querySelectorAll('div[role="article"][aria-label]')) {
      const nom = nomDe(c.getAttribute('aria-label'));
      const a = c.querySelector('a[href*="/user/"], a[href*="profile.php"]');
      const t = [...c.querySelectorAll('div[dir="auto"]')].map(d => d.innerText.trim()).filter(Boolean)
        .filter((v, i, arr) => arr.indexOf(v) === i).join(' ').slice(0, 600);
      if (nom && t) coms.push({ auteur: nom, profil: profil(a), texte: t });
    }
    out.push({ auteur: tete ? tete.innerText.trim() : '', profil: profil(tete), texte: texte.slice(0, 1500), lien, commentaires: coms.slice(0, 15) });
  }
  return out;
}"""

NOTER = """Tu tries des personnes trouvées dans des groupes Facebook d'emploi et de vente pour Crescendo, un logiciel (CRM +
automatisation) pour entreprises de services résidentiels. Crescendo recrute des ORGANISATIONS DE VENTE : chefs d'équipe de
vente, propriétaires d'agences de vente, de centres d'appels ou de BPO, qui ont (ou montent) une équipe de setters et de
closers, payés 900 $ CA par client activé, prospects fournis. On ne veut PAS de vendeurs isolés sans équipe, de chercheurs
d'emploi salarié, de recruteurs qui vendent leurs services, de MLM, ni d'annonces d'autres entreprises (sauf si l'auteur
dirige lui-même une équipe de vente qui cherche des offres/campagnes : c'est une cible). Une agence de marketing, de
génération de leads ou un prestataire qui PROPOSE ses services à des propriétaires d'entreprises = score 0 (c'est un
vendeur qui cherche des clients, pas une équipe qui cherche une offre à vendre), sauf s'il dit vendre pour d'autres à la
commission ou chercher des campagnes/offres. Dans le doute, score bas.
Score 0-100 : 80+ = dirige clairement une équipe/agence/centre d'appels et cherche des offres, campagnes ou clients ;
60-79 = profil probable (setter/closer expérimenté qui parle de monter une équipe, propriétaire de BPO, ou toute personne
qui répond avec intérêt sous NOTRE annonce Crescendo) ; moins de 60 = le reste.
Pour chaque personne : id, score, raison (une phrase en français), resume (une phrase en français : qui c'est, ce qu'il cherche).
Personnes :
"""
SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "integer"}, "score": {"type": "integer"}, "raison": {"type": "string"}, "resume": {"type": "string"}},
    "required": ["id", "score", "raison", "resume"]}}


def _groupes_a_lire():
    """Tous les groupes d'emploi (les publics se lisent sans être membre, test du 11 déc.), les moins récemment lus d'abord."""
    gs = gestes.sb_select("radar_groupes", "select=cle,url,nom,dernier_lu,lus,bons&statut=eq.emploi&limit=5000")
    return sorted(gs, key=lambda g: g.get("dernier_lu") or "")


def _deja_candidats():
    l = gestes.sb_select("candidats", "select=linkedin,nom&limit=100000")
    return {x["linkedin"] for x in l if x.get("linkedin")}, {(x["nom"] or "").lower() for x in l}


def _lire_groupe(page, g):
    from groupes import ouvrir_groupe
    from reseaux import attendre
    ouvrir_groupe(page, g["url"].rstrip("/") + "/?sorting_setting=CHRONOLOGICAL")
    if not page.locator('div[role="feed"]').count():
        return None   # groupe privé dont on n'est pas encore membre : on relira plus tard
    for _ in range(10):
        page.mouse.wheel(0, 2500)
        attendre(page, 1.5, 2.8)
    # Pas de clic sur « plus de commentaires » : ça ouvre la publication en fenêtre (test du 11 déc.).
    return page.evaluate(EXTRAIRE)


def _personnes(pubs, groupe):
    """Aplatit publications + commentaires en personnes à noter (sans la page Crescendo elle-même)."""
    gens = []
    for p in pubs:
        notre = bool(NOUS.search(p.get("auteur") or "")) or "getcrescendo" in (p.get("texte") or "")
        if not notre and p.get("auteur") and p.get("texte"):
            gens.append({"auteur": p["auteur"], "profil": p.get("profil"), "texte": p["texte"], "lien": p.get("lien"),
                         "ou": "publication", "groupe": groupe})
        for c in p.get("commentaires") or []:
            if NOUS.search(c["auteur"]):
                continue
            gens.append({"auteur": c["auteur"], "profil": c.get("profil"), "texte": c["texte"], "lien": p.get("lien"),
                         "ou": "commentaire sous NOTRE annonce" if notre else "commentaire", "groupe": groupe,
                         "contexte": "" if notre else (p.get("texte") or "")[:300]})
    return gens


def lire_groupes(pw, essai=False, voir=False, forcer=False, limite=LIRE_PAR_JOUR):
    """Lit les groupes d'emploi rejoints et met les bons profils dans le pipeline de recrutement."""
    from lib import gemini, sb_insert
    from reseaux import page_de
    marque = _marque().with_name("emploi_lecture.jour")
    if not forcer and marque.exists() and marque.read_text().strip() == dt.date.today().isoformat():
        return log("emploi : groupes déjà lus aujourd'hui")
    t = dt.datetime.now(dt.timezone.utc).isoformat()
    if any(p["plateforme"] == "facebook" and (p.get("pause_jusqua") or "") > t for p in gestes.plafonds()):
        return log("emploi : facebook en pause, lecture remise")
    page = page_de(pw, "facebook", voir)
    profils, noms = _deja_candidats()
    ajoutes, lus = [], 0
    for g in _groupes_a_lire():
        if lus >= limite:
            break
        try:
            pubs = _lire_groupe(page, g)
        except Blocage as b:
            log(f"emploi : blocage pendant la lecture ({b})")
            if not essai:
                gestes.mettre_en_pause("facebook", b.motif, "lecture des groupes d'emploi")
            break
        except Exception as e:
            log(f"emploi : lecture de {g['nom']} impossible ({str(e)[:120]})")
            continue
        if pubs is None:
            log(f"emploi : {g['nom']} — adhésion pas encore acceptée")
            continue
        lus += 1
        gens = [x for x in _personnes(pubs, g["nom"])
                if (x.get("profil") or "") not in profils and x["auteur"].lower() not in noms]
        uniques = {}
        for x in gens:   # une personne = une ligne (le texte le plus long)
            k = x.get("profil") or x["auteur"].lower()
            if k not in uniques or len(x["texte"]) > len(uniques[k]["texte"]):
                uniques[k] = x
        gens = list(uniques.values())[:60]
        bons = 0
        if gens:
            liste = "\n".join(f'{i}. {x["auteur"]} ({x["ou"]}) : « {x["texte"][:500]} »'
                              + (f' [sous : « {x["contexte"][:200]} »]' if x.get("contexte") else "") for i, x in enumerate(gens))
            try:
                notes = gemini(NOTER + liste, SCHEMA, temperature=0.2) or []
            except Exception as e:
                log(f"emploi : notation impossible ({str(e)[:120]})")
                notes = []
            for n in notes:
                if not isinstance(n, dict) or n.get("id") is None or not 0 <= n["id"] < len(gens) or n.get("score", 0) < SEUIL_CANDIDAT:
                    continue
                x = gens[n["id"]]
                bons += 1
                resume = (f"Groupe : {x['groupe']}\nOù : {x['ou']}\n" + (f"Publication : {x['lien']}\n" if x.get("lien") else "")
                          + f"\n« {x['texte'][:900]} »\n\nPourquoi : {n['raison']}")
                ajoutes.append({
                    "nom": x["auteur"][:120], "telephone": "", "courriel": None, "poste": "iso", "statut": "recu",
                    "linkedin": x.get("profil"), "score": n["score"],
                    "reponses": {"source": "groupe Facebook", "poste": "Organisation de vente (ISO)", "resume": resume,
                                 "profil": x.get("profil"), "groupe": x["groupe"]},
                    "evaluation": {"resume": n["resume"], "forces": [n["raison"]], "risques": ["Trouvé dans un groupe Facebook : rien de vérifié"],
                                   "questions_entrevue": ["Combien de personnes dans ton équipe aujourd'hui ?", "Quelles offres vendez-vous en ce moment ?"]},
                })
                if x.get("profil"):
                    profils.add(x["profil"])
                noms.add(x["auteur"].lower())
        log(f"emploi : {g['nom']} — {len(pubs)} publications, {len(gens)} personnes, {bons} pour le pipeline")
        if not essai:
            from lib import sb_update
            sb_update("radar_groupes", f"cle=eq.{g['cle']}", {"dernier_lu": dt.datetime.now(dt.timezone.utc).isoformat(),
                                                              "lus": (g.get("lus") or 0) + len(gens), "bons": (g.get("bons") or 0) + bons})
    if essai:
        for a in ajoutes[:20]:
            log(f"  (essai) {a['score']} {a['nom']} — {a['evaluation']['resume']}")
        return log(f"emploi : {len(ajoutes)} personnes iraient au pipeline (essai, rien d'écrit)")
    if ajoutes:
        sb_insert("candidats", ajoutes)   # pas de courriel : la boîte d'alerte n'est pas sur le Mac (et le pipeline suffit)
    marque.write_text(dt.date.today().isoformat())
    log(f"emploi : {lus} groupes lus, {len(ajoutes)} personnes ajoutées au pipeline de recrutement")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "lire":
        from playwright.sync_api import sync_playwright
        from reseaux import fermer
        with sync_playwright() as pw:
            try:
                lire_groupes(pw, essai="--essai" in sys.argv, voir="--voir" in sys.argv, forcer=True)
            finally:
                fermer()
    elif len(sys.argv) > 1 and sys.argv[1] == "chercher":
        from playwright.sync_api import sync_playwright
        from reseaux import fermer
        with sync_playwright() as pw:
            try:
                trouver_groupes(pw, essai="--essai" in sys.argv, voir="--voir" in sys.argv, forcer=True)
            finally:
                fermer()
    else:
        print(__doc__)
