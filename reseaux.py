"""V4 du plan volume v3 (10 déc. 2026) : on écrit en premier sur Instagram et TikTok.

Depuis les comptes d'entreprise Crescendo seulement (@crescendocrm), jamais les comptes persos.

  1. `trouver` (1 fois par jour, sur le Mac) : recherche métier × ville sur Instagram et TikTok,
     garde les comptes d'entreprise de services résidentiels, écrit UNE ligne unique (Gemini, secours
     Claude) sans lien ni chiffre, et met un geste « suivre » dans crescendo.file_gestes (système 4).
  2. Exécutant « suivre » : suit le compte ; s'il porte un message, il met le DM en file pour le
     lendemain (on suit d'abord, on écrit ensuite : ça ressemble à un humain).
  3. Exécutant « dm » : ouvre la conversation et envoie la ligne. Sur TikTok, seuls les mutuels
     peuvent recevoir un DM : sinon le geste revient dans 3 jours (4 essais, puis annulé).
     Les DM des influenceurs (V2, système 2) passent par le même exécutant.

Plafonds, heures, délais et pause 48 h au premier blocage : gestes.py (socle).

    python3 reseaux.py trouver [--essai]     # remplit la file (--essai : affiche sans écrire)
    python3 reseaux.py essai <url> [--voir]  # ouvre le profil et dit ce que le robot y voit, sans rien faire
"""
import datetime as dt
import random
import re
import sys
import urllib.parse

import gestes
from gestes import Blocage, Reporter, Annuler, executant, log, verifier_page

CONTEXTES = {}   # plateforme -> contexte Playwright ouvert pendant une boucle

# Métiers visés (services résidentiels) et villes : FR au Québec, EN ailleurs au Canada.
METIERS = {
    "fr": ["plombier", "électricien", "entrepreneur général", "rénovation", "couvreur", "paysagiste",
           "entretien ménager", "déneigement", "climatisation", "peintre en bâtiment", "extermination",
           "nettoyage de vitres", "menuisier", "excavation", "pavage"],
    "en": ["plumber", "electrician", "general contractor", "renovation", "roofing", "landscaping",
           "cleaning services", "snow removal", "hvac", "painter", "pest control", "window cleaning",
           "handyman", "pressure washing", "junk removal"],
}
VILLES = {
    "fr": ["Montréal", "Longueuil", "Laval", "Québec", "Gatineau", "Sherbrooke", "Brossard",
           "Terrebonne", "Saint-Jean-sur-Richelieu", "Lévis", "Trois-Rivières", "Drummondville"],
    "en": ["Toronto", "Ottawa", "Mississauga", "Calgary", "Edmonton", "Vancouver", "Winnipeg",
           "Hamilton", "Halifax", "Kitchener", "London Ontario", "Surrey", "Barrie", "Oshawa"],
}
# Indices qu'un compte est une entreprise de services (nom ou bio).
SIGNES_ENTREPRISE = re.compile(
    r"inc\b|ltée|ltd|enr\b|services?|entrepreneur|contractor|rénovation|renovation|plomb|plumb|électri|electric|"
    r"toiture|roof|paysag|landscap|ménage|cleaning|nettoyage|déneig|snow|hvac|climatis|chauffage|heating|peint|paint|"
    r"extermin|pest|menuis|carpent|handyman|excavat|pavage|paving|rbq|licen[cs]ed|insured|assuré|free (estimate|quote)|"
    r"soumission gratuite|estimation gratuite|devis", re.I)
# Indices que l'entreprise est au Canada (ville visée, province, indicatif régional).
SIGNES_CANADA = re.compile(
    r"canada|🇨🇦|québec|quebec|\bqc\b|montr[ée]al|rive[- ]sud|laval|longueuil|gatineau|sherbrooke|brossard|terrebonne|"
    r"saint-jean|l[ée]vis|trois-rivi[èe]res|drummondville|ontario|\bon\b|\bgta\b|toronto|ottawa|mississauga|brampton|"
    r"hamilton|kitchener|london|barrie|oshawa|durham|york region|alberta|calgary|edmonton|british columbia|\bbc\b|"
    r"vancouver|surrey|burnaby|manitoba|winnipeg|halifax|nova scotia|saskatoon|regina|"
    r"\b(514|450|438|418|581|819|873|416|647|437|905|289|365|613|343|705|519|226|403|587|825|780|604|778|236|250|204|431|902|782|306|639)\b", re.I)
