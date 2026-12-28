"""Outils communs du studio de contenu Crescendo : Supabase, Gemini, Composio.

Aucun secret dans ce dépôt (il est public) : tout vient de l'environnement.
  SUPABASE_URL, SUPABASE_SERVICE_KEY   base + stockage (schéma crescendo)
  GEMINI_API_KEY                       rédaction et voix (niveau gratuit seulement)
  YOUTUBE_API_KEY                      veille (quota gratuit 10 000 unités/jour)
  COMPOSIO_CLE                         publication sur les réseaux
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ICI = Path(__file__).resolve().parent
CONFIG = json.loads((ICI / "config.json").read_text())


def env(cle, defaut=None):
    v = os.environ.get(cle, defaut)
    if v is None:
        raise SystemExit(f"Variable manquante : {cle}")
    return v.strip().strip('"')


def http(url, donnees=None, entetes=None, methode=None, delai=120, brut=False):
    corps = None
    if donnees is not None:
        corps = donnees if isinstance(donnees, (bytes, bytearray)) else json.dumps(donnees).encode()
    req = urllib.request.Request(url, corps, entetes or {}, method=methode)
    with urllib.request.urlopen(req, timeout=delai) as r:
        b = r.read()
        return b if brut else (json.loads(b) if b.strip() else None)


# ---------- Supabase (PostgREST, schéma crescendo) ----------

def _sb_entetes(extra=None):
    cle = env("SUPABASE_SERVICE_KEY")
    h = {"apikey": cle, "Authorization": f"Bearer {cle}", "Content-Type": "application/json",
         "Accept-Profile": "crescendo", "Content-Profile": "crescendo"}
    h.update(extra or {})
    return h


def sb_select(table, requete=""):
    return http(f"{env('SUPABASE_URL')}/rest/v1/{table}?{requete.replace('+', '%2B')}", entetes=_sb_entetes())


def sb_insert(table, lignes, upsert=None):
    h = _sb_entetes({"Prefer": "return=representation" + (",resolution=merge-duplicates" if upsert else "")})
    q = f"?on_conflict={upsert}" if upsert else ""
    return http(f"{env('SUPABASE_URL')}/rest/v1/{table}{q}", lignes, h, "POST")


def sb_update(table, filtre, valeurs):
    h = _sb_entetes({"Prefer": "return=minimal"})
    return http(f"{env('SUPABASE_URL')}/rest/v1/{table}?{filtre.replace('+', '%2B')}", valeurs, h, "PATCH")


def sb_televerser(chemin_distant, fichier, type_mime):
    """Dépose un fichier dans le seau public « social » et rend son URL publique."""
    url = env("SUPABASE_URL")
    cle = env("SUPABASE_SERVICE_KEY")
    http(f"{url}/storage/v1/object/social/{chemin_distant}", Path(fichier).read_bytes(),
         {"apikey": cle, "Authorization": f"Bearer {cle}", "Content-Type": type_mime, "x-upsert": "true"}, "POST")
    return f"{url}/storage/v1/object/public/social/{chemin_distant}"


def sb_supprimer(chemins):
    url = env("SUPABASE_URL")
    cle = env("SUPABASE_SERVICE_KEY")
    if chemins:
        http(f"{url}/storage/v1/object/social", {"prefixes": chemins},
             {"apikey": cle, "Authorization": f"Bearer {cle}", "Content-Type": "application/json"}, "DELETE")


def vers_github(fichier, nom=None):
    """Fichier attaché à la release du mois (dépôt public) → URL directe. None si GH_TOKEN absent."""
    import datetime as dt
    import shutil
    import subprocess
    depot = os.environ.get("GITHUB_REPOSITORY")
    if not (depot and os.environ.get("GH_TOKEN")):
        return None
    tag = f"medias-{dt.date.today():%Y-%m}"
    if subprocess.run(["gh", "release", "view", tag, "-R", depot], capture_output=True).returncode:
        subprocess.run(["gh", "release", "create", tag, "-R", depot, "--title", f"Médias {tag[7:]}",
                        "--notes", "Médias publiés par le studio (hébergement gratuit)."], check=True)
    cible = Path(fichier)
    if nom and cible.name != nom:
        dest = cible.parent / nom
        shutil.copy2(str(cible), str(dest))
        cible = dest
    subprocess.run(["gh", "release", "upload", tag, str(cible), "-R", depot, "--clobber"], check=True)
    return f"https://github.com/{depot}/releases/download/{tag}/{cible.name}"


# ---------- Gemini (niveau gratuit : jamais de facturation) ----------

def gemini(prompt, schema=None, modeles=None, temperature=0.9):
    """Texte (ou JSON si schema). Ne doit JAMAIS bloquer la production (Philippe, 2 déc. 2026) :
    Google surcharge souvent un modèle à la fois (503 « high demand »), alors on essaie toute la
    chaîne de secours de config.json, puis on refait des tours en attendant, jusqu'à ~20 min."""
    cle = env("GEMINI_API_KEY")
    chaine = list(dict.fromkeys((modeles or []) + CONFIG["gemini"]["texte"] + CONFIG["gemini"].get("secours", [])))
    corps = {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"temperature": temperature}}
    if schema:
        corps["generationConfig"].update({"responseMimeType": "application/json", "responseSchema": schema})
    erreurs = []
    for tour in range(4):
        for modele in chaine:
            try:
                d = http(f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent",
                         corps, {"x-goog-api-key": cle, "content-type": "application/json"}, delai=240)
                texte = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
                if tour or modele != chaine[0]:
                    print(f"  gemini : réponse de {modele} (tour {tour + 1})")
                return json.loads(texte) if schema else texte
            except urllib.error.HTTPError as e:
                erreurs.append(f"{modele} {e.code}")
                if e.code == 400 and schema:  # modèle sans sortie JSON (ex. Gemma) : on passe
                    continue
            except (KeyError, IndexError, json.JSONDecodeError, TimeoutError, OSError, urllib.error.URLError) as e:
                erreurs.append(f"{modele} {type(e).__name__}")
        # Clé refusée (401/402/403 : crédit, facturation) : attendre ne sert à rien, on passe au secours.
        if all(e.split()[-1] in ("401", "402", "403") for e in erreurs[-len(chaine):]):
            break
        if tour < 3:
            print(f"  gemini : tous les modèles occupés (tour {tour + 1}), nouvel essai dans {2 * (tour + 1)} min")
            time.sleep(120 * (tour + 1))
    # Décision de Philippe (10 déc. 2026) : Gemini gratuit d'abord, Claude Haiku en secours
    # (fonction Supabase ia-secours, plafond dur 5 $ US/mois) seulement quand Gemini refuse.
    r = ia_secours(prompt, schema)
    if r is not None:
        return r
    raise RuntimeError(f"Gemini indisponible ({', '.join(erreurs[-12:])}) et secours Claude refusé")


