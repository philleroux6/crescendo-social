"""Publication : vide la file des publications arrivées à échéance, réseau par réseau, via Composio.

- Réseau pas encore connecté → « sans_compte » (rien ne s'accumule : le prochain post y ira
  dès que le compte sera branché).
- Échec → réessai au passage suivant, 3 essais au plus ; plus de 24 h de retard → « expire ».
- Plafond quotidien par réseau (config.json, max_jour).
Usage : python publier.py [--essai]   (--essai : montre ce qui partirait, n'envoie rien)
"""
import argparse
import datetime as dt
import hashlib
import json
import random
import re
import urllib.parse

from lib import CONFIG, composio, courriel_philippe, http, resultat_composio, sb_select, sb_supprimer, sb_update

P = CONFIG["plateformes"]


def utm(texte, plateforme):
    def ajoute(m):
        u = m.group(0)
        if "getcrescendo.ca" not in u or "utm_" in u:
            return u
        fin = re.search(r"[.,)]+$", u)
        coeur = u[:fin.start()] if fin else u
        sep = "&" if "?" in coeur else "?"
        return f"{coeur}{sep}utm_source={plateforme}&utm_medium=social&utm_campaign=organique" + (fin.group(0) if fin else "")
    return re.sub(r"https?://\S+", ajoute, texte or "")


def tags(post, n=6):
    return " ".join("#" + h for h in post["hashtags"][:n])


def ident(rep):
    """Premier identifiant trouvé dans une réponse de forme inconnue."""
    if isinstance(rep, dict):
        for k in ("id", "post_id", "media_id", "publish_id", "video_id", "name"):
            if isinstance(rep.get(k), (str, int)):
                return str(rep[k])
        for v in rep.values():
            r = ident(v)
            if r:
                return r
    if isinstance(rep, list):
        for v in rep:
            r = ident(v)
            if r:
                return r
    return None


def outil(slug, args):
    return resultat_composio(composio(slug, args))


def par_atelier(slug, args, champ, url_fichier, nom):
    """Outils qui exigent un FICHIER (YouTube, TikTok, X) : l'atelier Composio télécharge
    le média depuis notre URL publique puis appelle l'outil avec le chemin local."""
    code = f"""
import json, urllib.request
chemin = '/tmp/{nom}'
urllib.request.urlretrieve({url_fichier!r}, chemin)
args = json.loads({json.dumps(json.dumps(args))})
# Les outils Composio veulent un objet fichier {{name, mimetype, s3key}}, pas un chemin local.
up, err = upload_local_file(chemin)
if err:
    raise SystemExit(json.dumps({{"res": None, "err": "upload_local_file: " + str(err)}}))
d = up.get("data", up) if isinstance(up, dict) else {{}}
cle = d.get("s3key") or (d.get("uploaded_file") or {{}}).get("s3key") if isinstance(d, dict) else None
mime = "video/mp4" if chemin.endswith(".mp4") else "image/jpeg"
args[{champ!r}] = {{"name": {nom!r}, "mimetype": mime, "s3key": cle}}
res, err = run_composio_tool(tool_slug={slug!r}, arguments=args)
print(json.dumps({{"res": res, "err": str(err) if err else None}}, default=str)[:4000])
"""
    rep = composio(None, {"code_to_execute": code, "thought": "Téléverser un média planifié.",
                          "current_step": "PUBLIER", "current_step_metric": "1/1"},
                   outil_meta="COMPOSIO_REMOTE_WORKBENCH")
    brut = json.dumps(rep)
    if not re.search(r'\\*"err\\*": null', brut):
        raise RuntimeError(brut[:600])
    # 4 déc. 2026 : lire la VRAIE réponse de l'outil (imprimée dans stdout) ; avant, un refus
    # de TikTok/YouTube passait pour « publié (None) ».
    sortie = ""
    def chercher(o):
        nonlocal sortie
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "stdout" and isinstance(v, str):
                    sortie = v
                else:
                    chercher(v)
        elif isinstance(o, list):
            for v in o:
                chercher(v)
    chercher(rep)
    ligne = next((l for l in reversed(sortie.splitlines()) if l.startswith('{"res"')), None)
    if ligne:
        try:
            res = json.loads(ligne).get("res")
        except ValueError:
            return rep
        if isinstance(res, dict) and (res.get("successful") is False or res.get("error")):
            raise RuntimeError(json.dumps(res)[:600])
        return res
    return rep