LIEN = re.compile(r"https?://|www\.|\.(com|ca|net|org|io|shop)\b|\d{3}[\s.-]?\d{3}[\s.-]?\d{4}", re.I)

CONSIGNES = """Tu écris le PREMIER message privé (DM) de Crescendo CRM à une entreprise de services résidentiels
trouvée sur {plateforme}. Crescendo CRM : logiciel + mise en place (texto automatique aux appels manqués, CRM,
soumissions avec relances, facturation, avis Google, site web).
Règles absolues :
- UNE phrase, deux très courtes au maximum, ton humain et direct, propre à CETTE entreprise (reprends un détail
  précis de son nom ou de sa bio : métier, ville, spécialité) ;
- AUCUN lien, aucune URL, aucun numéro, aucun prix, aucun chiffre inventé, aucun emoji ;
- finir par une question simple sur leur façon de gérer les appels manqués, les soumissions ou les relances ;
- n'appelle personne par un prénom sauf s'il est écrit tel quel dans le nom ou la bio ; jamais de nom de famille ;
  signature facultative « {prenom} » ;
- ne mentionne une ville ou une région que si elle est dans le nom ou la bio ;
- langue : {langue}.
Compte : @{handle} — {nom}
Bio : \"\"\"{bio}\"\"\"
Réponds avec le message seulement."""


# ---------------------------------------------------------------- navigateur
def contexte(pw, plateforme, voir=False):
    """Un contexte par plateforme pendant la boucle (le profil persistant ne s'ouvre qu'une fois)."""
    if plateforme not in CONTEXTES:
        import navigateur
        CONTEXTES[plateforme] = navigateur.navigateur(pw, plateforme, voir)
    return CONTEXTES[plateforme]


def fermer():
    for ctx in CONTEXTES.values():
        try:
            ctx.close()
        except Exception:
            pass
    CONTEXTES.clear()


def page_de(pw, plateforme, voir):
    ctx = contexte(pw, plateforme, voir)
    return ctx.pages[0] if ctx.pages else ctx.new_page()


def attendre(page, a=1.5, b=3.5):
    page.wait_for_timeout(int(random.uniform(a, b) * 1000))


def fermer_fenetres(page):
    """Fenêtres sans danger (notifications, cookies) : on les ferme pour ne pas les prendre pour un blocage."""
    for texte in ("Not Now", "Not now", "Plus tard", "Pas maintenant", "Decline optional cookies",
                  "Allow all cookies", "Got it", "Compris", "Skip", "Passer"):
        try:
            b = page.get_by_role("button", name=texte, exact=True)
            if b.count() and b.first.is_visible():
                b.first.click(timeout=2000)
                page.wait_for_timeout(600)
        except Exception:
            pass


def handle(url):
    url = url.split("#")[0]
    m = re.search(r"tiktok\.com/@([\w.]+)", url) or re.search(r"instagram\.com/([\w.]+)/?$", url.split("?")[0])
    return m.group(1) if m else None


def profil_url(plateforme, h):
    return f"https://www.instagram.com/{h}/" if plateforme == "instagram" else f"https://www.tiktok.com/@{h}"


def aller_au_profil(page, plateforme, cible):
    """La cible peut être un profil ou une publication (radar) : on remonte à l'auteur."""
    cible = cible.split("#")[0]
    page.goto(cible, wait_until="domcontentloaded")
    attendre(page, 3, 5)
    verifier_page(page, plateforme)
    fermer_fenetres(page)
    if plateforme == "instagram" and re.search(r"/(p|reel|reels)/", cible):
        lien = page.locator('header a[href^="/"][role="link"], article header a[href^="/"]').first
        if not lien.count():
            raise Annuler("auteur de la publication introuvable")
        page.goto("https://www.instagram.com" + lien.get_attribute("href"), wait_until="domcontentloaded")
        attendre(page, 3, 5)
    elif plateforme == "tiktok" and "/video/" in cible:
        page.goto(cible.split("/video/")[0], wait_until="domcontentloaded")
        attendre(page, 3, 5)
    try:   # page dynamique : on attend que l'en-tête du profil soit là
        page.locator('[data-e2e="follow-button"]' if plateforme == "tiktok"
                     else "header section, main header").first.wait_for(timeout=25000)
        attendre(page, 1, 2)
    except Exception:
        pass
    verifier_page(page, plateforme)
    fermer_fenetres(page)
    corps = page.inner_text("body", timeout=8000)[:3000].lower()
    if re.search(r"sorry, this page isn'?t available|couldn'?t find this account|this account (is|was) (private|banned)|"
                 r"cette page n'?est pas disponible|ce compte est privé", corps):
        raise Annuler("compte introuvable ou privé")


