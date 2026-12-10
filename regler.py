"""« Nécessite moi » (10 déc. 2026) : Philippe règle un blocage du robot d'un clic, sans attendre 48 h.

Le tableau de bord du CRM affiche des liens crescendo-robot://… ; l'appli « Crescendo Robot »
(~/Applications, créée par `python3 regler.py installer`) les reçoit et lance ce module :

    crescendo-robot://regler/tiktok       ouvre le profil du robot sur la page bloquée (CAPTCHA, vérification) ;
                                          à la fermeture de la fenêtre : vérifie, lève la pause, règle l'alerte
    crescendo-robot://connexion/instagram ouvre la page de connexion du compte Crescendo
    crescendo-robot://verifier            relit l'état des sessions (connecté ou non)

Rien d'autre n'est accepté (liste blanche). L'état des sessions va dans volume_reglages.sessions,
que le tableau de bord lit pour « Instagram pas connecté ».

    python3 regler.py installer          # crée l'appli et enregistre le lien crescendo-robot://
    python3 regler.py lien <url>         # ce que l'appli appelle
    python3 regler.py sessions           # relit et publie l'état des sessions
"""
import datetime as dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import navigateur  # charge l'env (Supabase) et le profil du robot
from navigateur import COOKIE, DOSSIER, log
from lib import sb_select, sb_update, sb_insert

PLATEFORMES = ("tiktok", "instagram", "facebook")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
DEMANDE = DOSSIER / "regler.demande"     # le robot en marche la voit et rend la main
VERROU = DOSSIER / "verrou"
ACCUEIL = {"tiktok": "https://www.tiktok.com/", "instagram": "https://www.instagram.com/",
           "facebook": "https://www.facebook.com/"}
CONNEXION = {"tiktok": "https://www.tiktok.com/login", "instagram": "https://www.instagram.com/accounts/login/",
             "facebook": "https://www.facebook.com/login"}


def notifier(titre, texte):
    texte = texte.replace('"', "'")[:200]
    subprocess.run(["osascript", "-e", f'display notification "{texte}" with title "{titre}"'], check=False)


def prendre_la_main(attente_max=300):
    """Demande au robot de s'arrêter (gestes.boucle regarde DEMANDE) et attend qu'il libère le profil."""
    DEMANDE.touch()
    fin = time.time() + attente_max
    while VERROU.exists() and time.time() - VERROU.stat().st_mtime < 1800 and time.time() < fin:
        time.sleep(3)
    VERROU.touch()


def rendre_la_main():
    DEMANDE.unlink(missing_ok=True)
    VERROU.unlink(missing_ok=True)


def page_bloquee(plateforme):
    """La page où le robot a buté (geste en échec ou en erreur récente), sinon l'accueil."""
    g = sb_select("file_gestes", f"select=cible,erreur&plateforme=eq.{plateforme}&erreur=not.is.null"
                                 f"&order=tente_le.desc.nullslast&limit=1")
    if not g:   # sinon le prochain profil en file : c'est là que le CAPTCHA se montre
        g = sb_select("file_gestes", f"select=cible&plateforme=eq.{plateforme}&statut=eq.a_faire&order=priorite.desc,id.asc&limit=1")
    if g and g[0]["cible"].startswith("https://"):
        return g[0]["cible"].split("#")[0]
    return ACCUEIL[plateforme]