def carrousel_ou_reel(post):
    return "reel" if int(hashlib.md5(post["id"].encode()).hexdigest(), 16) % 2 else "carrousel"


# ---------- un adaptateur par réseau ----------

def instagram(post, m, L):
    uid = P["instagram"].get("ig_user_id") or "me"
    legende = L["instagram"] + "\n\n" + tags(post)
    if post.get("type", "carrousel") != "carrousel" or carrousel_ou_reel(post) == "reel":
        c = outil("INSTAGRAM_POST_IG_USER_MEDIA", {"ig_user_id": uid, "media_type": "REELS", "video_url": m["video"],
                                                  "cover_url": m["vertical"][0], "caption": legende, "share_to_feed": True})
    else:
        enfants = [ident(outil("INSTAGRAM_POST_IG_USER_MEDIA", {"ig_user_id": uid, "image_url": u, "is_carousel_item": True}))
                   for u in m["carre"][:10]]
        c = outil("INSTAGRAM_POST_IG_USER_MEDIA", {"ig_user_id": uid, "media_type": "CAROUSEL",
                                                  "children": enfants, "caption": legende})
    r = outil("INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH", {"ig_user_id": uid, "creation_id": ident(c), "max_wait_seconds": 240})
    return ident(r), None


def facebook(post, m, L):
    if post.get("type", "carrousel") != "carrousel":
        r = outil("FACEBOOK_CREATE_VIDEO_POST", {"page_id": P["facebook"]["page_id"], "file_url": m["video"],
                                                "title": post["accroche"][:100], "published": True,
                                                "description": utm(L["facebook"], "facebook") + "\n\n" + tags(post, 4)})
        return ident(r), None
    r = outil("FACEBOOK_CREATE_PHOTO_POST", {"page_id": P["facebook"]["page_id"], "url": m["carre"][0],
                                            "message": utm(L["facebook"], "facebook") + "\n\n" + tags(post, 4),
                                            "published": True})
    return ident(r), None


def threads(post, m, L):
    if post.get("type", "carrousel") != "carrousel":
        r = outil("THREADS_CREATE_POST", {"media_type": "VIDEO", "video_url": m["video"], "user_id": "me",
                                          "text": utm(L["threads"], "threads")[:490], "alt_text": post["accroche"]})
        return ident(r), None
    r = outil("THREADS_CREATE_POST", {"media_type": "IMAGE", "image_url": m["carre"][0], "user_id": "me",
                                      "text": utm(L["threads"], "threads")[:490], "alt_text": post["accroche"]})
    return ident(r), None


def pinterest(post, m, L):
    r = outil("PINTEREST_CREATE_PIN", {"board_id": P["pinterest"]["board_id"],
                                       "media_source": {"source_type": "image_url", "url": m["carre"][0]},
                                       "link": utm(post["lien"], "pinterest"), "title": L["pinterest_titre"][:100],
                                       "description": L["pinterest_description"][:790], "alt_text": post["accroche"]})
    return ident(r), None


def gbp(post, m, L):
    r = outil("GOOGLE_BUSINESS_PROFILE_CREATE_LOCAL_POST", {
        "location_name": P["gbp"]["location_name"], "language_code": "en", "topic_type": "STANDARD",
        "summary": re.sub(r"https?://\S+", "", L["gbp"]).strip()[:1400],
        "media": [{"media_format": "PHOTO", "source_url": m["carre"][0]}],
        "call_to_action": {"action_type": "LEARN_MORE", "url": utm(post["lien"], "google")}})
    return ident(r), None


