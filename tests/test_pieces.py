"""Pièces jointes : dépôt, sécurité, historique envoyé à l'API, sans réseau."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import conversations as cv
import pieces as pc
import server as s

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
PDF = b"%PDF-1.7\n1 0 obj<</Type /Page>>endobj\n%%EOF"
ORIGINE = f"http://127.0.0.1:{s.PORT}"
PAGE = {"Origin": ORIGINE, "X-Victor": "piece"}


@pytest.fixture
def depot(tmp_path, monkeypatch):
    d = cv.Conversations(tmp_path / "conv")
    monkeypatch.setattr(s, "CONVERSATIONS", d)
    monkeypatch.setattr(s, "PIECES", pc.Pieces(d))
    return d


@pytest.fixture
def client(depot):
    return TestClient(s.app, base_url=ORIGINE)


def poster(client, contenu=PNG, nom="a.png", conv="c1", entetes=PAGE):
    return client.post(f"/api/conversations/{conv}/pieces", params={"nom": nom},
                       content=contenu, headers=entetes)


@pytest.mark.parametrize("contenu,nom,genre,mime", [
    (PNG, "x.txt", "image", "image/png"),
    (b"\xff\xd8\xff\xe0abc", "x", "image", "image/jpeg"),
    (b"GIF89a..", "x", "image", "image/gif"),
    (b"RIFF0000WEBPVP8 ", "x", "image", "image/webp"),
    (PDF, "x.png", "pdf", "application/pdf"),
    (b"<svg onload=alert(1)>", "x.png", "fichier", "application/octet-stream"),
    (b"<html>", "x.pdf", "fichier", "application/octet-stream"),
    (PDF + b"/Type /Page " * 101, "gros.pdf", "fichier", "application/octet-stream"),
])
def test_type_lu_dans_le_contenu(contenu, nom, genre, mime):
    assert pc.genre_de(contenu) == (genre, mime)


def test_depot_nom_du_serveur_et_droits(client, depot):
    r = poster(client, nom="../../etc/passwd\n.png")
    assert r.status_code == 200
    p = r.json()
    assert p["genre"] == "image" and "/" not in p["nom"] and "\n" not in p["nom"]
    fichiers = sorted((depot.dossier / "c1").iterdir())
    assert [f.name for f in fichiers] == [f"{p['id']}.json", f"{p['id']}.png"]
    assert all(f.stat().st_mode & 0o077 == 0 for f in fichiers)


@pytest.mark.parametrize("entetes", [
    {"X-Victor": "piece"},                                  # sans Origin
    {"Origin": ORIGINE},                                    # sans l'en-tête de la page
    {"Origin": "http://exemple.test", "X-Victor": "piece"},
    {"Origin": "null", "X-Victor": "piece"},
])
def test_depot_reserve_a_la_page(client, depot, entetes):
    assert poster(client, entetes=entetes).status_code == 403
    assert not (depot.dossier / "c1").exists()


def test_plafonds(client, monkeypatch):
    monkeypatch.setitem(pc.TAILLE_MAX, "image", 10)
    r = poster(client)
    assert r.status_code == 413 and "trop" in r.json()["detail"]
    assert poster(client, b"").status_code == 413
    monkeypatch.setattr(pc, "PAR_CONVERSATION", 1)
    assert poster(client, b"abc", "a.txt").status_code == 200
    assert poster(client, b"abc", "b.txt").status_code == 413


def test_lecture_images_seulement_et_pas_depuis_une_vue(client):
    image = poster(client).json()["id"]
    svg = poster(client, b"<svg/>", "a.svg").json()["id"]
    url = f"/api/conversations/c1/pieces/{image}"
    r = client.get(url, headers={"X-Victor": "piece"})
    assert r.content == PNG and r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert client.get(url).status_code == 403          # <img>, navigation, page d'une vue
    assert client.get(f"/api/conversations/c1/pieces/{svg}", headers={"X-Victor": "piece"}).status_code == 404
    assert client.get("/api/conversations/c1/pieces/..%2Fx", headers={"X-Victor": "piece"}).status_code == 404


def test_retirer_et_supprimer_la_conversation(client, depot):
    a = poster(client).json()["id"]
    poster(client)
    autre = poster(client, conv="c2").json()["id"]
    (depot.dossier / "c1" / "a-moi.txt").write_text("pas une pièce")
    assert client.delete(f"/api/conversations/c1/pieces/{a}", headers=PAGE).json() == {"ok": True}
    assert len(list((depot.dossier / "c1").iterdir())) == 3
    client.delete("/api/conversations/c1")
    assert [f.name for f in (depot.dossier / "c1").iterdir()] == ["a-moi.txt"]
    assert (depot.dossier / "c2" / f"{autre}.png").exists()
    assert poster(client).status_code == 413            # conversation supprimée


def test_piece_envoyee_retenue_par_l_historique_reste(client):
    p = poster(client).json()["id"]
    s.CONVERSATIONS.garder("c1", None, [{"role": "user", "content": [{"type": "piece", "id": p}]}],
                           [{"type": "user_final", "text": "", "pieces": [{"id": p}]}])
    assert client.delete(f"/api/conversations/c1/pieces/{p}", headers=PAGE).json() == {"ok": False}


class Flux:
    """Faux client Anthropic : note les messages reçus, répond « Vu. »."""

    def __init__(self, refus=None):
        self.appels, self.refus = [], refus
        self.messages = self

    def stream(self, **kw):
        self.appels.append(json.loads(json.dumps(kw["messages"])))
        if self.refus and len(self.appels) == 1:
            raise self.refus
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    @property
    def text_stream(self):
        async def g():
            yield "Vu."
        return g()

    async def get_final_message(self):
        u = SimpleNamespace(input_tokens=1, output_tokens=1, cache_read_input_tokens=0,
                            cache_creation_input_tokens=0)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="Vu.")], usage=u,
                               stop_reason="end_turn")


class Voix:
    def __init__(self, *a):
        pass

    async def say(self, d):
        pass

    flush_now = finish = abort = flush = lambda self: asyncio.sleep(0)


def jouer(monkeypatch, faux, *messages, conv="c1"):
    monkeypatch.setattr(s, "TTS", Voix)
    emis = []

    async def scenario():
        ses = s.Session(None, conv)
        ses.claude = faux
        ses.stt = Voix()
        for m in messages:
            if isinstance(m, str):                      # phrase dictée
                await ses.on_word(m)
                await ses.end_of_turn()
            else:
                await ses.on_control(m)
            if ses.turn:
                await ses.turn
        while not ses.out.empty():
            emis.append(ses.out.get_nowait())
        return ses

    return asyncio.run(scenario()), emis


@pytest.mark.parametrize("dicte", [False, True])
def test_la_piece_part_avec_le_message_tape_ou_dicte(client, depot, monkeypatch, dicte):
    p = poster(client, nom="ecran.png").json()["id"]
    faux = Flux()
    message = "regarde" if dicte else {"type": "text", "text": "regarde"}
    ses, emis = jouer(monkeypatch, faux, {"type": "pieces", "ids": [p]}, message)
    blocs = faux.appels[0][-1]["content"]
    image = next(b for b in blocs if b["type"] == "image")
    assert image["source"]["media_type"] == "image/png" and image["source"]["type"] == "base64"
    assert "donnée" in blocs[0]["text"] and "ecran.png" in blocs[0]["text"]
    final = next(e for e in emis if e["type"] == "user_final")
    assert final["pieces"][0]["id"] == p and ses.attente == []
    garde = (depot.dossier / "c1.json").read_text()
    assert "base64" not in garde and p in garde


def test_piece_seule_pdf_et_titre(client, monkeypatch):
    p = poster(client, PDF, "plan.pdf").json()["id"]
    faux = Flux()
    jouer(monkeypatch, faux, {"type": "text", "text": "", "pieces": [p]})
    assert [b["type"] for b in faux.appels[0][-1]["content"]] == ["text", "document"]
    assert s.CONVERSATIONS.lire("c1")["titre"] == "plan.pdf"


def test_autre_fichier_donne_son_chemin_et_la_consigne(client, depot, monkeypatch):
    p = poster(client, b"a;b", "t.csv").json()["id"]
    faux = Flux()
    jouer(monkeypatch, faux, {"type": "text", "text": "lis", "pieces": [p]})
    chemin = str(depot.dossier / "c1" / f"{p}.csv")
    assert chemin in faux.appels[0][-1]["content"][0]["text"]
    vus = []
    monkeypatch.setattr(s, "start_task", lambda t, prompt, *a, **k: vus.append(prompt) or
                        {"id": "x", "status": "running", "espace": "defaut"})
    monkeypatch.setattr(s.Session, "watch_task", lambda self, i: asyncio.sleep(0))

    async def deleguer():
        await s.Session(None, "c1").run_tool("delegate_to_claude", {"title": "t", "prompt": f"Lis {chemin}"})

    asyncio.run(deleguer())
    assert "sans les modifier" in vus[0]


def test_piece_d_une_autre_conversation_ou_inconnue_ignoree(client, monkeypatch):
    p = poster(client, conv="c2").json()["id"]
    faux = Flux()
    ses, _ = jouer(monkeypatch, faux, {"type": "text", "text": "x", "pieces": [p, "../y", 3]})
    assert [b["type"] for b in ses.history[0]["content"]] == ["text"]


def test_les_anciennes_pieces_deviennent_une_ligne(client, monkeypatch):
    p = poster(client, nom="vieux.png").json()["id"]
    faux = Flux()
    suite = [{"type": "text", "text": f"m{i}"} for i in range(pc.MESSAGES_GARDES)]
    jouer(monkeypatch, faux, {"type": "text", "text": "x", "pieces": [p]}, *suite)
    assert any(b["type"] == "image" for b in faux.appels[-2][0]["content"])
    assert faux.appels[-1][0]["content"][0] == {"type": "text", "text": "pièce jointe : vieux.png"}


def test_modele_qui_ne_sait_pas_lire(client, monkeypatch):
    import anthropic
    refus = anthropic.BadRequestError.__new__(anthropic.BadRequestError, "Could not process image")
    p = poster(client).json()["id"]
    faux = Flux(refus)
    ses, emis = jouer(monkeypatch, faux, {"type": "text", "text": "x", "pieces": [p]})
    assert any(e["type"] == "error" and "pièce" in e["message"] for e in emis)
    assert len(faux.appels) == 2 and not any(b["type"] == "image" for b in faux.appels[1][0]["content"])


def test_trim_sanitize_repair_avec_des_pieces():
    ses = s.Session(None, None)
    bloc = {"type": "piece", "id": "a", "nom": "a", "genre": "image", "mime": "image/png"}
    ses.history = ([{"role": "assistant", "content": [{"type": "text", "text": "."}]}]
                   + [{"role": "user", "content": [bloc]},
                      {"role": "assistant", "content": [{"type": "text", "text": "."}]}] * 20)
    ses._trim()
    assert ses.history[0]["content"] == [bloc]
    ses.history = [{"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "x", "input": {}}]},
                   {"role": "user", "content": [bloc]}]
    ses._sanitize()
    assert [b["type"] for b in ses.history[1]["content"]] == ["tool_result", "piece"]


def test_echap_separe_deux_demandes(monkeypatch):
    monkeypatch.setattr(s.Session, "start_turn", lambda self: None)
    monkeypatch.setattr(s, "CONVERSATIONS", cv.Conversations(None))
    ses, emis = jouer(monkeypatch, Flux(), "un", {"type": "interrupt"}, "deux")
    assert [e["text"] for e in ses.vue if e["type"] == "user_final"] == ["un", "deux"]


def test_la_page():
    page = (s.ROOT / "index.html").read_text(encoding="utf-8")
    for attendu in ('id="trombone"', 'id="fichiers"', 'id="attente"', '"paste"', '"drop"',
                    '"X-Victor"', 'micCoupe ? "<b>Micro coupé</b>"'):
        assert attendu in page
