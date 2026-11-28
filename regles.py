"""Garde-fous : un post qui viole une règle maison n'est jamais publié."""
import re

INTERDITS = [
    (r"free\s+trial|essai\s+gratuit|\btrial\b|try it free|free for \d+ days", "essai gratuit"),
    (r"testimonial|our (clients|customers)|customers? (say|love)|clients? (say|love)|case study|trusted by \d", "fausse preuve"),
    (r"\b\d{3}[\s.-]\d{3}[\s.-]\d{4}\b|\(\d{3}\)\s*\d{3}", "numéro de téléphone"),
    (r"\bphil(ippe)?\b|leroux|founder|fondateur", "nom de personne"),
    (r"\bnaxos\b|adele|adèle|ménage qc", "nom d'entreprise cliente"),
    (r"\$\s?\d[\d,.]*\s?(/|per)\s?(mo|month)|\d+\s?\$\s?/\s?mois", "prix d'abonnement"),
    (r"\b(\d+[,\d]*\+?)\s+(businesses|contractors|companies|owners)\s+(use|trust|chose)", "nombre de clients"),
    (r"\bdelve|game[- ]changer|\bunlock|\belevate|\bleverage|supercharge|seamless|revolutioniz|fast-paced world|\bharness|\bempower|tapestry", "mot creux"),
    (r"déménag", "déménagement"),
    (r"stripe|online payments?|pay online|paiement en ligne", "paiement en ligne"),
]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def textes_du_post(p):
    morceaux = [p.get("accroche", ""), p.get("voix", "")]
    for s in p.get("slides", []):
        morceaux += [s.get("titre", ""), s.get("texte", "")]
    morceaux += [v for v in (p.get("legendes") or {}).values() if isinstance(v, str)]
    return morceaux


def verifier(p):
    """Rend la liste des violations (vide = publiable)."""
    fautes = []
    tout = "\n".join(textes_du_post(p))
    for motif, nom in INTERDITS:
        m = re.search(motif, tout, re.I)
        if m:
            fautes.append(f"{nom} : « {m.group(0)} »")
    for s in p.get("slides", []):
        if EMOJI.search(s.get("titre", "") + s.get("texte", "")):
            fautes.append("émoji dans une diapo")
            break
    if not 3 <= len(p.get("slides", [])) <= 9:
        fautes.append("nombre de diapos hors 3-9")
    if len(p.get("accroche", "")) > 110:
        fautes.append("accroche trop longue")
    lien = p.get("lien") or ""
    if lien and not lien.startswith("https://crescendoconsultation.ca/"):
        fautes.append("lien hors du site")
    return fautes
