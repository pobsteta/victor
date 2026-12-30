"""Règle de version AAAA.M.N : le script qui décide s'il faut publier."""
import importlib.util
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("version", RACINE / ".github/scripts/version.py")
version = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(version)


def decider(v, journal=None, tags=None, head="abc", release=False):
    return version.decider(v, v if journal is None else journal, tags or {}, head, release)


def test_developpement_ne_publie_rien():
    assert decider("2026.12.0.9000", journal="Non publié") == "rien"


def test_stable_a_publier():
    assert decider("2026.12.1") == "publier"


@pytest.mark.parametrize("v", ["2026.01.1", "2026.13.1", "2026.12.0", "2026.12.1.9001",
                               "2026.12.01", "1.0.0", "2026.12.1-9000"])
def test_format_refuse(v):
    with pytest.raises(version.Refus):
        decider(v)


def test_journal_en_retard():
    with pytest.raises(version.Refus, match="journal"):
        decider("2026.12.2", journal="2026.12.1", tags={"v2026.12.1": "x"})


@pytest.mark.parametrize("v,tags", [
    ("2026.12.3", {"v2026.12.1": "x"}),                      # numéro sauté
    ("2026.12.2", {"v2026.12.1": "x"}),                      # référence : la suite
    ("2026.11.1", {"v2026.12.1": "x"}),                      # mois antérieur
    ("2026.12.1", {"v2026.12.1": "x", "v2026.12.2": "y"}),   # numéro antérieur
    ("2027.1.2", {"v2026.12.4": "x"}),                       # nouveau mois, N=1 attendu
])
def test_suite(v, tags):
    if v == "2026.12.2":
        assert decider(v, tags=tags) == "publier"
    else:
        with pytest.raises(version.Refus):
            decider(v, tags=tags)


def test_nouveau_mois():
    assert decider("2027.1.1", tags={"v2026.12.4": "x", "v1.0": "y"}) == "publier"


def test_tag_sur_ce_commit():
    assert decider("2026.12.1", tags={"v2026.12.1": "abc"}) == "release"
    assert decider("2026.12.1", tags={"v2026.12.1": "abc"}, release=True) == "deja"


def test_relance_d_une_ancienne_version():
    tags = {"v2026.12.1": "abc", "v2026.12.2": "y"}
    assert decider("2026.12.1", tags=tags) == "release"


def test_tag_sur_un_autre_commit():
    tags = {"v2026.12.1": "autre"}
    assert decider("2026.12.1", tags=tags) == "tag-ailleurs"
    assert decider("2026.12.1", tags=tags, release=True) == "deja"


def test_notes_et_entree_en_tete():
    journal = "# Journal\n\n## 2026.12.2 — 2026-12-30\n\n- b\n\n## 2026.12.1\n\n- a\n"
    assert version.entree(journal) == ("2026.12.2", "- b")


def test_depot_coherent():
    """La version du dépôt, son journal et uv.lock disent la même chose."""
    v = version.lire_version(RACINE)
    tete, _ = version.entree((RACINE / "CHANGELOG.md").read_text(encoding="utf-8"))
    if not v.endswith(".9000"):
        assert tete == v
    assert f'name = "victor-local"\nversion = "{v}"' in (RACINE / "uv.lock").read_text(encoding="utf-8")


@pytest.mark.parametrize("v,tags,attendu", [
    ("2026.12.0.9000", "", []),
    ("2026.12.1", "", ["git tag", "git push", "gh release"]),
    ("2026.12.1", "v2026.12.1 abc \n", ["gh release"]),        # relance
    ("2026.12.1", "v2026.12.1 objet abc\n", ["gh release"]),   # tag annoté
    ("2026.12.1", "v2026.12.1 autre \n", []),
])
def test_commandes_de_publication(tmp_path, monkeypatch, v, tags, attendu):
    (tmp_path / "pyproject.toml").write_text(f'version = "{v}"\n')
    (tmp_path / "CHANGELOG.md").write_text(f"## {v}\n\n- notes\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    faites = []

    def faux(*c):
        if c[:2] == ("git", "rev-parse"):
            return "abc\n"
        if c[1] == "for-each-ref":
            return tags
        if c[:2] == ("gh", "api"):
            return ""
        if c[:2] == ("gh", "release"):
            assert Path(c[-1]).read_text(encoding="utf-8") == "- notes\n"
        faites.append(" ".join(c[:2]))
        return ""

    monkeypatch.setattr(version, "_sortie", faux)
    version.main("publier")
    assert faites == attendu
