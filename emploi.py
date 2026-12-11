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

Usage manuel : python3 emploi.py chercher [--essai] [--voir]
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


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "chercher":
        from playwright.sync_api import sync_playwright
        from reseaux import fermer
        with sync_playwright() as pw:
            try:
                trouver_groupes(pw, essai="--essai" in sys.argv, voir="--voir" in sys.argv, forcer=True)
            finally:
                fermer()
    else:
        print(__doc__)