def ouvrir_et_attendre(plateforme, url):
    """Fenêtre visible sur le profil du robot ; rend la main quand Philippe la ferme."""
    profil = DOSSIER / f"profil-{plateforme}"
    for v in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        (profil / v).unlink(missing_ok=True)
    if plateforme == "tiktok":
        # TikTok refuse un Chrome piloté : vrai Chrome, même profil (comme `navigateur.py connexion tiktok`).
        subprocess.run([CHROME, f"--user-data-dir={profil}", "--no-first-run", "--new-window", url], check=False)
        return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = navigateur.navigateur(p, plateforme, voir=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded")
        except Exception:
            pass
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:
            pass
        try:
            ctx.close()
        except Exception:
            pass


def verifier(plateforme):
    """(connecté, bloqué, détail) vus par le robot, sans fenêtre."""
    import gestes
    import reseaux
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        try:
            ctx = reseaux.contexte(p, plateforme)
            url, nom = COOKIE[plateforme]
            if not any(c["name"] == nom for c in ctx.cookies(url)):
                return False, False, "pas connecté"
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(ACCUEIL[plateforme] if plateforme != "tiktok" else page_bloquee("tiktok"), wait_until="domcontentloaded")
            page.wait_for_timeout(8000)
            try:
                gestes.verifier_page(page, plateforme)
            except gestes.Blocage as b:
                return b.motif != "session_expiree", True, str(b)
            return True, False, "ok"
        finally:
            reseaux.fermer()


def publier_sessions(etats):
    """volume_reglages.sessions = {plateforme: {connecte, bloque, detail, verifie_le}} (fusion)."""
    l = sb_select("volume_reglages", "select=valeur&cle=eq.sessions")
    try:
        actuel = json.loads(l[0]["valeur"]) if l and l[0]["valeur"] else {}
    except (TypeError, ValueError):
        actuel = {}
    actuel.update(etats)
    sb_insert("volume_reglages", [{"cle": "sessions", "valeur": json.dumps(actuel, ensure_ascii=False)}], upsert="cle")


def etat_de(plateforme):
    connecte, bloque, detail = verifier(plateforme)
    return {"connecte": connecte, "bloque": bloque, "detail": detail[:160],
            "verifie_le": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def lever_pause(plateforme):
    maintenant = dt.datetime.now(dt.timezone.utc).isoformat()
    sb_update("volume_plafonds", f"plateforme=eq.{plateforme}", {"pause_jusqua": None, "raison_pause": None})
    sb_update("volume_alertes", f"plateforme=eq.{plateforme}&reglee_le=is.null", {"reglee_le": maintenant})


def regler(plateforme, connexion=False):
    prendre_la_main()
    try:
        url = CONNEXION[plateforme] if connexion else page_bloquee(plateforme)
        notifier("Crescendo Robot", f"{plateforme} : règle la page puis " +
                 ("quitte ce Chrome (Cmd+Q)." if plateforme == "tiktok" else "ferme la fenêtre."))
        log(f"{plateforme} : fenêtre ouverte sur {url}")
        ouvrir_et_attendre(plateforme, url)
        e = etat_de(plateforme)
        publier_sessions({plateforme: e})
        if e["connecte"] and not e["bloque"]:
            lever_pause(plateforme)
            notifier("Crescendo Robot", f"{plateforme} réglé : le robot reprend.")
            log(f"{plateforme} : réglé, pause levée")
        else:
            notifier("Crescendo Robot", f"{plateforme} : encore bloqué ({e['detail']}). Rouvre le lien.")
            log(f"{plateforme} : encore bloqué ({e['detail']})")
    finally:
        rendre_la_main()


def sessions():
    prendre_la_main()
    try:
        etats = {p: etat_de(p) for p in PLATEFORMES}
        publier_sessions(etats)
        log("sessions :", ", ".join(f"{p} {'connecté' if e['connecte'] else 'PAS connecté'}{' BLOQUÉ' if e['bloque'] else ''}"
                                    for p, e in etats.items()))
    finally:
        rendre_la_main()


def lien(url):
    """Liste blanche : crescendo-robot://(regler|connexion)/<plateforme> ou crescendo-robot://verifier."""
    m = re.fullmatch(r"crescendo-robot://(regler|connexion)/(tiktok|instagram|facebook)/?", url.strip())
    if m:
        return regler(m.group(2), connexion=m.group(1) == "connexion")
    if re.fullmatch(r"crescendo-robot://verifier/?", url.strip()):
        return sessions()
    log("lien refusé :", url[:120])


APPLESCRIPT = '''on open location theURL
	do shell script "cd $HOME/Code/crescendo-social && nohup $HOME/.venvs/crescendo-navigateur/bin/python -u regler.py lien " & quoted form of theURL & " >> \\"$HOME/Library/Application Support/crescendo-navigateur/regler.log\\" 2>&1 &"
end open location
on run
	display notification "Ouvre les liens crescendo-robot:// du tableau de bord." with title "Crescendo Robot"
end run
'''


def installer():
    app = Path.home() / "Applications/Crescendo Robot.app"
    app.parent.mkdir(exist_ok=True)
    src = DOSSIER / "crescendo-robot.applescript"
    src.write_text(APPLESCRIPT)
    subprocess.run(["osacompile", "-o", str(app), str(src)], check=True)
    plist = app / "Contents/Info.plist"
    for cmd in (["Delete", ":CFBundleURLTypes"], ["Add", ":CFBundleURLTypes", "array"],
                ["Add", ":CFBundleURLTypes:0", "dict"],
                ["Add", ":CFBundleURLTypes:0:CFBundleURLName", "string", "ca.crescendo.robot"],
                ["Add", ":CFBundleURLTypes:0:CFBundleURLSchemes", "array"],
                ["Add", ":CFBundleURLTypes:0:CFBundleURLSchemes:0", "string", "crescendo-robot"],
                ["Delete", ":CFBundleIdentifier"], ["Add", ":CFBundleIdentifier", "string", "ca.crescendo.robot"],
                ["Delete", ":LSUIElement"], ["Add", ":LSUIElement", "bool", "true"]):
        subprocess.run(["/usr/libexec/PlistBuddy", "-c", " ".join(cmd[:2]) + (" " + " ".join(cmd[2:]) if len(cmd) > 2 else ""),
                        str(plist)], check=False, capture_output=True)
    subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=False, capture_output=True)
    subprocess.run(["/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister",
                    "-f", str(app)], check=True)
    log(f"appli installée : {app} (liens crescendo-robot://)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "installer":
        installer()
    elif cmd == "lien" and len(sys.argv) > 2:
        lien(sys.argv[2])
    elif cmd == "sessions":
        sessions()
    else:
        print(__doc__)
