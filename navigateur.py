"""Robot navigateur du Mac (9 déc. 2026) : publie là où aucune API ne le permet.

Philippe : « je veux publier directement sur TikTok et dans les groupes Facebook ».
  - TikTok : la vidéo part EN PUBLIC sur @crescendocrm par TikTok Studio (web),
    plus en brouillon (notre appli TikTok n'est pas auditée).
  - Groupes Facebook : nos posts approuvés dans les groupes dont le compte est membre.

Seulement des posts APPROUVÉS par Philippe (social_posts.statut = 'pret').
Tourne sur le Mac (IP résidentielle : beaucoup moins de blocages qu'un serveur), avec un
profil Chrome à part, connecté une seule fois à la main :

    python3 navigateur.py connexion tiktok      # fenêtre : se connecter, puis la fermer
    python3 navigateur.py connexion facebook
    python3 navigateur.py groupes               # relève les groupes dont le compte est membre
    python3 navigateur.py publier [--voir]      # lancé par launchd toutes les 30 min
    python3 navigateur.py etat                  # sessions et compteurs du jour

Rythme (config.json) : TikTok max_jour (3) et ses heures planifiées ; groupes : groupes_fb.max_jour
par jour, 1 fois par groupe tous les N jours, au moins `minutes_entre_deux` entre deux, entre
`heures` [début, fin] à Montréal. Une seule action par passage.
"""
import datetime as dt
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

DOSSIER = Path.home() / "Library/Application Support/crescendo-navigateur"
DOSSIER.mkdir(parents=True, exist_ok=True)
ENV = DOSSIER / "env"
if ENV.exists():
    for ligne in ENV.read_text().splitlines():
        if "=" in ligne and not ligne.startswith("#"):
            k, v = ligne.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))

from lib import CONFIG, sb_select, sb_update  # noqa: E402

TZ = ZoneInfo(CONFIG.get("fuseau", "America/Toronto"))
JOURNAL = DOSSIER / "journal.json"          # ce qui a été publié dans les groupes (local, jamais dans le dépôt public)
GROUPES = DOSSIER / "groupes.json"           # groupes dont le compte est membre (local)
URLS = {"tiktok": "https://www.tiktok.com/", "facebook": "https://www.facebook.com/",
        "instagram": "https://www.instagram.com/accounts/login/"}
COOKIE = {"tiktok": ("https://www.tiktok.com", "sessionid"), "facebook": ("https://www.facebook.com", "c_user"),
          "instagram": ("https://www.instagram.com", "sessionid")}


def lire(f, defaut):
    try:
        return json.loads(f.read_text())
    except Exception:
        return defaut


def ecrire(f, d):
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def log(*a):
    print(dt.datetime.now(TZ).strftime("%m-%d %H:%M"), *a, flush=True)


def navigateur(p, plateforme, voir=False):
    """Profil persistant par plateforme : la session reste d'un passage à l'autre."""
    args = dict(user_data_dir=str(DOSSIER / f"profil-{plateforme}"), headless=not voir,
                viewport={"width": 1366, "height": 900}, locale="en-US", timezone_id="America/Toronto",
                args=["--disable-blink-features=AutomationControlled"])
    # TikTok refuse la connexion dans un Chrome piloté : on s'y connecte dans un Chrome normal
    # (python3 navigateur.py connexion tiktok), qui chiffre les cookies avec le vrai trousseau.
    # Le robot doit donc lire ce trousseau, pas la clé factice de Playwright.
    if plateforme == "tiktok":
        args["ignore_default_args"] = ["--use-mock-keychain", "--enable-automation"]
    for verrou in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        (DOSSIER / f"profil-{plateforme}" / verrou).unlink(missing_ok=True)
    try:
        return p.chromium.launch_persistent_context(channel="chrome", **args)
    except Exception:
        return p.chromium.launch_persistent_context(**args)