def bouton(page, noms, portee="main"):
    """Premier bouton visible dont le texte est exactement un des noms."""
    for nom in noms:
        b = page.locator(portee).get_by_role("button", name=nom, exact=True)
        for i in range(min(b.count(), 4)):
            if b.nth(i).is_visible():
                return b.nth(i)
    return None


# ---------------------------------------------------------------- Instagram
@executant("instagram", "suivre")
def ig_suivre(pw, g, voir=False):
    page = page_de(pw, "instagram", voir)
    aller_au_profil(page, "instagram", g["cible"])
    if bouton(page, ["Following", "Requested", "Abonné(e)", "Abonné", "Demandé"], "header"):
        log("   déjà suivi")
    else:
        b = bouton(page, ["Follow", "Follow Back", "S’abonner", "S'abonner", "Suivre"], "header")
        if not b:
            raise RuntimeError("bouton Follow introuvable")
        b.click()
        attendre(page)
        verifier_page(page, "instagram")
        if not bouton(page, ["Following", "Requested", "Abonné(e)", "Abonné", "Demandé"], "header"):
            raise Blocage("action_bloquee", "le bouton Follow n'a pas changé")
    planifier_dm(g, page.url)


def ig_composer(page):
    return page.locator('div[role="textbox"][contenteditable="true"], div[aria-label="Message"][contenteditable="true"]').first


@executant("instagram", "dm")
def ig_dm(pw, g, voir=False):
    message = propre(g.get("message"))
    relance_permise(g)
    page = page_de(pw, "instagram", voir)
    aller_au_profil(page, "instagram", g["cible"])
    h = handle(page.url)
    b = bouton(page, ["Message", "Envoyer un message"], "header")
    if b:
        b.click()
    else:   # pas de bouton sur le profil : nouvelle conversation par la recherche
        if not h:
            raise Annuler("nom de compte introuvable")
        page.goto("https://www.instagram.com/direct/new/", wait_until="domcontentloaded")
        attendre(page, 3, 5)
        fermer_fenetres(page)
        page.locator('input[name="queryBox"], input[placeholder*="Search" i], input[placeholder*="Rechercher" i]').first.fill(h)
        attendre(page, 2.5, 4)
        page.get_by_text(h, exact=True).first.click()
        attendre(page)
        (bouton(page, ["Chat", "Next", "Discuter", "Suivant"], "body") or page.get_by_role("button", name="Chat")).click()
    page.wait_for_timeout(6000)
    verifier_page(page, "instagram")
    fermer_fenetres(page)
    zone = ig_composer(page)
    zone.wait_for(timeout=20000)
    if conversation_existante(page, message):
        raise Annuler("conversation déjà commencée")
    envoyer(page, zone, message)
    verifier_page(page, "instagram")
    if not page.get_by_text(message[:40], exact=False).count():
        raise RuntimeError("le message n'apparaît pas dans la conversation")


# ---------------------------------------------------------------- TikTok
@executant("tiktok", "suivre")
def tt_suivre(pw, g, voir=False):
    page = page_de(pw, "tiktok", voir)
    aller_au_profil(page, "tiktok", g["cible"])
    b = page.locator('[data-e2e="follow-button"]').first
    if not b.count():
        b = bouton(page, ["Follow", "Suivre", "Follow back", "Suivre en retour"], "body")
        if not b:
            raise RuntimeError("bouton Follow introuvable")
    texte = (b.inner_text(timeout=3000) or "").strip().lower()
    if texte in ("following", "friends", "abonnements", "amis", "message", "abonné(e)"):
        log("   déjà suivi")
    else:
        b.click()
        attendre(page)
        verifier_page(page, "tiktok")
    planifier_dm(g, page.url.split("?")[0])