def youtube(post, m, L):
    if post.get("type") == "longue":  # vidéo longue : pas un Short
        titre = re.sub(r"\s*#shorts", "", L["youtube_titre"], flags=re.I)
    else:
        titre = L["youtube_titre"] if "#shorts" in L["youtube_titre"].lower() else L["youtube_titre"][:88] + " #shorts"
    rep = par_atelier("YOUTUBE_MULTIPART_UPLOAD_VIDEO", {
        "title": titre[:100], "description": utm(L["youtube_description"], "youtube") + "\n\n" + tags(post),
        "categoryId": "27", "privacyStatus": "public", "tags": post["hashtags"]}, "videoFile", m["video"],
        "longue.mp4" if post.get("type") == "longue" else "short.mp4")
    vid = ident(rep)
    if not vid:  # réponse parfois imbriquée en texte JSON : on cherche l'id vidéo YouTube (11 caractères)
        trouve = re.search(r'\\?"id\\?"\s*:\s*\\?"([A-Za-z0-9_-]{11})\\?"', json.dumps(rep))
        vid = trouve.group(1) if trouve else None
        if not vid:
            print(f"    youtube : id introuvable dans la réponse {json.dumps(rep)[:300]}")
    return vid, (f"https://youtube.com/shorts/{vid}" if vid and post.get("type") != "longue"
                 else f"https://youtu.be/{vid}" if vid else None)


def tiktok(post, m, L):
    """BROUILLON dans la boîte TikTok de @crescendocrm (2 déc. 2026, Philippe : « publie dans mes
    brouillons, je vais les publier manuellement »). Notre appli TikTok n'est pas auditée : la
    publication directe serait privée, le brouillon, lui, marche. Le brouillon n'a pas de légende :
    elle part sur l'iCloud de Philippe, prête à copier."""
    rep = par_atelier("TIKTOK_UPLOAD_VIDEO", {"publish": False}, "file_to_upload", m["video"], "tiktok.mp4")
    legende = (L["tiktok"] + " " + tags(post, 4))[:2100]
    try:
        courriel_philippe(f"📲 Brouillon TikTok prêt : {post['accroche'][:80]}",
                          "La vidéo est dans ta boîte TikTok (notification « brouillon » dans l'appli, compte @crescendocrm).\n\n"
                          "Ouvre-la, colle cette légende, puis Publier :\n\n" + legende +
                          "\n\nAstuce : active « Contenu de marque > Ta marque » si TikTok le propose.")
    except Exception as e:
        print(f"    tiktok : courriel de légende non envoyé ({str(e)[:120]})")
    return ident(rep), None


def x(post, m, L):
    texte = utm(L["x"], "x")[:270]
    try:
        rep = par_atelier("TWITTER_UPLOAD_MEDIA", {"media_category": "tweet_image"}, "media", m["carre"][0], "x.jpg")
        media_id = re.search(r'media_id(?:_string)?\\?"?:\s*\\?"?(\d{6,})', json.dumps(rep))
    except Exception as e:
        print(f"    x : image refusée ({str(e)[:100]}), texte seul")
        media_id = None
    args = {"text": texte}
    if media_id:
        args["media_media_ids"] = [media_id.group(1)]
    return ident(outil("TWITTER_CREATION_OF_A_POST", args)), None


