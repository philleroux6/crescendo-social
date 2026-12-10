import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import reseaux
from gestes import Annuler


def test_noms_de_compte():
    assert reseaux.handle("https://www.tiktok.com/@halifax.roofing") == "halifax.roofing"
    assert reseaux.handle("https://www.tiktok.com/@abc/video/123") == "abc"
    assert reseaux.handle("https://www.instagram.com/plomberie_xyz/") == "plomberie_xyz"


def test_relance_meme_compte():
    assert reseaux.handle("https://www.tiktok.com/@abc#relance") == "abc"
    assert reseaux.handle("https://www.instagram.com/abc/#relance") == "abc"


def test_relance_attend_le_premier_dm():
    from gestes import Reporter
    vu = {}
    reseaux.gestes.sb_select = lambda t, q: vu.setdefault("q", q) and [{"statut": vu["statut"]}]
    g = {"plateforme": "tiktok", "cible": "https://www.tiktok.com/@abc#relance"}
    reseaux.relance_permise({"plateforme": "tiktok", "cible": "https://www.tiktok.com/@abc"})   # pas une relance
    for statut, attendu in (("fait", None), ("a_faire", Reporter), ("annule", Annuler)):
        vu.clear(); vu["statut"] = statut
        try:
            reseaux.relance_permise(g)
            assert attendu is None, statut
        except (Reporter, Annuler) as e:
            assert isinstance(e, attendu), statut
    assert "cible=eq.https%3A%2F%2Fwww.tiktok.com%2F%40abc" in vu["q"] and "relance" not in vu["q"]


def test_premier_message_sans_lien():
    assert reseaux.propre("  How do you handle missed calls?  ") == "How do you handle missed calls?"
    for mauvais in ["", None, "See getcrescendo.ca", "https://x.co hi", "call 450 300 5342", "www.site.com"]:
        try:
            reseaux.propre(mauvais)
            raise AssertionError(f"accepté : {mauvais!r}")
        except Annuler:
            pass


def test_entreprise_au_canada_seulement():
    assert reseaux.retenir({"nom": "Halifax Roofing", "handle": "halifax.roofing", "bio": ""})
    assert reseaux.retenir({"nom": "Plombier Pro", "handle": "pp", "bio": "Rive-Sud, RBQ 5678"})
    assert not reseaux.retenir({"nom": "Expert Plomberie Sénégal", "handle": "eps", "bio": "Dakar"})
    assert not reseaux.retenir({"nom": "Place à l'emploi Longueuil", "handle": "pel", "bio": ""})


def test_recherches_variees():
    r = reseaux.recherches(12)
    assert len(r) == 12 and len(set(r)) == 12 and {lg for _, lg in r} <= {"fr", "en"}


if __name__ == "__main__":   # sans pytest : python3 tests/test_reseaux.py
    for nom, f in list(globals().items()):
        if nom.startswith("test_"):
            f(); print("ok", nom)