@executant("tiktok", "dm")
def tt_dm(pw, g, voir=False):
    message = propre(g.get("message"))
    relance_permise(g)
    page = page_de(pw, "tiktok", voir)
    aller_au_profil(page, "tiktok", g["cible"])
    b = page.locator('[data-e2e="message-button"]').first
    if not b.count() or not b.is_visible():
        b = bouton(page, ["Message", "Envoyer un message"], "body")
    if not b:
        raise Reporter(3, "pas mutuel : TikTok ne permet le DM qu'aux comptes qui nous suivent aussi")
    b.click()
    page.wait_for_timeout(7000)
    verifier_page(page, "tiktok")
    fermer_fenetres(page)
    zone = page.locator('[data-e2e="message-input-area"] [contenteditable="true"], div[contenteditable="true"][role="textbox"]').first
    try:
        zone.wait_for(timeout=20000)
    except Exception:
        raise Reporter(3, "zone de message fermée (pas mutuel ou messages restreints)")
    if conversation_existante(page, message):
        raise Annuler("conversation déjà commencée")
    envoyer(page, zone, message)
    verifier_page(page, "tiktok")
    corps = page.inner_text("body", timeout=5000).lower()
    if re.search(r"can'?t send|unable to send|message failed|impossible d'?envoyer", corps):
        raise Reporter(3, "TikTok a refusé l'envoi")


# ---------------------------------------------------------------- commun
def relance_permise(g):
    """Une relance (cible « …#relance ») part seulement si le 1er DM au même compte est parti."""
    if not g["cible"].endswith("#relance"):
        return
    base = urllib.parse.quote(g["cible"][: -len("#relance")], safe="")
    premier = gestes.sb_select("file_gestes", f"select=statut&plateforme=eq.{g['plateforme']}&type=eq.dm&cible=eq.{base}")
    statut = premier[0]["statut"] if premier else None
    if statut == "fait":
        return
    if statut in ("a_faire", "en_cours"):
        raise Reporter(3, "relance : le 1er DM n'est pas encore parti")
    raise Annuler(f"relance sans 1er DM envoyé ({statut or 'aucun'})")


def propre(message):
    """Le 1er message : texte seul. Un lien, un numéro ou un message vide = geste annulé, jamais envoyé."""
    m = (message or "").strip()
    if not m:
        raise Annuler("aucun message écrit")
    if LIEN.search(m):
        raise Annuler("lien ou numéro dans le message")
    return m


def conversation_existante(page, message):
    """Ne jamais écrire deux fois : si le fil montre déjà ce message, on s'arrête."""
    try:
        return page.get_by_text(message[:40], exact=False).count() > 0
    except Exception:
        return False


def envoyer(page, zone, message):
    zone.click()
    lignes = message.split("\n")
    for i, ligne in enumerate(lignes):
        if i:
            page.keyboard.press("Shift+Enter")
        if ligne:
            page.keyboard.type(ligne, delay=random.randint(25, 70))
    attendre(page, 0.8, 1.8)
    page.keyboard.press("Enter")
    page.wait_for_timeout(4000)


def planifier_dm(g, url):
    """Après « suivre » : le DM part le lendemain (ou plus tard sur TikTok, le temps qu'il nous suive)."""
    if not g.get("message"):
        return
    h = handle(url) or handle(g["cible"])
    cible = profil_url(g["plateforme"], h) if h else g["cible"]
    jours = 1 if g["plateforme"] == "instagram" else 2
    gestes.sb_insert_ignorer("file_gestes", [{
        "plateforme": g["plateforme"], "type": "dm", "systeme": g.get("systeme") or 4, "cible": cible,
        "cible_nom": g.get("cible_nom"), "message": g["message"], "prospect_id": g.get("prospect_id"),
        "priorite": g.get("priorite") or 50,
        "planifie_pour": (gestes.maintenant().date() + dt.timedelta(days=jours)).isoformat()}])


# ---------------------------------------------------------------- recherche d'entreprises
def recherches(n):
    """n couples (requête, langue) au hasard, sans répéter dans la journée."""
    toutes = [(f"{m} {v}", lg) for lg in ("fr", "en") for m in METIERS[lg] for v in VILLES[lg]]
    random.Random(gestes.maintenant().date().isoformat()).shuffle(toutes)
    return toutes[:n]


def ig_chercher(page, requete):
    """Comptes trouvés par la recherche Instagram (session du compte Crescendo)."""
    r = page.request.get("https://www.instagram.com/web/search/topsearch/?context=user&query=" + urllib.parse.quote(requete),
                         headers={"x-ig-app-id": "936619743392459", "x-requested-with": "XMLHttpRequest"})
    if r.status != 200:
        raise Blocage("action_bloquee", f"recherche Instagram {r.status}")
    out = []
    for u in (r.json().get("users") or []):
        u = u.get("user") or {}
        if u.get("username") and not u.get("is_private"):
            out.append({"handle": u["username"], "nom": u.get("full_name") or u["username"]})
    return out


