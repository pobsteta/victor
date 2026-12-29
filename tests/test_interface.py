"""Ce que server.py fournit à la page : panneau de droite et fils de conversation."""
import asyncio
import json
from types import SimpleNamespace

import pytest

import conversations as cv
import server as s


def test_branche_git(tmp_path):
    assert s.branche_git(str(tmp_path / "absent")) is None
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/mission/371\n")
    (tmp_path / "sous").mkdir()
    assert s.branche_git(str(tmp_path / "sous")) == "mission/371"
    (tmp_path / ".git" / "HEAD").write_text("0123456789abcdef\n")
    assert s.branche_git(str(tmp_path)) == "01234567"


def test_branche_git_worktree(tmp_path):
    vrai = tmp_path / "depot"
    vrai.mkdir()
    (vrai / "HEAD").write_text("ref: refs/heads/essai\n")
    arbre = tmp_path / "arbre"
    arbre.mkdir()
    (arbre / ".git").write_text(f"gitdir: {vrai}\n")
    assert s.branche_git(str(arbre)) == "essai"


def test_serveurs_mcp_ne_rend_que_des_noms(tmp_path):
    d = tmp_path / "projet"
    d.mkdir()
    (tmp_path / ".claude.json").write_text(json.dumps({
        "mcpServers": {"odoo": {"env": {"CLE": "secret"}}},
        "projects": {str(d): {"mcpServers": {"local": {}}}, "/autre": {"mcpServers": {"non": {}}}}}))
    (d / ".mcp.json").write_text(json.dumps({"mcpServers": {"nemetonmcp": {}}}))
    assert s.serveurs_mcp(str(d), maison=tmp_path) == ["local", "nemetonmcp", "odoo"]


@pytest.mark.parametrize("contenu", ["", "[]", '{"mcpServers": []}', '{"projects": 3}'])
def test_serveurs_mcp_fichier_abime(tmp_path, contenu):
    (tmp_path / ".claude.json").write_text(contenu)
    assert s.serveurs_mcp(str(tmp_path), maison=tmp_path) == []


def test_environnement():
    env = s.api_environnement()
    assert [e["nom"] for e in env["espaces"]] == ["defaut"]
    assert env["voix"] == "Gaspard" and "Claude Code" in env["outils"]
    assert "cle-factice" not in json.dumps(env)


def test_jetons():
    u = SimpleNamespace(input_tokens=100, output_tokens=20, cache_read_input_tokens=5000,
                        cache_creation_input_tokens=None)
    assert s.jetons(u) == {"fixe": 5000, "conversation": 120}


@pytest.fixture
def depot(tmp_path, monkeypatch):
    d = cv.Conversations(tmp_path / "conv")
    monkeypatch.setattr(s, "CONVERSATIONS", d)
    return d


def test_changer_de_conversation_garde_chaque_fil(depot):
    async def scenario():
        ses = s.Session(None, "un", "defaut")
        for conv, texte in (("deux", "bonjour"), ("un", "autre")):
            ses.emit({"type": "user_final", "text": texte})
            ses._add_user([{"type": "text", "text": texte}])
            await ses.changer_conversation(conv, "defaut")
        assert ses.history[0]["content"][0]["text"] == "bonjour"
        assert ses.vue[0] == {"type": "user_final", "text": "bonjour"}
        # après un redémarrage, tout est relu du disque
        assert s.Session(None, "deux").history[0]["content"][0]["text"] == "autre"

    asyncio.run(scenario())
    assert {c["titre"] for c in s.api_conversations()} == {"bonjour", "autre"}


def test_conversation_supprimee_reste_supprimee(depot):
    async def scenario():
        ses = s.Session(None, "un")
        ses.emit({"type": "user_final", "text": "x"})
        ses.garder_fil()
        assert s.api_supprimer_conversation("un") == {"ok": True}
        ses.garder_fil()

    asyncio.run(scenario())
    assert s.api_conversations() == []
    with pytest.raises(s.HTTPException):
        s.api_conversation("un")


def test_tache_finie_sans_page_ouverte(depot, monkeypatch):
    tache = {"id": "t1", "title": "T", "prompt": "privé", "espace": "defaut", "status": "running",
             "output": "", "started": 1.0, "ended": None}
    monkeypatch.setattr(s, "TASKS", {"t1": tache})

    async def scenario():
        ses = s.Session(None, "un")
        ses.emit({"type": "task_started", "task": tache})
        ses.garder_fil()

    asyncio.run(scenario())
    tache.update(status="done", output="fini", ended=2.0)
    depot.finir_tache(tache["conv"], s.TASKS)
    monkeypatch.setattr(s, "TASKS", {})
    vue = s.api_conversation("un")["vue"]
    assert vue[0]["task"]["output"] == "fini" and "prompt" not in vue[0]["task"]


def test_note_projet_seulement_en_tete_et_a_plusieurs_espaces(depot, monkeypatch):
    async def scenario():
        ses = s.Session(None, "n", "defaut")
        assert ses.note_projet() == []
        monkeypatch.setattr(s, "ESPACES", {"defaut": {}, "dev": {}})
        assert "« defaut »" in ses.note_projet()[0]["text"]
        ses._add_user([{"type": "text", "text": "x"}])
        assert ses.note_projet() == []

    asyncio.run(scenario())
