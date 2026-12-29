"""Conversations enregistrées : fichiers, vue rejouée, suppression."""
import os

import pytest

import conversations as cv


@pytest.fixture(params=["disque", "memoire"])
def depot(request, tmp_path):
    return cv.Conversations(tmp_path / "c" if request.param == "disque" else None)


@pytest.mark.parametrize("v,attendu", [("a1-b_2", "a1-b_2"), ("", None), ("../x", None), ("a.b", None),
                                       ("a\n", None), ("x" * 65, None), (3, None)])
def test_id_valide(v, attendu):
    assert cv.id_valide(v) == attendu


def test_aller_retour_et_suppression(depot):
    depot.garder("a", "dev", [{"role": "user", "content": []}], [{"type": "user_final", "text": "Salut"}])
    c = depot.lire("a")
    assert (c["titre"], c["espace"], c["vue"][0]["text"]) == ("Salut", "dev", "Salut")
    assert [x["id"] for x in depot.lister()] == ["a"]
    assert depot.supprimer("a") and not depot.supprimer("a")
    depot.garder("a", "dev", [], [{"type": "user_final", "text": "Salut"}])
    assert depot.lister() == [] and not depot.supprimer("../a")


def test_rouvrir_ne_change_pas_la_date(depot):
    vue = [{"type": "user_final", "text": "x"}]
    depot.garder("a", None, [], vue)
    maj = depot.lire("a")["maj"]
    depot.garder("a", None, [], vue)
    assert depot.lire("a")["maj"] == maj


def test_fichier_abime_ignore(tmp_path):
    (tmp_path / "x.json").write_text("{")
    (tmp_path / "y.json").write_text('{"fil": 3}')
    assert cv.Conversations(tmp_path).lister() == []


@pytest.mark.skipif(os.name == "nt", reason="droits POSIX")
def test_fichier_lisible_par_son_seul_proprietaire(tmp_path):
    d = cv.Conversations(tmp_path / "c")
    d.garder("a", None, [], [{"type": "user_final", "text": "x"}])
    assert (tmp_path / "c" / "a.json").stat().st_mode & 0o077 == 0


def test_memoire_bornee():
    d = cv.Conversations(None)
    for i in range(cv.MAX_MEMOIRE + 5):
        d.garder(f"c{i}", None, [], [{"type": "user_final", "text": "x"}])
    assert len(d.lister()) == cv.MAX_MEMOIRE


@pytest.mark.parametrize("v,ecrit", [("0", False), ("non", False), ("", True), ("~/x", True)])
def test_dossier_configure(monkeypatch, v, ecrit):
    monkeypatch.setenv("VICTOR_CONVERSATIONS", v)
    assert (cv.dossier_configure() is not None) == ecrit


def test_noter_regroupe_le_texte_et_ignore_le_reste():
    vue = []
    for e in ({"type": "state", "state": "x"}, {"type": "assistant_text", "delta": "Je "},
              {"type": "assistant_text", "delta": "viens."}, {"type": "assistant_break"},
              {"type": "assistant_done"}, {"type": "error", "message": "x"}):
        cv.noter(vue, e)
    assert vue == [{"type": "assistant_text", "delta": "Je viens."}, {"type": "assistant_break"}]


def test_actualiser_tache_perdue():
    vue = []
    cv.noter(vue, {"type": "task_started", "task": {"id": "a", "status": "running", "started": 5.0}})
    cv.actualiser(vue, {})
    assert vue[0]["task"]["status"] == "error"