def ig_bio(page, h):
    r = page.request.get(f"https://www.instagram.com/api/v1/users/web_profile_info/?username={h}",
                         headers={"x-ig-app-id": "936619743392459"})
    if r.status != 200:
        return None
    u = (r.json().get("data") or {}).get("user") or {}
    return {"bio": u.get("biography") or "", "entreprise": bool(u.get("is_business_account") or u.get("is_professional_account")),
            "categorie": u.get("category_name") or u.get("business_category_name") or "",
            "abonnes": (u.get("edge_followed_by") or {}).get("count", 0), "prive": u.get("is_private")}


def tt_chercher(page, requete):
    page.goto("https://www.tiktok.com/search/user?q=" + urllib.parse.quote(requete), wait_until="domcontentloaded")
    page.wait_for_timeout(7000)
    verifier_page(page, "tiktok")
    fermer_fenetres(page)
    out, vus = [], set()
    liens = page.locator('[data-e2e="search-user-results"] a[href*="/@"], [data-e2e="search-user-container"] a[href*="/@"]')
    for i in range(min(liens.count(), 40)):
        try:
            href = liens.nth(i).get_attribute("href") or ""
            h = handle("https://www.tiktok.com" + href if href.startswith("/") else href)
            texte = liens.nth(i).inner_text(timeout=2000)
        except Exception:
            continue
        lignes = [l.strip() for l in texte.split("\n") if l.strip()]
        if not h or h in vus or len(lignes) < 2:
            continue
        vus.add(h)
        out.append({"handle": h, "nom": lignes[0], "bio": " ".join(lignes[2:])[:400]})
    return out


def fb_chercher(page, requete):
    """Pages d'entreprise trouvées par la recherche Facebook (compte qui agit comme la page Crescendo CRM)."""
    page.goto("https://www.facebook.com/search/pages?q=" + urllib.parse.quote(requete), wait_until="domcontentloaded")
    page.wait_for_timeout(int(random.uniform(6, 9) * 1000))
    verifier_page(page, "facebook")
    out, vus = [], set()
    for a in page.locator('div[role="feed"] a[role="presentation"][href*="facebook.com/"]').all()[:20]:
        try:
            href = (a.get_attribute("href") or "").split("?")[0].split("&__tn__")[0]
            if "profile.php" in (a.get_attribute("href") or ""):
                href = (a.get_attribute("href") or "").split("&")[0]
            carte = a.locator("xpath=ancestor::div[@role='article'][1]")
            texte = carte.inner_text(timeout=2000) if carte.count() else ""
        except Exception:
            continue
        lignes = [l.strip() for l in texte.split("\n") if l.strip() and l.strip() not in ("Suivre", "Follow", "Aimer", "Like")]
        if not href or href in vus or not lignes:
            continue
        vus.add(href)
        out.append({"handle": href, "nom": lignes[0], "bio": " · ".join(lignes[1:])[:400], "url": href})
    return out


def tt_bio(page, h):
    page.goto(profil_url("tiktok", h), wait_until="domcontentloaded")
    page.wait_for_timeout(int(random.uniform(4, 6.5) * 1000))
    verifier_page(page, "tiktok")
    morceaux = []
    for sel in ('[data-e2e="user-subtitle"]', '[data-e2e="user-bio"]', '[data-e2e="user-link"]'):
        try:
            if page.locator(sel).count():
                morceaux.append(page.locator(sel).first.inner_text(timeout=2000))
        except Exception:
            pass
    return " — ".join(m.strip() for m in morceaux if m and m.strip() and m.strip() != "No bio yet.")


def retenir(c):
    """Entreprise de services ET au Canada (nom, compte ou bio)."""
    tout = f"{c['nom']} {c['handle']} {c.get('bio', '')}"
    return bool(SIGNES_ENTREPRISE.search(tout) and SIGNES_CANADA.search(tout))


