"""Ce que server.py fournit à la page : panneau de droite et fils de conversation."""
import asyncio
import json
from types import SimpleNamespace

import pytest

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


@pytest.mark.parametrize("v,attendu", [("a1-b_2", "a1-b_2"), ("", None), ("../x", None), ("x" * 65, None), (3, None)])
def test_id_conversation(v, attendu):
    assert s.id_conversation(v) == attendu


def test_changer_de_conversation_garde_chaque_fil(monkeypatch):
    monkeypatch.setattr(s, "FILS", {})

    async def scenario():
        ses = s.Session(None, "un", "defaut")
        ses._add_user([{"type": "text", "text": "bonjour"}])
        await ses.changer_conversation("deux", "inconnu")
        assert ses.history == [] and ses.espace is None
        ses._add_user([{"type": "text", "text": "autre"}])
        await ses.changer_conversation("un", "defaut")
        assert ses.history[0]["content"][0]["text"] == "bonjour"
        assert s.Session(None, "deux").history[0]["content"][0]["text"] == "autre"

    asyncio.run(scenario())


def test_fils_bornes(monkeypatch):
    monkeypatch.setattr(s, "FILS", {})

    async def scenario():
        ses = s.Session(None)
        for i in range(s.MAX_FILS + 5):
            ses.conv, ses.history = f"c{i}", [{"role": "user", "content": []}]
            ses.garder_fil()

    asyncio.run(scenario())
    assert len(s.FILS) == s.MAX_FILS and "c0" not in s.FILS


def test_note_projet_seulement_en_tete_et_a_plusieurs_espaces(monkeypatch):
    async def scenario():
        ses = s.Session(None, "n", "defaut")
        assert ses.note_projet() == []
        monkeypatch.setattr(s, "ESPACES", {"defaut": {}, "dev": {}})
        assert "« defaut »" in ses.note_projet()[0]["text"]
        ses._add_user([{"type": "text", "text": "x"}])
        assert ses.note_projet() == []

    asyncio.run(scenario())
