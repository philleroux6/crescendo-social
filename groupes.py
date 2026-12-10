"""V6 du plan volume v3 (10 déc. 2026) : groupes Facebook, rejoindre et publier, dans la file de gestes.

Depuis le compte Facebook de Crescendo seulement (profil-facebook du navigateur), jamais un compte perso.

  - Exécutant facebook/rejoindre_groupe : ouvre le groupe, clique « Rejoindre ». S'il y a des questions
    d'admission, l'IA y répond honnêtement (Crescendo CRM, logiciel + mise en place pour entreprises de
    services), coche « j'accepte les règles », et envoie. Jamais de courriel ni de téléphone donnés.
    Déjà membre ou demande déjà envoyée = fait.
  - Exécutant facebook/publier_groupe : publie le texte APPROUVÉ par Philippe (/crm/groupes, mis en file
    la nuit par volume-remplir), au plus 1 fois par groupe tous les 7 jours (journal local partagé avec
    les posts vidéo de navigateur.py). Pas encore membre (adhésion en attente) = réessayé dans 3 jours.

Plafonds, heures, délais, pause 48 h au premier blocage : gestes.py (socle).

    python3 groupes.py essai <url du groupe> [--voir]   # dit ce que le robot voit (bouton, questions), sans rien faire
    python3 groupes.py amorcer                           # met en file « fait » les groupes déjà rejoints (une fois)
"""
import datetime as dt
import json
import os
import re
import sys

import gestes
from gestes import Annuler, Blocage, Reporter, executant, log, verifier_page
from reseaux import attendre, fermer, fermer_fenetres, page_de

REJOINDRE = ["Join group", "Join Group", "Rejoindre le groupe", "Rejoindre"]
DEJA = ["Joined", "Membre", "Cancel request", "Cancel Request", "Annuler la demande", "Requested", "Demande envoyée"]
ENVOYER = ["Submit", "Envoyer", "Soumettre", "Done", "Terminé"]
COMPOSER = ('div[role="button"]:has-text("Write something"), div[role="button"]:has-text("Écrivez quelque chose"), '
            'div[role="button"]:has-text("Exprimez-vous"), span:has-text("Write something...")')
CONTACT = re.compile(r"e-?mail|courriel|adresse électronique|phone|téléphone|cell|numéro|number", re.I)
REGLES = re.compile(r"rules|règle|reglement|règlement|agree|accept|j'accepte|terms|conditions", re.I)

CONSIGNES = """Tu remplis les questions d'admission d'un groupe Facebook pour le compte de Crescendo CRM.
Qui nous sommes, à dire tel quel quand on le demande : Crescendo CRM fait un logiciel et sa mise en place pour les
entreprises de services résidentiels (texto automatique aux appels manqués, CRM, soumissions avec relances,
facturation, avis Google, site web). La personne derrière s'appelle {prenom}. On rejoint le groupe pour apprendre
des propriétaires et répondre à leurs questions quand on peut aider.
{motif}Règles absolues :
- toujours vrai : on ne prétend jamais être plombier, entrepreneur, propriétaire d'une entreprise de services,
  ni habiter une ville précise ; si une question le demande, on dit honnêtement qu'on travaille avec ces entreprises ;
- AUCUN courriel, téléphone, lien ni prix : une question qui demande un courriel ou un téléphone reçoit "" ;
- réponses courtes (une à deux phrases), naturelles, dans la langue du groupe ({langue}) ;
- choix multiples : prends l'option vraie la plus proche ; « j'accepte les règles » : oui.
Groupe : {groupe}
Questions (numérotées) :
{questions}
Réponds en JSON seulement : {{"reponses": [{{"i": 0, "texte": "..."}} ou {{"i": 1, "choix": ["texte exact d'une option"]}}]}}"""

