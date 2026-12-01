"""Musique de fond : un morceau libre de droits (Mixkit, musique/musiques.json) mixé sous la vidéo.

On ne peut pas ajouter les sons tendance de TikTok/Instagram par API ; on intègre donc la musique
dans le fichier. L'humeur suit le format du post ; le morceau varie d'un post à l'autre.
"""
import json
import random
import subprocess
from pathlib import Path

ICI = Path(__file__).parent
DOSSIER = ICI / "musique"
HUMEURS = {
    "drole": ["drole", "funk"], "question": ["drole", "funk"], "mythe": ["funk", "drole"], "histoire": ["chill", "drole"],
    "calcul": ["hiphop", "chill"], "prix": ["hiphop", "chill"], "price_check": ["hiphop", "chill"], "calculatrice": ["chill", "hiphop"],
    "systeme": ["funk", "hiphop"], "avant_apres": ["funk", "hiphop"], "erreurs": ["hiphop", "funk"],
    "guide": ["chill"], "checklist": ["chill"], "liste": ["chill", "funk"],
}


def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


def choisir(format_, graine):
    try:
        pistes = json.loads((DOSSIER / "musiques.json").read_text())["pistes"]
    except FileNotFoundError:
        return None
    humeurs = HUMEURS.get(format_ or "", ["chill", "funk", "hiphop", "drole"])
    rnd = random.Random(str(graine))
    candidates = [p for p in pistes if p["humeur"] in humeurs and (DOSSIER / p["fichier"]).exists()]
    return DOSSIER / rnd.choice(candidates)["fichier"] if candidates else None


def duree(mp4):
    r = subprocess.run([ffmpeg(), "-i", str(mp4)], capture_output=True, text=True)
    import re
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 30.0


def mixer(mp4, format_=None, graine=None, volume=0.32, garder_son=False):
    """Remplace (ou mélange) la piste audio de mp4 par un morceau, fondu au début et à la fin. Sur place."""
    mp4 = Path(mp4)
    piste = choisir(format_, graine or mp4.name)
    if not piste:
        return None
    d = duree(mp4)
    depart = random.Random(str(graine)).choice([0, 0, 4, 8, 12])
    sortie = mp4.with_name(mp4.stem + "_m.mp4")
    fondu = f"volume={volume},afade=t=in:d=0.6,afade=t=out:st={max(0, d - 1.5):.2f}:d=1.5"
    if garder_son:
        filtre = f"[1:a]{fondu}[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]"
    else:
        filtre = f"[1:a]{fondu},atrim=0:{d:.2f}[a]"
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(mp4), "-ss", str(depart), "-stream_loop", "-1", "-i", str(piste),
                    "-filter_complex", filtre, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                    "-t", f"{d:.2f}", "-movflags", "+faststart", str(sortie)], check=True)
    sortie.replace(mp4)
    return piste.name
