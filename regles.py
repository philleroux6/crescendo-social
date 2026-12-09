"""Garde-fous : un post qui viole une règle maison n'est jamais publié."""
import re

INTERDITS = [
    (r"free\s+trial|essai\s+gratuit|\btrial\b|try it free|free for \d+ days", "essai gratuit"),
    (r"testimonial|our (clients|customers)|customers? (say|love)|clients? (say|love)|case study|trusted by \d", "fausse preuve"),
    (r"\b\d{3}[\s.-]\d{3}[\s.-]\d{4}\b|\(\d{3}\)\s*\d{3}", "numéro de téléphone"),
    (r"\bphil(ippe)?\b|leroux|founder|fondateur", "nom de personne"),
    (r"\bnaxos\b|adele|adèle|ménage qc", "nom d'entreprise cliente"),

    (r"\b(\d+[,\d]*\+?)\s+(businesses|contractors|companies|owners)\s+(use|trust|chose)", "nombre de clients"),
    (r"\bdelve|game[- ]changer|\bunlock|\belevate|\bleverage|supercharge|seamless|revolutioniz|fast-paced world|\bharness(?:es|ing)? (?:the|your|our|its)\b|\bempower|tapestry", "mot creux"),
    (r"déménag", "déménagement"),
    # Statistique sans source (« 80% of callers… », « most homeowners… studies show ») : interdit (30 nov.).
    (r"\b\d{1,3}(\.\d)?\s?(%|percent)|studies show|research shows|statistics show|according to (a|one) (study|survey)", "statistique non sourcée"),
    (r"stripe|online payments?|pay online|paiement en ligne", "paiement en ligne"),
]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def textes_du_post(p):
    morceaux = [p.get("accroche", ""), p.get("voix", "")]
    for s in p.get("slides", []):
        morceaux += [s.get("titre", ""), s.get("texte", "")]
    morceaux += [v for v in (p.get("legendes") or {}).values() if isinstance(v, str)]
    # Shorts et vidéos longues : ce qui est dit, sous-titré et affiché.
    for sc in p.get("scenes") or []:
        v = sc.get("v") or {}
        morceaux += [sc.get("dit", ""), sc.get("sous", ""), v.get("texte", ""), v.get("titre", ""), v.get("etiquette", "")]
        morceaux += list(v.get("items") or [])
    return [m for m in morceaux if isinstance(m, str)]


# Nos prix (CAD, USD, EUR, engagement annuel) : jamais dans un post. Un montant mensuel d'exemple
# (« un plombier qui rate $4,800 par mois ») reste permis, sauf s'il parle d'abonnement ou de forfait.
NOS_PRIX = {"399", "499", "319", "1999", "1,999", "289", "359", "1439", "1,439", "360", "249", "309", "1239", "1,239", "3828", "4788", "3,828", "4,788"}
MONTANT_MOIS = re.compile(r"\$\s?(\d[\d,.]*)\s?(/|per|a|an)?\s?(mo\b|month)|(\d[\d\s,.]*)\s?\$\s?(/|par)\s?mois", re.I)
ABONNEMENT = re.compile(r"subscription|abonnement|our plan|the plan|forfait|crescendo costs|costs only", re.I)


def prix_abonnement(tout):
    for m in MONTANT_MOIS.finditer(tout):
        nombre = (m.group(1) or m.group(4) or "").strip().rstrip(".,").replace(" ", "")
        voisin = tout[max(0, m.start() - 60):m.end() + 60]
        if nombre in NOS_PRIX or ABONNEMENT.search(voisin):
            return m.group(0)
    return None


def verifier(p):
    """Rend la liste des violations (vide = publiable)."""
    fautes = []
    tout = "\n".join(textes_du_post(p))
    prix = prix_abonnement(tout)
    if prix:
        fautes.append(f"prix d'abonnement : « {prix} »")
    for motif, nom in INTERDITS:
        m = re.search(motif, tout, re.I)
        if m:
            fautes.append(f"{nom} : « {m.group(0)} »")
    for s in p.get("slides", []):
        if EMOJI.search(s.get("titre", "") + s.get("texte", "")):
            fautes.append("émoji dans une diapo")
            break
    video = p.get("type") in ("short", "longue")
    if not video and not 3 <= len(p.get("slides", [])) <= 9:
        fautes.append("nombre de diapos hors 3-9")
    if p.get("type") == "short" and not 5 <= len(p.get("scenes") or []) <= 12:
        fautes.append("short : nombre de scènes hors 5-12")
    if p.get("type") == "longue" and len(p.get("scenes") or []) < 20:
        fautes.append("vidéo longue trop courte")
    if len(p.get("accroche", "")) > 110:
        fautes.append("accroche trop longue")
    lien = p.get("lien") or ""
    if lien and not lien.startswith("https://getcrescendo.ca/"):
        fautes.append("lien hors du site")
    return fautes
