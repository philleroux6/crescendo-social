"""Voix off des shorts (Philippe, 8 déc. 2026 : « une voix naturelle pour mes shorts, adaptée à chaque vidéo »).

Une partie des shorts seulement (config.json → shorts_avec_voix). La voix ET le jeu changent avec le
format ; la graine du post choisit entre deux voix pour que deux vidéos de suite ne sonnent pas pareil.
Gratuit : Gemini TTS, environ 10 requêtes par jour et par modèle. Quota épuisé → le short sort muet.
"""
import random

COMMUN = ("You are a real person talking to a friend, recorded on a phone mic in a quiet room. Not a narrator, not an ad. "
          "Use contractions, uneven pacing, small breaths, and let some words trail off. Never sound like you are reading. "
          "Leave a clear half-second pause between paragraphs. Say only the text.")
JEU = {
    "drole": (["Puck", "Zubenelgenubi"], "Deadpan, dry humour. You have lived this a hundred times. Hold back a laugh on the last line."),
    "histoire": (["Algieba", "Sulafat"], "Telling a story over coffee. Start low and curious, slow down before the turn."),
    "argent": (["Iapetus", "Achird"], "Working the numbers out loud on a tailgate. Matter-of-fact, then a little surprised by the total."),
    "conseil": (["Achird", "Sulafat"], "An experienced tradesperson giving a younger one a tip. Relaxed, warm, direct."),
    "mythe": (["Zubenelgenubi", "Algieba"], "Politely fed up with bad advice. Quick first line, then calm and sure."),
}
FORMATS = {"drole": "drole", "question": "drole", "histoire": "histoire", "avant_apres": "histoire", "calcul": "argent", "prix": "argent",
           "price_check": "argent", "calculatrice": "argent", "mythe": "mythe", "erreurs": "mythe"}


def choisir(format_, graine):
    """(voix, consigne de jeu) pour ce short ; toujours la même pour la même graine."""
    noms, jeu = JEU[FORMATS.get(format_ or "", "conseil")]
    return random.Random(str(graine)).choice(noms), f"{COMMUN}\n{jeu}\n\nText:"