JS_QUESTIONS = r"""(dialogue) => {
  // Champs dans l'ordre du document. Radios regroupées par name (ou radiogroup) ; textarea et case à cocher seules.
  const SEL = 'textarea, input[type="text"], input:not([type]), input[type="radio"], input[type="checkbox"], [role="radio"], [role="checkbox"]';
  const champs = [...dialogue.querySelectorAll(SEL)];
  const estOption = (e) => ['radio', 'checkbox'].includes(e.type) || ['radio', 'checkbox'].includes(e.getAttribute('role'));
  const cleGroupe = (e) => {
    if (!estOption(e)) return 'texte-' + champs.indexOf(e);
    if (e.type === 'radio' && e.name) return 'radio-' + e.name;
    const rg = e.closest('[role="radiogroup"]');
    if (rg) return 'rg-' + [...dialogue.querySelectorAll('[role="radiogroup"]')].indexOf(rg);
    return 'case-' + champs.indexOf(e);
  };
  // Conteneur cliquable d'une option : le plus haut ancêtre qui ne contient qu'une seule option.
  const conteneur = (e) => {
    let c = e;
    while (c.parentElement && c.parentElement !== dialogue && c.parentElement.querySelectorAll(SEL).length === 1) c = c.parentElement;
    return c;
  };
  // Textes (nœuds texte visibles) entre deux éléments, dans l'ordre du document.
  const textesEntre = (avant, apres) => {
    const w = document.createTreeWalker(dialogue, NodeFilter.SHOW_TEXT);
    const out = []; let n;
    while ((n = w.nextNode())) {
      if (avant && (avant === n.parentElement || avant.contains(n) || !(avant.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING))) continue;
      if (!(apres.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_PRECEDING)) break;
      const t = n.textContent.trim();
      if (t && !/^(écrivez une réponse|write an answer)/i.test(t)) out.push(t);
    }
    return out;
  };
  const groupes = new Map();
  champs.forEach((e) => { const k = cleGroupe(e); if (!groupes.has(k)) groupes.set(k, []); groupes.get(k).push(e); });
  const out = []; let precedent = null;
  for (const [k, elems] of groupes) {
    const premier = estOption(elems[0]) ? conteneur(elems[0]) : (elems[0].closest('label') || elems[0]);
    const q = textesEntre(precedent, premier).slice(-3).join(' ');
    const i = out.length;
    if (!estOption(elems[0])) {
      elems[0].setAttribute('data-crescendo', String(i));
      out.push({ i, genre: 'texte', question: q });
      precedent = premier;
    } else {
      const conts = elems.map(conteneur);
      conts.forEach((c, j) => c.setAttribute('data-crescendo', i + '-' + j));
      const radio = elems[0].type === 'radio' || elems[0].getAttribute('role') === 'radio';
      out.push({ i, genre: radio ? 'un' : 'plusieurs', question: q,
                 options: conts.map((c) => (c.innerText || c.getAttribute('aria-label') || '').trim().split('\n')[0]) });
      precedent = conts[conts.length - 1];
    }
  }
  return out;
}"""


def langue_du(page):
    texte = page.inner_text("body", timeout=5000)[:3000].lower()
    return "fr" if len(re.findall(r"\b(les|des|une|groupe|pour|avec|entrepreneurs?)\b", texte)) > 8 else "en"


