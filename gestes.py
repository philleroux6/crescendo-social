"""Socle du volume (plan v3, système 1, 10 déc. 2026).

Le serveur remplit crescendo.file_gestes la nuit (message déjà écrit) ; ce module, sur le Mac,
les exécute le jour dans le navigateur, sous les plafonds de crescendo.volume_plafonds :
  - plafond du jour par (plateforme, type), qui monte de 25 %/semaine propre (pg_cron volume-monter) ;
  - délai au hasard entre deux gestes (delai_min_s .. delai_max_s), heures permises ;
  - au premier CAPTCHA / vérification / « action bloquée » / session expirée : TOUTE la plateforme
    passe en pause 48 h et une ligne va dans crescendo.volume_alertes. La sentinelle (Supabase)
    envoie alors texto + courriel au VA (Philippe s'il n'y a pas de VA inscrit).

Les gestes eux-mêmes (suivre, DM, réponse publique…) s'enregistrent dans EXECUTANTS par les
systèmes qui les construisent (4, 5, 6, 14, 15, 17, 18). Un geste sans exécutant reste en file.

    python3 gestes.py etat                 # plafonds, faits aujourd'hui, file, pauses
    python3 gestes.py boucle [minutes]     # exécute des gestes pendant N minutes (défaut 25)
    python3 gestes.py test-blocage <plateforme>   # simule un blocage : pause + alerte
"""
import datetime as dt
import random
import re
import sys
import time

from lib import sb_insert, sb_select, sb_update

TZ = dt.timezone(dt.timedelta(hours=-5))
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Toronto")
except Exception:
    pass

PAUSE_H = 48
EXECUTANTS = {}   # (plateforme, type) -> fonction(p, geste, voir) ; lève Blocage si la plateforme bloque


class Blocage(Exception):
    """La plateforme demande un humain : motif ∈ captcha, checkpoint, action_bloquee, session_expiree."""

    def __init__(self, motif, detail=""):
        super().__init__(f"{motif} : {detail}")
        self.motif = motif


class Reporter(Exception):
    """Pas maintenant (ex. TikTok : pas encore mutuel) : le geste revient dans `jours` jours."""

    def __init__(self, jours, detail=""):
        super().__init__(detail)
        self.jours = jours


class Annuler(Exception):
    """Geste impossible ou inutile (compte privé, introuvable, déjà écrit) : statut « annule »."""


def sb_insert_ignorer(table, lignes):
    """Insère en ignorant les doublons de la contrainte unique (plateforme, type, cible)."""
    from lib import _sb_entetes, env, http
    return http(f"{env('SUPABASE_URL')}/rest/v1/{table}?on_conflict=plateforme,type,cible", lignes,
                _sb_entetes({"Prefer": "resolution=ignore-duplicates,return=minimal"}), "POST")


def executant(plateforme, type_):
    def enregistrer(f):
        EXECUTANTS[(plateforme, type_)] = f
        return f
    return enregistrer


def log(*a):
    print(dt.datetime.now(TZ).strftime("%m-%d %H:%M:%S"), *a, flush=True)


# ---------------------------------------------------------------- détection d'un blocage
SIGNES = [
    ("captcha", r"captcha|drag the slider|fit the puzzle|faites glisser|select (2|two) objects|i'?m not a robot|verify you are human|confirm you're human|prove you're not a robot|security check"),
    ("checkpoint", r"/checkpoint|/challenge|enter the code|confirm it'?s you|suspicious (login|activity)|verify your (account|identity)|we sent (you )?a code"),
    ("action_bloquee", r"action blocked|try again later|we restrict certain activity|you'?re going too fast|temporarily (blocked|restricted)|too many requests|limit how often"),
]