def ia_secours(prompt, schema=None, source="studio", max_tokens=12000):
    """Claude Haiku par la fonction Supabase ia-secours ; None au plafond du mois ou en panne."""
    try:
        d = http(f"{env('SUPABASE_URL')}/functions/v1/ia-secours",
                 {"prompt": prompt, "json": bool(schema), "schema": schema, "source": source, "max_tokens": max_tokens},
                 {"Authorization": f"Bearer {env('SUPABASE_SERVICE_KEY')}", "content-type": "application/json"},
                 "POST", delai=240)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
        print(f"  secours Claude refusé : {e.read()[:160] if isinstance(e, urllib.error.HTTPError) else e}")
        return None
    print(f"  gemini indisponible : réponse du secours Claude ({d.get('usd', 0):.4f} $)")
    return d.get("json") if schema else d.get("texte")


def gemini_voix(texte, sortie_wav, voix=None, consigne=None):
    """Voix off. Interdite du 1er au 8 déc. 2026 ; Philippe l'a redemandée le 8 déc. (« voix la plus réaliste
    possible pour les publications », adaptée à chaque vidéo). Rien n'est publié sans son approbation."""
    import base64
    import wave
    cle = env("GEMINI_API_KEY")
    corps = {"contents": [{"parts": [{"text": (consigne or CONFIG["gemini"]["consigne_voix"]) + "\n\n" + texte}]}],
             "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                 "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voix or CONFIG["gemini"]["voix"]}}}}}
    for modele in CONFIG["gemini"]["tts"]:
        try:
            d = http(f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent",
                     corps, {"x-goog-api-key": cle, "content-type": "application/json"}, delai=300)
            pcm = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            with wave.open(str(sortie_wav), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
            return True
        except Exception as e:  # quota épuisé, modèle absent : on essaie le suivant
            print(f"  voix {modele} : {str(e)[:120]}")
    return False


# ---------- Composio (même compte que le connecteur de Claude) ----------

def composio(outil, arguments, outil_meta="COMPOSIO_MULTI_EXECUTE_TOOL", delai=600):
    """Exécute un outil Composio par le serveur MCP, sans session Claude."""
    if outil_meta == "COMPOSIO_MULTI_EXECUTE_TOOL":
        params = {"tools": [{"tool_slug": outil, "arguments": arguments}],
                  "thought": "Publication planifiée du studio de contenu Crescendo."}
    else:
        params = arguments
    corps = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": outil_meta, "arguments": params}}
    brut = http("https://connect.composio.dev/mcp", corps,
                {"x-consumer-api-key": env("COMPOSIO_CLE"), "Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream"}, "POST", delai, brut=True).decode()
    lignes = [l[5:] for l in brut.splitlines() if l.startswith("data:")]
    d = json.loads(lignes[-1] if lignes else brut)
    if "error" in d:
        raise RuntimeError(json.dumps(d["error"])[:500])
    texte = d["result"]["content"][0]["text"]
    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        return {"texte": texte}


def resultat_composio(rep):
    """Sort le résultat du premier outil d'un MULTI_EXECUTE, ou lève l'erreur."""
    data = rep.get("data", rep)
    res = (data.get("results") or [data])[0]
    erreur = res.get("error") or (res.get("response") or {}).get("error")
    if erreur or res.get("successful") is False:
        raise RuntimeError(json.dumps(erreur or res)[:600])
    return res.get("response", {}).get("data", res.get("response", res))


# ---------- Apprentissage (2 déc. 2026, demande de Philippe) ----------

def apprentissage(n=15):
    """Ce que Philippe a approuvé / refusé à la page d'approbation, et nos posts qui
    performent le mieux sur les réseaux : injecté dans les générateurs chaque nuit
    pour qu'ils apprennent son goût (ce qui est bon) et le public (ce qui marche)."""
    def lignes(rows):
        return "\n".join(f"- [{r.get('type')}/{r.get('format')}/{r.get('look')}] {r['accroche']}" for r in rows)
    try:
        ok = sb_select("social_posts", f"select=accroche,type,format,look&approuve_le=not.is.null&order=approuve_le.desc&limit={n}")
        non = sb_select("social_posts", f"select=accroche,type,format,look&statut=eq.refuse&order=cree_le.desc&limit={n}")
        pubs = sb_select("social_publications", "statut=eq.publie&stats=not.is.null&stats=neq.{}&select=post_id,stats&order=publie_le.desc&limit=400")
    except Exception as e:
        print(f"  apprentissage indisponible : {e}")
        return ""
    score = {}
    for p in pubs or []:
        s = p["stats"] or {}
        score[p["post_id"]] = score.get(p["post_id"], 0) + float(s.get("vues", 0)) + 20 * float(s.get("likes", 0)) \
            + 40 * float(s.get("commentaires", 0)) + 60 * float(s.get("partages", 0)) + 60 * float(s.get("sauvegardes", 0))
    top, flop = [], []
    if len(score) >= 6:
        tries = sorted(score, key=score.get, reverse=True)
        def charger(ids):
            return sb_select("social_posts", "select=accroche,type,format,look&id=in.(" + ",".join(ids) + ")") if ids else []
        top, flop = charger(tries[:6]), charger(tries[-4:])
    blocs = []
    if ok:
        blocs.append("POSTS THE OWNER APPROVED (his taste: do more like these):\n" + lignes(ok))
    if non:
        blocs.append("POSTS THE OWNER REJECTED (never publish these: avoid their angle, tone and format):\n" + lignes(non))
    if top:
        blocs.append("OUR POSTS THAT PERFORMED BEST ON THE NETWORKS (make variations):\n" + lignes(top))
    if flop:
        blocs.append("OUR POSTS THAT PERFORMED WORST (avoid):\n" + lignes(flop))
    # La formule de la revue hebdomadaire (revue.py) : des principes, jamais des posts à refaire.
    try:
        f = sb_select("social_lecons", "select=formule,bilan&order=semaine.desc&limit=1") or []
        if f and f[0].get("formule"):
            b = f[0].get("bilan") or {}
            blocs.append("OUR FORMULA, learned from weekly reviews of real results (apply the principles to NEW ideas; "
                         "never remake a past post):\n" + f[0]["formule"]
                         + ("\nTo test this week: " + "; ".join(b.get("a_tester", [])[:4]) if b.get("a_tester") else ""))
    except Exception as e:
        print(f"  formule indisponible : {e}")
    return "\n\n".join(blocs)


def courriel_philippe(sujet, corps):
    """Alerte sur l'iCloud de Philippe (il ne lit pas les boîtes @crescendoconsultation)."""
    import smtplib
    import ssl
    from email.message import EmailMessage
    b = json.loads(env("ALERTE_BOITE"))
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = sujet[:200], f"Crescendo <{b['adresse']}>", os.environ.get("ALERTE_VERS", "philleroux6@icloud.com")
    msg.set_content(corps)
    with smtplib.SMTP_SSL(b["hote"], 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(b["utilisateur"], b["motdepasse"])
        s.send_message(msg)