def ecrire_ligne(plateforme, c, langue):
    import os
    from lib import gemini, ia_secours
    p = CONSIGNES.format(plateforme=plateforme, prenom="Philippe" if langue == "fr" else "Phil",
                         langue="français québécois" if langue == "fr" else "English", handle=c["handle"],
                         nom=c["nom"], bio=(c.get("bio") or "")[:600])
    try:
        # Gemini gratuit d'abord ; sans clé sur ce Mac, directement le secours Claude Haiku (plafond 5 $/mois).
        m = gemini(p, temperature=0.8) if os.environ.get("GEMINI_API_KEY") else ia_secours(p, source="volume-v4", max_tokens=2000)
        m = (m or "").strip().strip('"').strip()
    except (Exception, SystemExit) as e:
        log("   IA indisponible :", str(e)[:120])
        return None
    if not m or len(m) > 320 or re.search(r"https?://|www\.|\d{3}[\s.-]?\d{3}[\s.-]?\d{4}|\$", m):
        return None
    return m


def deja_en_file(plateforme):
    lignes = gestes.sb_select("file_gestes", f"select=cible&plateforme=eq.{plateforme}&type=in.(suivre,dm)&limit=100000")
    return {handle(l["cible"]) for l in lignes} - {None}


def trouver(essai=False, voir=False):
    """Remplit la file « suivre » de chaque plateforme jusqu'à 2 jours de plafond."""
    from playwright.sync_api import sync_playwright
    plafonds = {(p["plateforme"], p["type"]): p for p in gestes.plafonds()}
    file = {}
    for l in gestes.sb_select("file_gestes", "select=plateforme&type=eq.suivre&statut=eq.a_faire&limit=100000"):
        file[l["plateforme"]] = file.get(l["plateforme"], 0) + 1
    t = dt.datetime.now(dt.timezone.utc).isoformat()
    with sync_playwright() as pw:
        try:
            for plateforme in ("instagram", "tiktok"):
                p = plafonds.get((plateforme, "suivre"))
                if not p or not p["actif"] or (p.get("pause_jusqua") or "") > t:
                    continue
                besoin = 2 * p["plafond_jour"] - file.get(plateforme, 0)
                if besoin <= 0:
                    log(f"{plateforme} : file déjà pleine ({file.get(plateforme, 0)})")
                    continue
                if not session(pw, plateforme, voir):
                    # Jamais connecté sur ce Mac : on le dit, sans pause (la pause sert aux blocages en cours de route).
                    log(f"{plateforme} : PAS connecté (python3 navigateur.py connexion {plateforme})")
                    continue
                page = page_de(pw, plateforme, voir)
                vus = deja_en_file(plateforme)
                ajoutes = []
                try:
                    visites = 0   # TikTok montre un CAPTCHA après ~100 profils visités d'affilée (10 déc.)
                    for requete, langue in recherches(12 if plateforme == "instagram" else 8):
                        if visites >= 40:
                            break
                        if len(ajoutes) >= besoin:
                            break
                        comptes = ig_chercher(page, requete) if plateforme == "instagram" else tt_chercher(page, requete)
                        for c in comptes:
                            if len(ajoutes) >= besoin or c["handle"] in vus:
                                continue
                            if plateforme == "instagram":
                                info = ig_bio(page, c["handle"])
                                attendre(page, 1.5, 3)
                                if not info or info["prive"]:
                                    continue
                                c["bio"] = f"{info['categorie']} — {info['bio']}".strip(" —")
                            else:
                                if not SIGNES_ENTREPRISE.search(c["nom"] + " " + c["handle"]):
                                    continue
                                c["bio"] = tt_bio(page, c["handle"])
                                visites += 1
                            if not retenir(c):
                                vus.add(c["handle"])
                                continue
                            vus.add(c["handle"])
                            m = ecrire_ligne(plateforme, c, langue)
                            if not m:
                                continue
                            ajoutes.append({"plateforme": plateforme, "type": "suivre", "systeme": 4,
                                            "cible": profil_url(plateforme, c["handle"]), "cible_nom": c["nom"][:120],
                                            "message": m, "priorite": 50})
                            log(f"  {plateforme} @{c['handle']} ({requete}) → {m[:90]}")
                        attendre(page, 4, 9)
                except Blocage as b:
                    log(f"{plateforme} : blocage pendant la recherche ({b})")
                    if not essai:
                        gestes.mettre_en_pause(plateforme, b.motif, "suivre")
                if ajoutes and not essai:
                    gestes.sb_insert_ignorer("file_gestes", ajoutes)
                log(f"{plateforme} : {len(ajoutes)} entreprises mises en file" + (" (essai, rien d'écrit)" if essai else ""))
            trouver_messenger(pw, essai, voir)
            import emploi   # V12 : groupes Facebook d'emploi/vente, 1 recherche par jour
            emploi.trouver_groupes(pw, essai, voir)
            try:
                emploi.lire_groupes(pw, essai, voir)   # 11 déc. : intéressés des groupes d'emploi → pipeline de recrutement
            except Exception as e:
                log(f"emploi : lecture des groupes en échec ({str(e)[:160]})")
        finally:
            fermer()