def verifier_page(page, plateforme):
    """À appeler après chaque geste : lève Blocage si la page montre une vérification ou un blocage."""
    url = page.url.lower()
    if re.search(r"/login|/accounts/login|/signin", url):
        raise Blocage("session_expiree", url[:120])
    # Seulement les fenêtres (dialog) et le haut de la page : un post qui contient « try again later »
    # ne doit pas mettre une plateforme en pause 48 h. Un iframe de CAPTCHA compte toujours.
    texte = ""
    try:
        dialogues = page.locator('[role="dialog"], [role="alertdialog"]')
        texte = " ".join(dialogues.nth(i).inner_text(timeout=2000) for i in range(min(dialogues.count(), 3))).lower()
        if not texte:
            texte = page.inner_text("body", timeout=5000)[:1500].lower()
        if page.locator('iframe[src*="captcha"], iframe[src*="arkoselabs"], iframe[title*="captcha" i], '
                        '#captcha-verify-container, [id*="captcha" i]').count():
            texte += " captcha"
    except Exception:
        pass
    for motif, motif_re in SIGNES:
        if re.search(motif_re, url) or re.search(motif_re, texte):
            raise Blocage(motif, (re.search(motif_re, texte) or re.search(motif_re, url)).group(0))


def mettre_en_pause(plateforme, motif, type_=None, capture=None):
    jusqua = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=PAUSE_H)).isoformat()
    sb_update("volume_plafonds", f"plateforme=eq.{plateforme}", {"pause_jusqua": jusqua, "raison_pause": motif})
    sb_insert("volume_alertes", [{"plateforme": plateforme, "type": type_, "motif": motif, "capture": capture}])
    log(f"⏸️  {plateforme} en pause {PAUSE_H} h ({motif}) ; alerte envoyée par la sentinelle")


# ---------------------------------------------------------------- choix du prochain geste
def maintenant():
    return dt.datetime.now(TZ)


def plafonds():
    return sb_select("volume_plafonds", "select=*")


def faits_aujourdhui():
    debut = maintenant().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(dt.timezone.utc).isoformat()
    lignes = sb_select("file_gestes", f"select=plateforme,type&statut=eq.fait&fait_le=gte.{debut}")
    compte = {}
    for l in lignes:
        compte[(l["plateforme"], l["type"])] = compte.get((l["plateforme"], l["type"]), 0) + 1
    return compte


def ouverts(p_list, compte):
    """Les (plateforme, type) qui ont encore de la place aujourd'hui, à cette heure, sans pause."""
    h = maintenant().hour
    t = dt.datetime.now(dt.timezone.utc).isoformat()
    out = []
    for p in p_list:
        if not p["actif"] or p["plafond_jour"] <= 0:
            continue
        if p.get("pause_jusqua") and p["pause_jusqua"] > t:
            continue
        debut, fin = (p.get("heures") or [9, 21])[:2]
        if not (debut <= h < fin):
            continue
        if compte.get((p["plateforme"], p["type"]), 0) >= p["plafond_jour"]:
            continue
        if (p["plateforme"], p["type"]) not in EXECUTANTS:
            continue
        out.append(p)
    return out


def prochain(p):
    auj = maintenant().date().isoformat()
    g = sb_select("file_gestes", f"select=*&plateforme=eq.{p['plateforme']}&type=eq.{p['type']}&statut=eq.a_faire"
                                 f"&planifie_pour=lte.{auj}&order=priorite.desc,id.asc&limit=1")
    return g[0] if g else None


