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