def repondre_questions(page, dialogue, nom, langue, recrutement=False):
    """Lit les questions, les fait répondre par l'IA, remplit. Lève Annuler si c'est impossible honnêtement."""
    from lib import gemini, ia_secours
    champs = dialogue.evaluate(JS_QUESTIONS)
    if not champs:
        return 0
    # Langue des QUESTIONS (l'interface Facebook du compte est en français, les groupes souvent en anglais).
    texte = " ".join(c["question"] + " " + " ".join(c.get("options") or []) for c in champs)
    texte = re.sub(r"Démarrez en envoyant.*?demande\.|Vous pouvez choisir \w+ options?|Règles de groupe des admins|J.accepte les règles du groupe",
                   " ", texte, flags=re.S).lower()
    en = len(re.findall(r"\b(the|you|your|what|do|are|have|is|how|which|and|of)\b", texte))
    fr = len(re.findall(r"\b(le|la|les|vous|votre|quel|quelle|est|des|et|comment|avez)\b", texte))
    langue = "fr" if fr > en else "en"
    lignes = []
    for c in champs:
        opts = f" Options : {c['options']}" if c.get("options") else ""
        lignes.append(f"{c['i']}. ({c['genre']}) {c['question'][:300]}{opts}")
    motif = ("MOTIF DE CE GROUPE (groupe d'emploi / de vente) : on rejoint pour recruter des chefs d'équipe de vente et des "
             "agences qui montent leur propre équipe de setters et closers, payés à la commission sur chaque client ; "
             "c'est la raison à donner si on la demande.\n") if recrutement else ""
    p = CONSIGNES.format(motif=motif, prenom="Philippe" if langue == "fr" else "Phil", langue="français" if langue == "fr" else "English",
                         groupe=nom, questions="\n".join(lignes))
    try:
        brut = gemini(p, temperature=0.4) if os.environ.get("GEMINI_API_KEY") else ia_secours(p, source="volume-v6", max_tokens=1500)
        brut = brut if isinstance(brut, str) else json.dumps(brut)
        reponses = json.loads(re.search(r"\{.*\}", brut, re.S).group(0))["reponses"]
    except (Exception, SystemExit) as e:
        raise Annuler(f"IA indisponible pour les questions : {str(e)[:120]}")
    par_i = {r.get("i"): r for r in reponses if isinstance(r, dict)}
    for c in champs:
        r = par_i.get(c["i"], {})
        if c["genre"] == "texte":
            t = (r.get("texte") or "").strip()
            if CONTACT.search(c["question"]) or re.search(r"@|https?://|www\.|\d{3}[\s.-]?\d{3}[\s.-]?\d{4}", t):
                t = ""   # jamais de coordonnées
            if t:
                champ = dialogue.locator(f'[data-crescendo="{c["i"]}"]')
                champ.click()
                page.keyboard.type(t[:500], delay=20)
                attendre(page, 0.5, 1.2)
            continue
        voulus = [x.lower() for x in (r.get("choix") or [])]
        for j, o in enumerate(c["options"]):
            if o.lower() in voulus or (c["genre"] == "plusieurs" and REGLES.search(f"{c['question']} {o}")):
                dialogue.locator(f'[data-crescendo="{c["i"]}-{j}"]').click(force=True)
                attendre(page, 0.4, 0.9)
                if c["genre"] == "un":
                    break
    return len(champs)


def bouton_visible(page, noms, portee="body"):
    for n in noms:
        b = page.locator(portee).get_by_role("button", name=n, exact=True)
        for i in range(min(b.count(), 4)):
            if b.nth(i).is_visible():
                return b.nth(i)
    return None


def ouvrir_groupe(page, url):
    page.goto(url, wait_until="domcontentloaded")
    attendre(page, 4, 6)
    verifier_page(page, "facebook")
    fermer_fenetres(page)
    if "/groups/" not in page.url:
        raise Annuler(f"groupe introuvable ({page.url[:80]})")


@executant("facebook", "rejoindre_groupe")
def fb_rejoindre(pw, g, voir=False):
    page = page_de(pw, "facebook", voir)
    ouvrir_groupe(page, g["cible"])
    if bouton_visible(page, DEJA, "div[role='main']") or bouton_visible(page, DEJA):
        return log("   déjà membre ou demande déjà envoyée")
    b = bouton_visible(page, REJOINDRE, "div[role='main']") or bouton_visible(page, REJOINDRE)
    if not b:
        raise Annuler("bouton Rejoindre absent")
    langue = langue_du(page)
    b.click()
    attendre(page, 3, 5)
    verifier_page_hors_dialogue(page)
    dialogue = page.locator('div[role="dialog"]:has(textarea), div[role="dialog"]:has(input), div[role="dialog"]:has([role="radio"]), '
                            'div[role="dialog"]:has([role="checkbox"])').last
    if dialogue.count():
        n = repondre_questions(page, dialogue, g.get("cible_nom") or page.title(), langue,
                               recrutement=(g.get("message") or "") == "motif:recrutement")   # V12, mis par volume-remplir
        envoi = bouton_visible(page, ENVOYER, 'div[role="dialog"]')
        if not envoi:
            raise Annuler("bouton d'envoi des réponses introuvable")
        for _ in range(10):
            if envoi.get_attribute("aria-disabled") != "true":
                break
            page.wait_for_timeout(1000)
        else:
            page.keyboard.press("Escape")
            raise Annuler("réponses obligatoires impossibles à donner honnêtement (ex. courriel exigé)")
        envoi.click()
        attendre(page, 3, 5)
        log(f"   {n} questions d'admission répondues")
    verifier_page_hors_dialogue(page)
    if not (bouton_visible(page, DEJA) or not bouton_visible(page, REJOINDRE, "div[role='main']")):
        raise RuntimeError("la demande d'adhésion ne semble pas partie")
    noter_adhesion(g, page)