def trouver_messenger(pw, essai=False, voir=False):
    """V5 : Facebook interdit à une page d'écrire en premier (test du 10 déc. 2026 : aucun bouton « Message »
    pour la page Crescendo CRM sur les pages d'entreprise). Le robot trouve donc les pages et écrit la ligne ;
    le VA l'envoie depuis son propre profil (file « Messenger » de l'onglet Volume du CRM)."""
    p = {(x["plateforme"], x["type"]): x for x in gestes.plafonds()}.get(("messenger", "dm"))
    if not p or not p["actif"] or p["plafond_jour"] <= 0:
        return log("messenger : plafond à 0, rien à préparer")
    en_file = len(gestes.sb_select("file_gestes", "select=id&plateforme=eq.messenger&type=eq.dm&statut=eq.a_faire&limit=10000"))
    besoin = 2 * p["plafond_jour"] - en_file
    if besoin <= 0:
        return log(f"messenger : file déjà pleine ({en_file})")
    if not any(c["name"] == "c_user" for c in contexte(pw, "facebook", voir).cookies("https://www.facebook.com")):
        return log("facebook : PAS connecté (python3 navigateur.py connexion facebook)")
    page = page_de(pw, "facebook", voir)
    vus = {l["cible"] for l in gestes.sb_select("file_gestes", "select=cible&plateforme=eq.messenger&limit=100000")}
    ajoutes = []
    try:
        for requete, langue in recherches(10):
            if len(ajoutes) >= besoin:
                break
            for c in fb_chercher(page, requete):
                if len(ajoutes) >= besoin or c["url"] in vus:
                    continue
                vus.add(c["url"])
                if not retenir(c):
                    continue
                m = ecrire_ligne("Messenger (envoyé par une personne de l'équipe, sans signature)", c, langue)
                if not m:
                    continue
                ajoutes.append({"plateforme": "messenger", "type": "dm", "systeme": 5, "cible": c["url"],
                                "cible_nom": c["nom"][:120], "message": m, "priorite": 50})
                log(f"  messenger {c['nom']} ({requete}) → {m[:90]}")
            attendre(page, 4, 9)
    except Blocage as b:
        log(f"facebook : blocage pendant la recherche ({b})")
        if not essai:
            gestes.mettre_en_pause("facebook", b.motif, "recherche")
    if ajoutes and not essai:
        gestes.sb_insert_ignorer("file_gestes", ajoutes)
    log(f"messenger : {len(ajoutes)} pages mises dans la file du VA" + (" (essai, rien d'écrit)" if essai else ""))


def session(pw, plateforme, voir=False):
    cookies = {"instagram": ("https://www.instagram.com", "sessionid"), "tiktok": ("https://www.tiktok.com", "sessionid")}
    url, nom = cookies[plateforme]
    return any(c["name"] == nom for c in contexte(pw, plateforme, voir).cookies(url))


def essai_profil(url, voir=False):
    from playwright.sync_api import sync_playwright
    plateforme = "instagram" if "instagram.com" in url else "tiktok"
    with sync_playwright() as pw:
        try:
            print("session :", session(pw, plateforme, voir))
            page = page_de(pw, plateforme, voir)
            aller_au_profil(page, plateforme, url)
            portee = "header" if plateforme == "instagram" else "body"
            for noms in (["Follow", "Following", "Requested", "Suivre", "S’abonner", "Abonné(e)"], ["Message"]):
                b = bouton(page, noms, portee)
                print(noms[0], "→", (b.inner_text() if b else "absent"))
            if plateforme == "tiktok":
                print("data-e2e follow :", page.locator('[data-e2e="follow-button"]').count(),
                      "message :", page.locator('[data-e2e="message-button"]').count())
            print("page :", page.url)
        finally:
            fermer()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "trouver":
        trouver("--essai" in sys.argv, "--voir" in sys.argv)
    elif cmd == "essai" and len(sys.argv) > 2:
        essai_profil(sys.argv[2], "--voir" in sys.argv)
    else:
        print(__doc__)
