"""Statistiques réelles de nos publications (2 déc. 2026, demande de Philippe :
« vérifier dans les réseaux celles qui performent bien, pour t'entraîner »).

Chaque nuit, avant la rédaction : une requête par réseau (pas une par post) pour
lire vues / j'aime / commentaires / partages / sauvegardes, rangées dans
social_publications.stats. lib.apprentissage() s'en sert pour dire aux
générateurs quoi décliner et quoi éviter.

    python3 stats.py
"""
import datetime as dt
import json
import urllib.parse

from lib import CONFIG, env, http, sb_select, sb_update
from publier import outil


def listes(obj):
    """Toutes les listes d'objets à `id` trouvées dans une réponse de forme inconnue."""
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) and "id" in x for x in obj):
            yield obj
        for x in obj:
            yield from listes(x)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from listes(v)


def total(d, cle):
    v = d.get(cle) or {}
    return int((v.get("summary") or {}).get("total_count") or v.get("count") or 0) if isinstance(v, dict) else int(v or 0)


def instagram():
    rep = outil("INSTAGRAM_GET_IG_USER_MEDIA", {
        "ig_user_id": CONFIG["plateformes"]["instagram"].get("ig_user_id") or "me", "limit": 100,
        "fields": "id,like_count,comments_count,insights.metric(views,reach,saved,shares)"})
    res = {}
    for liste in listes(rep):
        for m in liste:
            ins = {}
            for x in ((m.get("insights") or {}).get("data") or []):
                ins[x.get("name")] = ((x.get("values") or [{}])[0]).get("value", 0)
            res[str(m["id"])] = {"vues": ins.get("views", 0), "portee": ins.get("reach", 0),
                                 "likes": m.get("like_count", 0), "commentaires": m.get("comments_count", 0),
                                 "partages": ins.get("shares", 0), "sauvegardes": ins.get("saved", 0)}
    return res


def facebook():
    rep = outil("FACEBOOK_GET_PAGE_POSTS", {
        "page_id": CONFIG["plateformes"]["facebook"]["page_id"], "limit": 100,
        "fields": "id,attachments{target},reactions.summary(true),comments.summary(true),shares"})
    res = {}
    for liste in listes(rep):
        for p in liste:
            s = {"likes": total(p, "reactions"), "commentaires": total(p, "comments"), "partages": total(p, "shares")}
            res[str(p["id"])] = s
            # notre id_externe = l'id de la photo ou de la vidéo (cible de la pièce jointe), pas celui du post
            for a in ((p.get("attachments") or {}).get("data") or []):
                if (a.get("target") or {}).get("id"):
                    res[str(a["target"]["id"])] = s
    return res


def youtube(ids):
    """Avec NOTRE clé API (quota gratuit de 10 000/jour), pas le quota partagé de Composio."""
    res = {}
    for i in range(0, len(ids), 50):
        q = urllib.parse.urlencode({"part": "statistics", "id": ",".join(ids[i:i + 50]), "key": env("YOUTUBE_API_KEY")})
        for v in (http(f"https://www.googleapis.com/youtube/v3/videos?{q}") or {}).get("items", []):
            s = v.get("statistics", {})
            res[v["id"]] = {"vues": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                            "commentaires": int(s.get("commentCount", 0))}
    return res


def main():
    depuis = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=45)).isoformat()
    pubs = sb_select("social_publications", f"statut=eq.publie&id_externe=not.is.null&publie_le=gte.{depuis}"
                                            "&select=id,plateforme,id_externe")
    par_reseau = {}
    for p in pubs or []:
        par_reseau.setdefault(p["plateforme"], []).append(p)
    lecteurs = {"instagram": lambda ps: instagram(), "facebook": lambda ps: facebook(),
                "youtube": lambda ps: youtube([p["id_externe"] for p in ps])}
    for reseau, ps in par_reseau.items():
        if reseau not in lecteurs:
            continue
        try:
            stats = lecteurs[reseau](ps)
        except Exception as e:  # un réseau en panne n'empêche pas les autres
            print(f"  {reseau} : stats illisibles ({str(e)[:150]})")
            continue
        n = 0
        for p in ps:
            s = stats.get(str(p["id_externe"]))
            if s:
                s["lu_le"] = dt.datetime.now(dt.timezone.utc).isoformat()
                sb_update("social_publications", f"id=eq.{p['id']}", {"stats": s})
                n += 1
        print(f"{reseau} : {n}/{len(ps)} publications mises à jour")


if __name__ == "__main__":
    main()
