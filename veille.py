"""Veille : ce qui a de l'engagement EN CE MOMENT chez les entrepreneurs en services résidentiels.

- YouTube (API officielle, gratuite) : vidéos des 14 derniers jours, classées par vues/jour
  pondérées par le taux d'engagement ((j'aime + commentaires) / vues).
- Reddit (flux RSS « top de la semaine ») : les sujets qui font réagir les propriétaires.
Coût : ~1 500 unités YouTube par passage sur 10 000 gratuites par jour. Zéro dollar.
"""
import datetime as dt
import math
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

from lib import CONFIG, env, http, sb_insert

YT = "https://www.googleapis.com/youtube/v3"


def duree_s(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else 0


def anglais(s):
    langue = (s.get("defaultAudioLanguage") or s.get("defaultLanguage") or "en").lower()
    lettres = [c for c in s["title"] if c.isalpha()]
    etranger = sum(1 for c in lettres if not c.isascii()) / max(len(lettres), 1)
    hispano = re.search(r"\b(como|para|negocio|una|demanda|recibimos|cómo)\b", s["title"], re.I)
    return langue.startswith("en") and etranger < 0.1 and not hispano


def youtube():
    cle = env("YOUTUBE_API_KEY")
    depuis = (dt.datetime.utcnow() - dt.timedelta(days=CONFIG["veille"]["jours"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    trouves = {}
    for q in CONFIG["veille"]["requetes_youtube"]:
        try:
            r = http(f"{YT}/search?" + urllib.parse.urlencode({
                "part": "snippet", "q": q, "type": "video", "order": "viewCount", "relevanceLanguage": "en",
                "publishedAfter": depuis, "maxResults": 15, "key": cle}))
        except Exception as e:
            print(f"  youtube « {q} » : {e}")
            continue
        for it in r.get("items", []):
            trouves.setdefault(it["id"]["videoId"], q)
    ids = list(trouves)
    lignes = []
    for i in range(0, len(ids), 50):
        r = http(f"{YT}/videos?" + urllib.parse.urlencode({
            "part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50]), "key": cle}))
        for v in r.get("items", []):
            s, st = v["snippet"], v.get("statistics", {})
            vues = int(st.get("viewCount", 0))
            if vues < 500 or not anglais(s):
                continue
            likes, com = int(st.get("likeCount", 0)), int(st.get("commentCount", 0))
            publie = dt.datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
            jours = max((dt.datetime.now(dt.timezone.utc) - publie).total_seconds() / 86400, 0.5)
            engagement = (likes + com) / vues
            lignes.append({
                "source": "youtube", "ref": v["id"], "titre": s["title"][:300], "auteur": s["channelTitle"],
                "requete": trouves[v["id"]], "vues": vues, "likes": likes, "commentaires": com,
                "publie_le": s["publishedAt"], "score": round(vues / jours * (1 + 20 * engagement), 2),
                "donnees": {"court": duree_s(v["contentDetails"].get("duration")) <= 75,
                            "engagement": round(engagement, 4),
                            "description": (s.get("description") or "")[:400],
                            "tags": (s.get("tags") or [])[:10]}})
    return lignes


def reddit():
    lignes = []
    ns = {"a": "http://www.w3.org/2005/Atom"}
    for sub in CONFIG["veille"]["subreddits"]:
        racine = None
        for essai in range(2):
            time.sleep(5 + 10 * essai)  # Reddit coupe à ~1 requête / 3 s sans compte
            try:
                xml = http(f"https://www.reddit.com/r/{sub}/top/.rss?t=week&limit=15",
                           entetes={"User-Agent": "Mozilla/5.0 (compatible; content-research/1.0)"}, brut=True)
                racine = ET.fromstring(xml)
                break
            except Exception as e:
                print(f"  reddit r/{sub} : {e}")
                if "404" in str(e) or "403" in str(e):
                    break
        if racine is None:
            continue
        for rang, e in enumerate(racine.findall("a:entry", ns)):
            lien = e.find("a:link", ns).get("href")
            lignes.append({
                "source": "reddit", "ref": lien, "titre": e.findtext("a:title", "", ns)[:300],
                "auteur": f"r/{sub}", "requete": sub, "publie_le": e.findtext("a:published", None, ns),
                "score": round(100 / (rang + 1), 2), "donnees": {"rang": rang + 1}})
    return lignes


def main():
    lignes = youtube() + reddit()
    print(f"Veille : {sum(l['source'] == 'youtube' for l in lignes)} vidéos, "
          f"{sum(l['source'] == 'reddit' for l in lignes)} fils Reddit")
    for i in range(0, len(lignes), 200):
        sb_insert("social_veille", lignes[i:i + 200], upsert="source,ref")
    for l in sorted(lignes, key=lambda l: -(l["score"] or 0))[:10]:
        print(f"  {l['score']:>10}  {l['source']:<7} {l['titre'][:80]}")


if __name__ == "__main__":
    sys.exit(main())