def verifier_page_hors_dialogue(page):
    """Le dialogue d'admission contient souvent « rules » ou « verify » : on ne cherche le blocage que dans l'URL et les iframes."""
    url = page.url.lower()
    if re.search(r"/login|/checkpoint", url):
        raise Blocage("checkpoint" if "checkpoint" in url else "session_expiree", url[:120])
    if page.locator('iframe[src*="captcha"], iframe[src*="arkoselabs"], iframe[title*="captcha" i]').count():
        raise Blocage("captcha", "iframe")


def noter_adhesion(g, page):
    """Même journal local que navigateur.py (adhesions.json), pour qu'il ne redemande jamais le même groupe."""
    from navigateur import ADHESIONS, TZ, ecrire, lire
    gid = g["cible"].rstrip("/").split("/groups/")[-1]
    faites = lire(ADHESIONS, [])
    faites.append({"quand": dt.datetime.now(TZ).isoformat(), "id": gid, "nom": (g.get("cible_nom") or page.title())[:120],
                   "recherche": "file_gestes", "etat": "demande"})
    ecrire(ADHESIONS, faites)


@executant("facebook", "publier_groupe")
def fb_publier(pw, g, voir=False):
    from navigateur import JOURNAL, TZ, ecrire, lire, taper
    url = g["cible"].split("#")[0]
    gid = url.rstrip("/").split("/groups/")[-1]
    message = (g.get("message") or "").strip()
    if not message or re.search(r"https?://|www\.", message):
        raise Annuler("aucun texte approuvé, ou lien dans le texte")
    journal = lire(JOURNAL, [])
    limite = (dt.datetime.now(TZ) - dt.timedelta(days=7)).isoformat()
    if any(x["groupe"] == gid and x.get("ok") and x["quand"] > limite for x in journal):
        raise Annuler("déjà publié dans ce groupe ces 7 derniers jours")
    page = page_de(pw, "facebook", voir)
    ouvrir_groupe(page, url)
    attente = re.search(r"en attente d.approbation|pending (admin )?approval|request is pending|demande de participation est en attente",
                        page.inner_text("div[role='main']", timeout=5000), re.I)
    if attente or bouton_visible(page, ["Cancel request", "Annuler la demande"], "div[role='main']") \
            or not bouton_visible(page, DEJA, "div[role='main']"):
        raise Reporter(3, "adhésion pas encore acceptée")
    ouvrir = page.locator(COMPOSER).first
    if not ouvrir.count():
        raise Reporter(3, "pas de champ de publication (adhésion en attente ou groupe fermé aux publications)")
    ouvrir.click()
    dialogue = page.locator('div[role="dialog"]:has([contenteditable="true"])').last
    zone = dialogue.locator('[contenteditable="true"]').first
    zone.wait_for(timeout=20_000)
    taper(page, zone, message)
    publier = dialogue.locator('div[aria-label="Post"][role="button"], div[aria-label="Publier"][role="button"]').first
    for _ in range(20):
        if publier.get_attribute("aria-disabled") != "true":
            break
        page.wait_for_timeout(1500)
    publier.click()
    for _ in range(24):
        page.wait_for_timeout(5000)
        if not page.locator('div[role="dialog"] [contenteditable="true"]').count():
            journal.append({"quand": dt.datetime.now(TZ).isoformat(), "groupe": gid, "nom": g.get("cible_nom") or "",
                            "post_id": f"texte-{g['id']}", "ok": True})
            ecrire(JOURNAL, journal[-2000:])
            return
    verifier_page(page, "facebook")
    raise RuntimeError("la fenêtre de publication ne s'est pas fermée")