def reddit(post, m, L):
    """Publication texte sur Reddit (9 déc. 2026, Philippe : « publier directement sur Reddit »).
    Compte u/CrescendoCRM par l'API officielle (Composio). Le contenu du post devient un texte
    utile sans lien ; un sub différent à chaque fois (config.json → plateformes.reddit.subs)."""
    if any((s.get("v") or {}).get("t") == "archives" for s in (post.get("scenes") or [])):
        raise ValueError("reddit : montage d'archives, rien à écrire")
    scenes = [s for s in (post.get("scenes") or []) if s.get("dit")]
    if post.get("slides"):
        titre = post["slides"][0].get("titre") or post["accroche"]
        corps = "\n\n".join(f"**{x.get('titre', '').strip()}**\n\n{x.get('texte', '').strip()}" for x in post["slides"][1:])
    elif scenes:
        titre, corps = post["accroche"], "\n\n".join(s["dit"].strip() for s in scenes)
    else:
        raise ValueError("reddit : rien à écrire pour ce post (montage d'archives)")
    question = re.sub(r"https?://\S+|#\w+", "", L.get("facebook", "")).strip()
    texte = (corps + ("\n\n" + question if question else "")).strip()
    subs = P["reddit"].get("subs") or ["sweatystartup"]
    deja = sb_select("social_publications", "plateforme=eq.reddit&statut=eq.publie&select=url&order=publie_le.desc&limit=1") or []
    precedent = re.search(r"/r/([^/]+)/", (deja[0].get("url") or "") if deja else "")
    restants = [x for x in subs if not precedent or x.lower() != precedent.group(1).lower()] or subs
    sub = random.choice(restants)
    rep = outil("REDDIT_CREATE_REDDIT_POST", {"subreddit": sub, "title": titre[:295], "kind": "self", "text": texte[:39000]})
    brut = json.dumps(rep)
    if '"success": false' in brut.replace("'", '"'):
        raise RuntimeError("reddit refusé : " + brut[:400])
    lien = re.search(r'https://www\.reddit\.com/r/[^"\\]+', brut)
    return ident(rep), (lien.group(0) if lien else f"https://www.reddit.com/r/{sub}/new/")


ADAPTATEURS = {"instagram": instagram, "facebook": facebook, "threads": threads, "pinterest": pinterest,
               "gbp": gbp, "youtube": youtube, "tiktok": tiktok, "x": x, "reddit": reddit}
REQUIS = {"facebook": "page_id", "pinterest": "board_id", "gbp": "location_name"}


