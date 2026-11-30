import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from regles import verifier

def post(**k):
    p = {"accroche": "HVAC owners: 3 quote mistakes", "lien": "https://crescendoconsultation.ca/ca/tools",
         "slides": [{"titre": "A", "texte": "b"}] * 4, "legendes": {"x": "ok"}}
    p.update(k); return p

def test_propre():
    assert verifier(post()) == []

def test_interdits():
    for mauvais in ["Start your free trial", "Our clients love it", "Call 450 300 5342", "Phil built this",
                    "Only $399/month", "500 contractors use Crescendo", "A real game-changer", "Naxos did it"]:
        assert verifier(post(legendes={"x": mauvais})), mauvais

def test_lien_externe():
    assert verifier(post(lien="https://example.com"))

if __name__ == "__main__":
    test_propre(); test_interdits(); test_lien_externe(); print("ok")


def test_statistique_inventee():
    p = {"type": "short", "accroche": "Missed calls", "scenes": [
        {"dit": "Eighty percent", "sous": "80% of callers hang up and call the next company.", "v": {"t": "accroche", "texte": "x"}}] * 6}
    assert any("statistique" in f for f in verifier(p))
    p2 = {"type": "short", "accroche": "x", "scenes": [{"dit": "x", "sous": "It increases booked jobs by 40%.", "v": {"t": "accroche", "texte": "x"}}] * 6}
    assert any("statistique" in f for f in verifier(p2))


def test_short_propre_et_scenes_lues():
    scenes = [{"dit": "Say you miss two calls a day.", "sous": "Say you miss 2 calls a day.", "v": {"t": "chiffre", "a": 2}}] * 7
    assert verifier({"type": "short", "accroche": "Plumbers: 2 missed calls", "scenes": scenes}) == []
    sale = scenes + [{"dit": "x", "sous": "Start your free trial", "v": {"t": "accroche", "texte": "x"}}]
    assert any("essai gratuit" in f for f in verifier({"type": "short", "accroche": "x", "scenes": sale}))


def test_prix_abonnement_mais_pas_les_exemples():
    assert any("prix" in f for f in verifier(post(legendes={"x": "Only $399/month"})))
    assert any("prix" in f for f in verifier(post(legendes={"x": "The subscription is $250 per month"})))
    assert not any("prix" in f for f in verifier(post(legendes={"x": "A plumber missing two calls loses $4,800 per month"})))