# ---------------------------------------------------------------- exécution
def un_geste(pw, voir=False):
    """Exécute UN geste ; renvoie le délai à attendre ensuite (s), ou None s'il n'y a rien à faire."""
    candidats = ouverts(plafonds(), faits_aujourdhui())
    random.shuffle(candidats)
    for p in candidats:
        g = prochain(p)
        if not g:
            continue
        cle = (g["plateforme"], g["type"])
        sb_update("file_gestes", f"id=eq.{g['id']}", {"statut": "en_cours", "tente_le": dt.datetime.now(dt.timezone.utc).isoformat(),
                                                       "essais": g["essais"] + 1})
        log(f"{cle[0]}/{cle[1]} → {g.get('cible_nom') or g['cible']}")
        try:
            EXECUTANTS[cle](pw, g, voir)
            sb_update("file_gestes", f"id=eq.{g['id']}", {"statut": "fait", "fait_le": dt.datetime.now(dt.timezone.utc).isoformat()})
        except Reporter as r:
            essais = g["essais"] + 1
            sb_update("file_gestes", f"id=eq.{g['id']}", {
                "statut": "annule" if essais >= 4 else "a_faire", "erreur": str(r)[:300],
                "planifie_pour": (maintenant().date() + dt.timedelta(days=r.jours)).isoformat()})
            log(f"   reporté de {r.jours} j : {r}")
        except Annuler as a:
            sb_update("file_gestes", f"id=eq.{g['id']}", {"statut": "annule", "erreur": str(a)[:300]})
            log(f"   annulé : {a}")
        except Blocage as b:
            # Le geste n'est pas perdu : il revient en file après la pause.
            sb_update("file_gestes", f"id=eq.{g['id']}", {"statut": "a_faire", "erreur": str(b)[:300]})
            mettre_en_pause(g["plateforme"], b.motif, g["type"])
        except Exception as e:
            sb_update("file_gestes", f"id=eq.{g['id']}", {"statut": "echec" if g["essais"] + 1 >= 3 else "a_faire",
                                                           "erreur": str(e)[:300]})
            log("   échec :", str(e)[:200])
        return random.randint(p["delai_min_s"], p["delai_max_s"])
    return None


def demande_humaine():
    """regler.py (lien « À faire » du tableau de bord) dépose ce fichier : le robot libère les profils tout de suite."""
    from pathlib import Path
    return (Path.home() / "Library/Application Support/crescendo-navigateur/regler.demande").exists()


def charger_executants():
    """Les systèmes enregistrent leurs exécutants en s'important (décorateur @executant)."""
    import reseaux  # noqa: F401  V4 : Instagram et TikTok, suivre + DM
    import groupes  # noqa: F401  V6 : groupes Facebook, rejoindre (questions par l'IA) + publier
    import emploi  # noqa: F401  V12 : offre d'organisation de vente dans les groupes d'emploi
    return reseaux


def boucle(minutes=25, voir=False):
    from playwright.sync_api import sync_playwright
    reseaux = charger_executants()
    fin = time.time() + minutes * 60
    with sync_playwright() as pw:
        try:
            while time.time() < fin:
                if demande_humaine():
                    return log("Philippe règle une plateforme (lien du tableau de bord) : le robot rend la main")
                delai = un_geste(pw, voir)
                if delai is None:
                    return log("rien à faire (file vide, plafonds atteints, hors heures ou en pause)")
                attente = time.time() + min(delai, max(0, fin - time.time()))
                while time.time() < attente and not demande_humaine():
                    time.sleep(min(5, max(0, attente - time.time())))
        finally:
            reseaux.fermer()


def etat():
    charger_executants()
    compte = faits_aujourdhui()
    file = {}
    for l in sb_select("file_gestes", "select=plateforme,type&statut=eq.a_faire"):
        file[(l["plateforme"], l["type"])] = file.get((l["plateforme"], l["type"]), 0) + 1
    t = dt.datetime.now(dt.timezone.utc).isoformat()
    for p in sorted(plafonds(), key=lambda x: (x["plateforme"], x["type"])):
        cle = (p["plateforme"], p["type"])
        pause = f"  PAUSE ({p['raison_pause']}) jusqu'à {p['pause_jusqua'][:16]}" if p.get("pause_jusqua") and p["pause_jusqua"] > t else ""
        pret = "" if cle in EXECUTANTS else "  (exécutant pas encore construit)"
        print(f"{cle[0]:10} {cle[1]:17} {compte.get(cle, 0):>3}/{p['plafond_jour']:<3} (visé {p['plafond_vise']}) file {file.get(cle, 0):>4}{pause}{pret}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "etat"
    if cmd == "boucle":
        boucle(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 25, "--voir" in sys.argv)
    elif cmd == "test-blocage":
        mettre_en_pause(sys.argv[2], "captcha", None, "essai")
    else:
        etat()