def sans_compte(erreur):
    return re.search(r"no active connection|not connected|connection.*(not found|inactive|expired)|"
                     r"MANAGE_CONNECTIONS|no connected account", erreur, re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--essai", action="store_true")
    a = ap.parse_args()
    maintenant = dt.datetime.now(dt.timezone.utc)
    iso = maintenant.strftime("%Y-%m-%dT%H:%M:%S")
    # 1. trop vieux → expire, SAUF si le post attend encore l'approbation de Philippe :
    #    il reste en attente (page par journée) et sera replanifié s'il l'approuve (3 déc.).
    if not a.essai:
        vieilles = sb_select("social_publications", f"statut=eq.a_publier&prevu_le=lt.{(maintenant - dt.timedelta(hours=24)).isoformat()}"
                             "&select=id,post_id&limit=500") or []
        if vieilles:
            pids = ",".join(sorted({v["post_id"] for v in vieilles}))
            en_attente = {p["id"] for p in sb_select("social_posts", f"id=in.({pids})&statut=eq.a_approuver&select=id") or []}
            for v in vieilles:
                if v["post_id"] not in en_attente:
                    sb_update("social_publications", f"id=eq.{v['id']}", {"statut": "expire"})
    # 9 déc. 2026 : les publications des posts encore « à approuver » restent en
    # file (jamais expirées) et s'accumulent (~100 par réseau). Avec limit=60 sur
    # les plus vieilles, elles bouchaient la file : les posts approuvés n'étaient
    # jamais lus et finissaient « expire ». On ne garde que les posts prêts.
    dues = sb_select("social_publications", f"statut=eq.a_publier&prevu_le=lte.{iso}&order=prevu_le.asc&limit=2000"
                     "&select=id,post_id,plateforme,essais") or []
    if dues:
        ids = sorted({d["post_id"] for d in dues})
        prets = set()
        for i in range(0, len(ids), 150):
            prets |= {p["id"] for p in sb_select("social_posts", "statut=eq.pret&select=id&id=in.(" + ",".join(ids[i:i + 150]) + ")") or []}
        dues = [d for d in dues if d["post_id"] in prets][:60]
    if not dues:
        print("Rien à publier.")
        return nettoyer(a.essai)
    debut_jour = maintenant.replace(hour=5, minute=0, second=0)  # minuit à Montréal ≈ 5 h UTC
    faits = sb_select("social_publications", f"statut=eq.publie&publie_le=gte.{debut_jour.isoformat()}&select=plateforme")
    compte = {}
    for f in faits:
        compte[f["plateforme"]] = compte.get(f["plateforme"], 0) + 1
    posts = {p["id"]: p for p in sb_select("social_posts", "select=*&id=in.(" + ",".join({d["post_id"] for d in dues}) + ")")}
    absents = set()
    ce_passage = set()  # 4 déc. : au plus 1 publication par réseau par passage (jamais en paquet si GitHub est en retard)
    for d in dues:
        pl, post = d["plateforme"], posts.get(d["post_id"])
        if not post or post["statut"] != "pret" or not P.get(pl, {}).get("actif"):
            continue
        # 9 déc. 2026 : TikTok publié par le robot navigateur du Mac (navigateur.py), pas ici.
        if P[pl].get("via") == "mac":
            continue
        if pl in absents or (REQUIS.get(pl) and not P[pl].get(REQUIS[pl])):
            if not a.essai:
                sb_update("social_publications", f"id=eq.{d['id']}", {"statut": "sans_compte",
                          "erreur": f"{pl} non connecté (ou {REQUIS.get(pl, 'compte')} manquant dans config.json)"})
            continue
        if compte.get(pl, 0) >= P[pl]["max_jour"] or pl in ce_passage:
            continue
        ce_passage.add(pl)
        print(f"→ {pl:<9} {post['accroche'][:60]}")
        if a.essai:
            continue
        try:
            id_ext, url = ADAPTATEURS[pl](post, post["medias"], post["legendes"])
            sb_update("social_publications", f"id=eq.{d['id']}", {"statut": "publie", "id_externe": id_ext, "url": url,
                                                                  "publie_le": maintenant.isoformat(), "erreur": None})
            if not post.get("premiere_publication"):
                sb_update("social_posts", f"id=eq.{post['id']}", {"premiere_publication": maintenant.isoformat()})
                post["premiere_publication"] = maintenant.isoformat()
            compte[pl] = compte.get(pl, 0) + 1
            print(f"   publié ({id_ext})")
        except ValueError as e:   # le post ne convient pas à ce réseau (ex. archives sur Reddit)
            sb_update("social_publications", f"id=eq.{d['id']}", {"statut": "annule", "erreur": str(e)[:300]})
            print(f"   {pl} : {e}")
        except Exception as e:
            err = str(e)[:900]
            if sans_compte(err):
                absents.add(pl)
                sb_update("social_publications", f"id=eq.{d['id']}", {"statut": "sans_compte", "erreur": err})
                print(f"   {pl} pas connecté")
            else:
                essais = d["essais"] + 1
                sb_update("social_publications", f"id=eq.{d['id']}",
                          {"essais": essais, "erreur": err, "statut": "echec" if essais >= 3 else "a_publier"})
                print(f"   échec {essais}/3 : {err[:200]}")
    nettoyer(a.essai)


def nettoyer(essai):
    """Libère le stockage : médias des posts de plus de N jours dont plus rien n'attend."""
    limite = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=CONFIG["retention_medias_jours"])).isoformat()
    vieux = sb_select("social_posts", f"cree_le=lt.{limite}&statut=neq.a_approuver&medias->>chemin=not.is.null&select=id,medias&limit=50")
    for p in vieux:
        attente = sb_select("social_publications", f"post_id=eq.{p['id']}&statut=eq.a_publier&select=id&limit=1")
        if attente or essai:
            continue
        m = p["medias"]
        fichiers = [u.split("/object/public/social/")[1] for u in m.get("carre", [])[1:] + m.get("vertical", []) + [m.get("video", "")] if "/social/" in u]
        sb_supprimer(fichiers)
        sb_update("social_posts", f"id=eq.{p['id']}", {"medias": {"archive": True, "couverture": m.get("carre", [None])[0]}})


if __name__ == "__main__":
    main()
