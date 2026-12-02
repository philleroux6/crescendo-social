"""Courriel du matin à Philippe (iCloud) : ce que le robot a produit pendant la nuit,
avec UN lien vers la page où il coche ce qui peut être publié (2 déc. 2026).
Rien n'est publié sans ce geste. Philippe ne lit pas les boîtes @crescendoconsultation :
tout passe par philleroux6@icloud.com.

    python3 matin.py            # envoie s'il y a quelque chose à approuver
    python3 matin.py --essai    # affiche le courriel sans l'envoyer
"""
import json
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage

from lib import sb_insert, sb_select

VERS = os.environ.get("ALERTE_VERS", "philleroux6@icloud.com")
SITE = "https://crescendoconsultation.ca"
NOMS = {"carrousel": "Carrousel", "short": "Vidéo courte", "longue": "Vidéo longue"}


def main(essai=False):
    posts = sb_select("social_posts", "statut=eq.a_approuver&select=id,type,accroche&order=cree_le") or []
    reddit = sb_select("reddit_commentaires", "statut=eq.propose&select=subreddit,fil_titre&order=cree_le") or []
    if not posts and not reddit:
        return print("Rien à approuver : pas de courriel.")
    jeton = sb_insert("social_approbations", [{}])[0]["jeton"]
    lien = f"{SITE}/approbation/{jeton}"
    lignes = [f"Bonjour Philippe,", "",
              f"Le robot a préparé {len(posts)} publication(s) et {len(reddit)} commentaire(s) Reddit cette nuit.",
              "Rien ne sera publié tant que tu ne l'as pas coché :", "", f"👉 {lien}", ""]
    if posts:
        lignes.append("PUBLICATIONS")
        lignes += [f"• {NOMS.get(p.get('type'), 'Post')} : {p['accroche']}" for p in posts]
        lignes.append("")
    if reddit:
        lignes.append("COMMENTAIRES REDDIT (réchauffement de u/CrescendoCRM)")
        lignes += [f"• r/{r['subreddit']} : {r['fil_titre']}" for r in reddit]
        lignes.append("")
    lignes += ["Ce qui n'est pas coché est refusé et ne sera jamais publié.",
               "Tes choix servent à entraîner le robot (ce que tu aimes, ce que tu refuses).",
               "Le lien est valide 4 jours.", "", "— Le robot de contenu Crescendo"]
    sujet = f"🗓️ À approuver : {len(posts)} publication(s)" + (f" + {len(reddit)} Reddit" if reddit else "")
    if essai:
        return print(sujet + "\n\n" + "\n".join(lignes))
    b = json.loads(os.environ["ALERTE_BOITE"])
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = sujet, f"Crescendo <{b['adresse']}>", VERS
    msg.set_content("\n".join(lignes))
    with smtplib.SMTP_SSL(b["hote"], 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(b["utilisateur"], b["motdepasse"])
        s.send_message(msg)
    print(f"Courriel envoyé à {VERS} : {sujet}")


if __name__ == "__main__":
    main("--essai" in sys.argv)
