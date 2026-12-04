"""Courriel du matin à Philippe (iCloud) : ce que le robot a produit pendant la nuit,
avec UN lien vers la page où il coche ce qui peut être publié (2 déc. 2026).
Rien n'est publié sans ce geste. Philippe ne lit pas les boîtes @crescendoconsultation :
tout passe par philleroux6@icloud.com.

    python3 matin.py            # envoie s'il y a quelque chose à approuver
    python3 matin.py --essai    # affiche le courriel sans l'envoyer
"""
import os
import sys

from lib import courriel_philippe, sb_insert, sb_select

VERS = os.environ.get("ALERTE_VERS", "philleroux6@icloud.com")
SITE = "https://crescendoconsultation.ca"
NOMS = {"carrousel": "Carrousel", "short": "Vidéo courte", "longue": "Vidéo longue"}


def main(essai=False):
    posts = sb_select("social_posts", "statut=eq.a_approuver&select=id,type,accroche&order=cree_le") or []
    tous = sb_select("reddit_commentaires", "statut=eq.propose&select=plateforme,subreddit,fil_titre&order=cree_le") or []
    reddit = [r for r in tous if r.get("plateforme", "reddit") == "reddit"]
    quora = [r for r in tous if r.get("plateforme") == "quora"]
    if not posts and not reddit and not quora:
        # Philippe attend ce courriel chaque matin : un silence ressemble à un oubli.
        run = os.environ.get("GITHUB_RUN_ID")
        lien_run = f"https://github.com/{os.environ.get('GITHUB_REPOSITORY')}/actions/runs/{run}" if run else ""
        if essai:
            return print("Rien à approuver (courriel d'avertissement non envoyé en essai).")
        courriel_philippe("⚠️ Rien à approuver ce matin",
                          "Le robot n'a rien produit cette nuit (une étape a échoué, souvent Gemini surchargé).\n"
                          "Rien n a été publié. Une production de rattrapage se lance seule à 6 h 10 ; sinon la prochaine nuit.\n\n" + lien_run)
        return print("Rien à approuver : avertissement envoyé.")
    jeton = "ESSAI" if essai else sb_insert("social_approbations", [{}])[0]["jeton"]
    lien = f"{SITE}/approbation/{jeton}"
    lignes = [f"Bonjour Philippe,", "",
              f"En attente : {len(posts)} publication(s), {len(reddit)} commentaire(s) Reddit et {len(quora)} réponse(s) Quora (cette nuit + jours précédents non traités).",
              "Rien ne sera publié tant que tu ne l'as pas approuvé. La page classe tout par journée :", "", f"👉 {lien}", ""]
    if posts:
        lignes.append("PUBLICATIONS")
        lignes += [f"• {NOMS.get(p.get('type'), 'Post')} : {p['accroche']}" for p in posts]
        lignes.append("")
    if reddit:
        lignes.append("COMMENTAIRES REDDIT (réchauffement de u/CrescendoCRM)")
        lignes += [f"• r/{r['subreddit']} : {r['fil_titre']}" for r in reddit]
        lignes.append("")
    if quora:
        lignes.append("RÉPONSES QUORA (compte Crescendo)")
        lignes += [f"• {r['subreddit']} : {r['fil_titre']}" for r in quora]
        lignes.append("")
    lignes += ["Ce que tu ne touches pas reste en attente : tu peux le publier un autre jour.",
               "Tes choix servent à entraîner le robot (ce que tu aimes, ce que tu refuses).",
               "Le lien est valide 4 jours.", "", "— Le robot de contenu Crescendo"]
    sujet = f"🗓️ À approuver : {len(posts)} publication(s)" + (f" + {len(reddit)} Reddit" if reddit else "") + (f" + {len(quora)} Quora" if quora else "")
    if essai:
        return print(sujet + "\n\n" + "\n".join(lignes))
    courriel_philippe(sujet, "\n".join(lignes))
    print(f"Courriel envoyé à {VERS} : {sujet}")


if __name__ == "__main__":
    main("--essai" in sys.argv)