def telecharger(url, nom):
    chemin = DOSSIER / "medias" / nom
    chemin.parent.mkdir(exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(chemin, "wb") as f:
        f.write(r.read())
    return str(chemin)


def taper(page, cible, texte):
    """Texte dans un éditeur riche (DraftJS / Lexical) : coller ligne par ligne."""
    cible.click()
    page.keyboard.press("Meta+A")
    page.keyboard.press("Backspace")
    for i, ligne in enumerate(texte.split("\n")):
        if i:
            page.keyboard.press("Shift+Enter")
        if ligne:
            page.keyboard.insert_text(ligne)
    time.sleep(1)


# ---------------------------------------------------------------- connexion / état
def connexion(plateforme):
    if plateforme == "tiktok":   # Chrome normal, non piloté : TikTok bloque la connexion sinon
        import subprocess
        subprocess.run(["open", "-na", "Google Chrome", "--args", f"--user-data-dir={DOSSIER / 'profil-tiktok'}",
                        "--no-first-run", "https://www.tiktok.com/login"])
        return log("Connecte-toi à @crescendocrm dans la fenêtre, puis quitte ce Chrome (Cmd+Q).")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = navigateur(p, plateforme, voir=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(URLS[plateforme], wait_until="domcontentloaded")
        except Exception as e:   # TikTok renvoie parfois une erreur au 1er chargement : la fenêtre reste ouverte
            log(f"chargement : {str(e)[:120]} (recharger la page à la main)")
        log(f"Connecte-toi à {plateforme} dans la fenêtre, puis ferme-la.")
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:
            pass
        try:
            ok = any(c["name"] == COOKIE[plateforme][1] for c in ctx.cookies(COOKIE[plateforme][0]))
            ctx.close()
        except Exception:
            ok = False
    log(f"{plateforme} : session enregistrée" if ok else f"{plateforme} : PAS connecté (aucune session trouvée)")


def session_ok(page, plateforme):
    if not any(c["name"] == COOKIE[plateforme][1] for c in page.context.cookies(COOKIE[plateforme][0])):
        return False
    if plateforme == "tiktok":
        page.goto("https://www.tiktok.com/tiktokstudio/upload?from=webapp", wait_until="domcontentloaded")
        page.wait_for_timeout(6000)
        return "login" not in page.url
    if plateforme == "instagram":
        page.goto("https://www.instagram.com/", wait_until="domcontentloaded")
        page.wait_for_timeout(5000)
        return "login" not in page.url and not page.locator('input[name="username"]').count()
    page.goto("https://www.facebook.com/", wait_until="domcontentloaded")
    page.wait_for_timeout(5000)
    return not page.locator('input[name="email"]').count() and "login" not in page.url


def etat():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        for pl in ("tiktok", "facebook", "instagram"):
            ctx = navigateur(p, pl)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            print(pl, "connecté" if session_ok(page, pl) else "PAS connecté")
            ctx.close()
    j = lire(JOURNAL, [])
    auj = dt.datetime.now(TZ).date().isoformat()
    print("groupes connus :", len(lire(GROUPES, [])), "| publiés aujourd'hui dans des groupes :",
          sum(1 for x in j if x["quand"][:10] == auj))


# ---------------------------------------------------------------- TikTok
def fermer_fenetres_tiktok(page):
    """Fenêtres d'information de TikTok Studio qui bloquent la légende (9 déc. 2026 :
    « Turn on automatic content checks? » → Turn on, protège contre la musique mise en sourdine)."""
    # Visite guidée de TikTok Studio (react-joyride) qui couvre la page : masquée par une règle
    # de style (elle se réaffiche à chaque rendu si on l'enlève du DOM).
    page.add_style_tag(content="#react-joyride-portal, .react-joyride__overlay, .react-joyride__spotlight, "
                               "[class*='react-joyride'] { display: none !important; pointer-events: none !important; }")
    # La fenêtre arrive quelques secondes après le téléversement : on l'attend jusqu'à 20 s.
    for _ in range(20):
        if page.locator("[data-floating-ui-portal] button").count():
            break
        page.wait_for_timeout(1000)
    for _ in range(3):
        portail = page.locator("[data-floating-ui-portal]")
        if not portail.locator("button").count():
            return
        for texte in ("Turn on", "Got it", "OK", "Not now", "Activer", "Compris", "Plus tard"):
            b = portail.locator(f'button:has-text("{texte}")')
            if b.count():
                b.first.click()
                page.wait_for_timeout(1500)
                break
        else:
            page.keyboard.press("Escape")
            page.wait_for_timeout(1000)

def tiktok_publier(ctx, d, post):
    m, L = post["medias"], post["legendes"]
    video = telecharger(m["video"], f"tiktok-{post['id'][:8]}.mp4")
    tags = " ".join("#" + h.lstrip("#") for h in (post.get("hashtags") or [])[:4])
    legende = (L.get("tiktok", post["accroche"]) + " " + tags).strip()[:2100]
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    if not session_ok(page, "tiktok"):
        raise PermissionError("tiktok : session expirée → python3 navigateur.py connexion tiktok")
    page.locator('input[type="file"]').first.set_input_files(video)
    editeur = page.locator('.public-DraftEditor-content[contenteditable="true"], [contenteditable="true"]').first
    editeur.wait_for(timeout=120_000)
    page.wait_for_timeout(5000)
    fermer_fenetres_tiktok(page)
    taper(page, editeur, legende)
    fermer_fenetres_tiktok(page)
    bouton = page.locator('button[data-e2e="post_video_button"], button:has-text("Post"):not(:has-text("Posts"))').first
    for _ in range(120):                     # téléversement : jusqu'à 10 min
        if bouton.count() and bouton.is_enabled() and bouton.get_attribute("aria-disabled") != "true" \
                and not page.locator("text=/Uploading|Téléversement/").count():
            break
        page.wait_for_timeout(5000)
    bouton.click()
    # « Continuer quand même ? » (vérification du contenu) → Publier maintenant
    page.wait_for_timeout(4000)
    for texte in ("Post now", "Publier maintenant"):
        b = page.locator(f'button:has-text("{texte}")')
        if b.count():
            b.first.click()
    for _ in range(36):
        if "tiktokstudio/content" in page.url or page.locator("text=/uploaded|publiée|being posted/i").count():
            break
        page.wait_for_timeout(5000)
    else:
        page.screenshot(path=str(DOSSIER / "tiktok-echec.png"))
        raise RuntimeError("tiktok : pas de confirmation après publication (capture tiktok-echec.png)")
    return "https://www.tiktok.com/@crescendocrm"


def tiktok(p, voir):
    P = CONFIG["plateformes"]["tiktok"]
    if not P.get("actif"):
        return False
    maintenant = dt.datetime.now(dt.timezone.utc)
    debut_jour = dt.datetime.now(TZ).replace(hour=0, minute=0, second=0).astimezone(dt.timezone.utc)
    faits = sb_select("social_publications", f"plateforme=eq.tiktok&statut=eq.publie&publie_le=gte.{debut_jour.isoformat()}&select=id") or []
    if len(faits) >= P.get("max_jour", 3):
        return False
    dues = sb_select("social_publications", f"plateforme=eq.tiktok&statut=eq.a_publier&prevu_le=lte.{maintenant.isoformat()}"
                     "&order=prevu_le.asc&limit=500&select=id,post_id,essais") or []
    if not dues:
        return False
    ids = ",".join(sorted({d["post_id"] for d in dues}))
    posts = {x["id"]: x for x in sb_select("social_posts", f"statut=eq.pret&id=in.({ids})&select=*") or []}
    dues = [d for d in dues if d["post_id"] in posts and (posts[d["post_id"]].get("medias") or {}).get("video")]
    if not dues:
        return False
    d = dues[0]
    post = posts[d["post_id"]]
    log("tiktok →", post["accroche"][:70])
    ctx = navigateur(p, "tiktok", voir)
    try:
        url = tiktok_publier(ctx, d, post)
        sb_update("social_publications", f"id=eq.{d['id']}", {"statut": "publie", "publie_le": maintenant.isoformat(), "url": url, "erreur": None})
        if not post.get("premiere_publication"):
            sb_update("social_posts", f"id=eq.{post['id']}", {"premiere_publication": maintenant.isoformat()})
        log("   publié")
    except PermissionError as e:
        log("  ", e)
    except Exception as e:
        essais = (d.get("essais") or 0) + 1
        sb_update("social_publications", f"id=eq.{d['id']}", {"essais": essais, "erreur": str(e)[:900],
                                                               "statut": "echec" if essais >= 3 else "a_publier"})
        log(f"   échec {essais}/3 : {str(e)[:200]}")
    finally:
        ctx.close()
    return True


# ---------------------------------------------------------------- Groupes Facebook
def groupes(voir=False, p=None):
    """Relève les groupes dont le compte est membre (page « Vos groupes »)."""
    if p is None:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p2:
            return groupes(voir, p2)
    if True:
        ctx = navigateur(p, "facebook", voir)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if not session_ok(page, "facebook"):
            ctx.close()
            return log("facebook : PAS connecté → python3 navigateur.py connexion facebook")
        page.goto("https://www.facebook.com/groups/joins/?nav_source=tab", wait_until="domcontentloaded")
        page.wait_for_timeout(5000)
        for _ in range(15):
            page.mouse.wheel(0, 4000)
            page.wait_for_timeout(1500)
        liens = page.eval_on_selector_all('a[href*="/groups/"]', "els => els.map(e => [e.href, e.innerText])")
        ctx.close()
    connus = {g["id"]: g for g in lire(GROUPES, [])}
    for href, nom in liens:
        m = re.search(r"/groups/([A-Za-z0-9._-]+)/?$", href.split("?")[0])
        nom = (nom or "").strip().split("\n")[0]
        if not m or m.group(1) in ("joins", "feed", "discover", "create", "notifications") or not nom or len(nom) < 3:
            continue
        connus.setdefault(m.group(1), {"id": m.group(1), "nom": nom[:120], "actif": True})
    ecrire(GROUPES, list(connus.values()))
    log(f"{len(connus)} groupes → {GROUPES}")


ADHESIONS = DOSSIER / "adhesions.json"      # demandes d'adhésion envoyées (local)


def rejoindre(p, voir, maximum=1):
    """Rejoint des groupes de propriétaires d'entreprises de services (9 déc. 2026 : le compte
    n'était membre d'aucun groupe). Recherche par mots-clés (config groupes_fb.recherches), au plus
    groupes_fb.adhesions_jour demandes par jour. Les groupes avec questions d'admission sont sautés."""
    G = CONFIG.get("groupes_fb", {})
    faites = lire(ADHESIONS, [])
    auj = dt.datetime.now(TZ).date().isoformat()
    if sum(1 for x in faites if x["quand"][:10] == auj) >= G.get("adhesions_jour", 8):
        return False
    vus = {x["id"] for x in faites} | {g["id"] for g in lire(GROUPES, [])}
    recherches = G.get("recherches", ["contractors business owners"])
    ctx = navigateur(p, "facebook", voir)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    fait = 0
    try:
        for q in random.sample(recherches, len(recherches)):
            page.goto("https://www.facebook.com/search/groups/?q=" + urllib.parse.quote(q), wait_until="domcontentloaded")
            page.wait_for_timeout(6000)
            for _ in range(3):
                page.mouse.wheel(0, 3000)
                page.wait_for_timeout(1500)
            hrefs = page.eval_on_selector_all('a[href*="/groups/"]', "els => els.map(e => e.href)")
            ids = []
            for h in hrefs:
                m = re.search(r"/groups/([A-Za-z0-9._-]+)/?$", h.split("?")[0])
                if m and m.group(1) not in ("joins", "feed", "discover", "create") and m.group(1) not in vus and m.group(1) not in ids:
                    ids.append(m.group(1))
            for gid in ids:
                vus.add(gid)
                page.goto(f"https://www.facebook.com/groups/{gid}/", wait_until="domcontentloaded")
                page.wait_for_timeout(5000)
                nom = page.title().replace(" | Facebook", "").strip()
                bouton = page.locator('div[role="button"]:has-text("Rejoindre le groupe"), div[role="button"]:has-text("Join group"), '
                                      'div[aria-label="Rejoindre le groupe"], div[aria-label="Join group"]').first
                if not bouton.count():
                    continue
                bouton.click()
                page.wait_for_timeout(4000)
                etat = "demande"
                if page.locator('div[role="dialog"] textarea, div[role="dialog"] input[type="radio"], div[role="dialog"] input[type="checkbox"]').count():
                    etat = "questions"
                    page.keyboard.press("Escape")
                faites.append({"quand": dt.datetime.now(TZ).isoformat(), "id": gid, "nom": nom[:120], "recherche": q, "etat": etat})
                ecrire(ADHESIONS, faites)
                log(f"adhésion {etat} : {nom[:60]}")
                if etat == "demande":
                    fait += 1
                    page.wait_for_timeout(random.randint(20, 60) * 1000)
                if fait >= maximum:
                    return True
    finally:
        ctx.close()
    return fait > 0


def post_pour_groupe(journal, gid):
    """Le post approuvé le plus récent pas encore mis dans ce groupe (pas d'archives)."""
    deja = {x["post_id"] for x in journal if x["groupe"] == gid}
    posts = sb_select("social_posts", "statut=eq.pret&select=*&order=approuve_le.desc.nullslast,cree_le.desc&limit=40") or []
    for post in posts:
        m = post.get("medias") or {}
        archives = any((s.get("v") or {}).get("t") == "archives" for s in (post.get("scenes") or []))
        if post["id"] in deja or archives or not (m.get("video") or m.get("carre")):
            continue
        return post
    return None


def groupe_publier(ctx, groupe, post):
    m, L = post["medias"], post["legendes"]
    texte = re.sub(r"https?://\S+", "", L.get("facebook") or post["accroche"]).strip()
    fichiers = [telecharger(m["video"], f"fb-{post['id'][:8]}.mp4")] if m.get("video") else \
        [telecharger(u, f"fb-{post['id'][:8]}-{i}.jpg") for i, u in enumerate(m["carre"][:10])]
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(f"https://www.facebook.com/groups/{groupe['id']}/", wait_until="domcontentloaded")
    page.wait_for_timeout(6000)
    ouvrir = page.locator('div[role="button"]:has-text("Write something"), div[role="button"]:has-text("Écrivez quelque chose"), '
                          'div[role="button"]:has-text("Exprimez-vous"), span:has-text("Write something...")').first
    if not ouvrir.count():
        raise LookupError("pas de champ de publication (groupe fermé aux publications ?)")
    ouvrir.click()
    dialogue = page.locator('div[role="dialog"]:has([contenteditable="true"])').last
    zone = dialogue.locator('[contenteditable="true"]').first
    zone.wait_for(timeout=20_000)
    taper(page, zone, texte)
    entree = dialogue.locator('input[type="file"]')
    if not entree.count():
        dialogue.locator('[aria-label="Photo/video"], [aria-label="Photo/vidéo"]').first.click()
        page.wait_for_timeout(2000)
        entree = dialogue.locator('input[type="file"]')
    entree.first.set_input_files(fichiers)
    page.wait_for_timeout(15000 if m.get("video") else 6000)
    publier = dialogue.locator('div[aria-label="Post"][role="button"], div[aria-label="Publier"][role="button"]').first
    for _ in range(60):
        if publier.get_attribute("aria-disabled") != "true":
            break
        page.wait_for_timeout(5000)
    publier.click()
    for _ in range(36):
        page.wait_for_timeout(5000)
        if not page.locator('div[role="dialog"] [contenteditable="true"]').count():
            return
    page.screenshot(path=str(DOSSIER / "groupe-echec.png"))
    raise RuntimeError("la fenêtre de publication ne s'est pas fermée (capture groupe-echec.png)")


def groupe(p, voir):
    G = CONFIG.get("groupes_fb", {})
    if not G.get("actif"):
        return False
    # Les adhésions acceptées apparaissent dans « Vos groupes » : relevé toutes les 6 h.
    if not GROUPES.exists() or time.time() - GROUPES.stat().st_mtime > 6 * 3600:
        groupes(voir, p)
    maintenant = dt.datetime.now(TZ)
    if not (G.get("heures", [9, 21])[0] <= maintenant.hour < G.get("heures", [9, 21])[1]):
        return False
    journal = lire(JOURNAL, [])
    auj = maintenant.date().isoformat()
    if sum(1 for x in journal if x["quand"][:10] == auj and x["ok"]) >= G.get("max_jour", 4):
        return False
    if journal and (maintenant - dt.datetime.fromisoformat(journal[-1]["quand"])).total_seconds() < G.get("minutes_entre_deux", 45) * 60:
        return False
    limite = (maintenant - dt.timedelta(days=G.get("jours_entre_deux_dans_un_groupe", 7))).isoformat()
    recents = {x["groupe"] for x in journal if x["quand"] > limite}
    candidats = [g for g in lire(GROUPES, []) if g.get("actif", True) and g["id"] not in recents
                 and g.get("pause_jusqua", "") < maintenant.isoformat()]
    random.shuffle(candidats)
    for g in candidats:
        post = post_pour_groupe(journal, g["id"])
        if not post:
            continue
        log(f"groupe {g['nom'][:40]} → {post['accroche'][:60]}")
        ctx = navigateur(p, "facebook", voir)
        entree = {"quand": maintenant.isoformat(), "groupe": g["id"], "nom": g["nom"], "post_id": post["id"], "ok": False}
        try:
            groupe_publier(ctx, g, post)
            entree["ok"] = True
            log("   publié")
        except LookupError as e:
            # Pas de champ de publication (adhésion en attente, ou groupe fermé) : réessayé dans 3 jours.
            g["pause_jusqua"] = (maintenant + dt.timedelta(days=3)).isoformat()
            ecrire(GROUPES, [x if x["id"] != g["id"] else g for x in lire(GROUPES, [])])
            entree["erreur"] = str(e)[:300]
            log("  ", e)
        except Exception as e:
            entree["erreur"] = str(e)[:300]
            log(f"   échec : {str(e)[:200]}")
        finally:
            ctx.close()
        journal.append(entree)
        ecrire(JOURNAL, journal[-2000:])
        return True
    return False


def trouver_du_jour(voir=False):
    marque = DOSSIER / "trouver.jour"
    auj = dt.datetime.now(TZ).date().isoformat()
    if dt.datetime.now(TZ).hour < 9 or (marque.exists() and marque.read_text() == auj):
        return
    marque.write_text(auj)
    try:
        import reseaux
        reseaux.trouver(voir=voir)
    except Exception as e:
        log("recherche Instagram/TikTok :", str(e)[:200])


def sessions_si_vieilles(heures=6):
    """L'état des sessions (connecté / bloqué) alimente « Nécessite moi » du tableau de bord."""
    marque = DOSSIER / "sessions.verifiees"
    if marque.exists() and time.time() - marque.stat().st_mtime < heures * 3600:
        return
    marque.touch()
    try:
        import regler
        regler.publier_sessions({p: regler.etat_de(p) for p in regler.PLATEFORMES})
    except Exception as e:
        log("état des sessions :", str(e)[:200])


def publier(voir=False):
    from playwright.sync_api import sync_playwright
    if (DOSSIER / "regler.demande").exists():
        return log("Philippe règle une plateforme : passage sauté")
    verrou = DOSSIER / "verrou"
    if verrou.exists() and time.time() - verrou.stat().st_mtime < 1800:
        return log("déjà en cours")
    verrou.touch()
    try:
        with sync_playwright() as p:
            # Une seule action par passage, l'ordre varie pour ne pas avoir l'air d'un robot.
            # Adhésions aux groupes : file de gestes depuis le 10 déc. (V6, groupes.py, questions d'admission
            # répondues par l'IA) ; l'ancienne fonction rejoindre() reste pour « navigateur.py rejoindre » à la main.
            for f in random.sample([tiktok, groupe], 2):
                if f(p, voir):
                    break
            else:
                log("rien à faire")
        sessions_si_vieilles()
        # V4 : une fois par jour, le robot cherche des entreprises sur Instagram et TikTok (file « suivre »).
        trouver_du_jour(voir)
        # Socle du volume (plan v3) : le reste du passage de 30 min sert aux gestes en file.
        import gestes
        gestes.boucle(25, voir)
    finally:
        verrou.unlink(missing_ok=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "publier"
    voir = "--voir" in sys.argv
    if cmd == "connexion":
        connexion(sys.argv[2])
    elif cmd == "groupes":
        groupes(voir)
    elif cmd == "rejoindre":
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            rejoindre(p, voir, maximum=int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 1)
        groupes(voir)
    elif cmd == "etat":
        etat()
    else:
        publier(voir)