COMMENTER = ('div[role="textbox"][contenteditable="true"][aria-label*="comment" i], '
             'div[role="textbox"][contenteditable="true"][aria-label*="comment" i], '
             'div[role="textbox"][contenteditable="true"][aria-label*="Répondre" i], '
             'div[role="textbox"][contenteditable="true"][aria-label*="Écrivez" i]')


@executant("facebook", "repondre")
def fb_repondre(pw, g, voir=False):
    """V14 : réponse publique APPROUVÉE par Philippe (reponses.py) sous une publication de groupe, depuis la page."""
    from navigateur import taper
    from lib import sb_update
    message = (g.get("message") or "").strip()
    if not message or re.search(r"https?://|www\.", message):
        raise Annuler("aucun texte approuvé, ou lien dans le texte")
    page = page_de(pw, "facebook", voir)
    page.goto(g["cible"], wait_until="domcontentloaded")
    attendre(page, 4, 6)
    verifier_page(page, "facebook")
    fermer_fenetres(page)
    if re.search(r"content isn.t available|ce contenu n.est pas disponible", page.inner_text("body", timeout=5000)[:3000], re.I):
        raise Annuler("publication supprimée ou réservée aux membres")
    zone = page.locator(COMMENTER).first
    if not zone.count():
        bouton = page.get_by_role("button", name=re.compile(r"^(Comment|Commenter|Leave a comment)$", re.I)).first
        if bouton.count():
            bouton.click()
            attendre(page, 2, 3)
        zone = page.locator(COMMENTER).first
    if not zone.count():
        raise Reporter(3, "pas de champ de commentaire (pas membre du groupe ou commentaires fermés)")
    taper(page, zone, message)
    page.keyboard.press("Enter")
    attendre(page, 4, 6)
    verifier_page(page, "facebook")
    if zone.count() and message[:30] in (zone.inner_text(timeout=3000) or ""):
        raise RuntimeError("le commentaire est resté dans le champ (pas envoyé)")
    sb_update("reddit_commentaires", f"plateforme=eq.facebook&fil_url=eq.{g['cible']}&statut=eq.en_file",
              {"statut": "publie", "publie_le": dt.datetime.now(dt.timezone.utc).isoformat(), "url_commentaire": g["cible"]})


# ---------------------------------------------------------------- outils
def amorcer():
    """Groupes déjà rejoints ou demandés par l'ancien navigateur.py → file_gestes « fait », pour que
    volume-remplir les compte (publication) et ne les redemande pas."""
    from navigateur import ADHESIONS, GROUPES, lire
    maintenant = dt.datetime.now(dt.timezone.utc).isoformat()
    lignes = {}
    for x in lire(GROUPES, []) + [a for a in lire(ADHESIONS, []) if a.get("etat") == "demande"]:
        url = f"https://www.facebook.com/groups/{x['id']}"
        lignes[url] = {"plateforme": "facebook", "type": "rejoindre_groupe", "systeme": 6, "cible": url,
                       "cible_nom": x.get("nom"), "statut": "fait", "fait_le": maintenant, "priorite": 50,
                       "planifie_pour": maintenant[:10]}
    gestes.sb_insert_ignorer("file_gestes", list(lignes.values()))
    log(f"{len(lignes)} groupes déjà rejoints ou demandés mis en file comme faits")


def essai(url, voir=False):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            page = page_de(pw, "facebook", voir)
            ouvrir_groupe(page, url)
            print("titre :", page.title())
            print("déjà :", bool(bouton_visible(page, DEJA)), "| rejoindre :", bool(bouton_visible(page, REJOINDRE)),
                  "| champ de publication :", page.locator(COMPOSER).count() > 0, "| langue :", langue_du(page))
        finally:
            fermer()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "essai" and len(sys.argv) > 2:
        essai(sys.argv[2], "--voir" in sys.argv)
    elif cmd == "amorcer":
        amorcer()
    else:
        print(__doc__)
