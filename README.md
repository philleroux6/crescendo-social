# Studio de contenu organique — Crescendo CRM

Un compte par réseau, en anglais, sans visage, pour les entreprises de services résidentiels.
Tout tourne seul sur GitHub Actions (dépôt public = minutes gratuites), sans session Claude.

```
04 h 10  produire.yml
  veille.py    YouTube (vues/jour × engagement, 14 derniers jours) + Reddit (top de la semaine)
  generer.py   Gemini (gratuit) écrit 4 concepts de formats différents, à partir de ce qui marche
               maintenant et de nos propres posts gagnants ; regles.py rejette ce qui viole une règle
  rendre.py    diapos 4:5 + 9:16 + vidéo verticale avec voix off (Charon), dépôt dans Supabase
               (seau public « social »), un créneau par concept : 7 h 30, 11 h 45, 16 h 30, 20 h
toutes les 15 min  publier.yml
  publier.py   Instagram (carrousel ou Reel), Facebook, TikTok, YouTube Shorts, X, Threads,
               Pinterest, fiche Google (1 par jour) via Composio
```

- **Tables** (schéma `crescendo`) : `social_veille`, `social_posts`, `social_publications`.
- **Réglages** : `config.json` (volume, heures, plafonds par réseau, identifiants de page/tableau/fiche).
- **Secrets du dépôt** : `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `GEMINI_API_KEY`, `YOUTUBE_API_KEY`, `COMPOSIO_CLE`.
- **Coût** : 0 $. Gemini niveau gratuit, YouTube ~1 500 unités sur 10 000 gratuites, Actions gratuites (dépôt public).
- **Règles** : jamais de faux témoignage, d'essai gratuit, de prix d'abonnement, de téléphone, de nom de personne ;
  LinkedIn désactivé (une page rendrait Phil administrateur visible).

En local : `. ./.env.local.sh` puis `python generer.py --essai` et `python rendre.py --local sortie`.

## Vidéos (30 nov. 2026)
- `generer_videos.py` : Gemini écrit les shorts (6/jour, `shorts_par_jour`) et une vidéo longue YouTube le lundi
  (`jour_video_longue`) scène par scène (voix, sous-titre, visuel). Chaque short finit par « Comment CALLS »
  (DM automatique Meta côté crescendoconsultation.ca).
- `video.py` : voix Gemini Charon → Whisper (minutage des mots) → Remotion (`video/`, vrais écrans du compte démo)
  → vidéo attachée à la release `medias-AAAA-MM` du dépôt (gratuit, pas de plafond de sortie), miniature sur Supabase.
- Réseaux par type : `config.json → par_type` (YouTube = vidéos seulement, 6 envois/jour au plus par l'API).
- Licence Remotion : gratuite pour une entreprise de 3 personnes ou moins.
- Garde-fou : `regles.py` rejette aussi tout pourcentage ou statistique (« 80 % of callers », « +40 % »).
