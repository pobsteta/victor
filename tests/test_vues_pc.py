"""Vues Néméton fabriquées et servies depuis le PC : faux Rscript, ni R ni réseau."""
import asyncio
import json
import os
import sys

import pytest
from fastapi import HTTPException

import conversations as cv
import server as s
import vues

FAUX_R = '''#!{python}
import json, os, pathlib, re, sys, time
d = pathlib.Path({dossier!r})
fonction = re.search(r"nemetonmcp::(\\w+)", sys.argv[2]).group(1)
with open(d / "appels", "a") as f:
    f.write(fonction + " " + sys.argv[3] + "\\n")
if fonction == "vue_rasters":
    sortie = pathlib.Path(os.environ["NEMETON_MCP_VUES_DIR"])
    assert (sortie / "projets" / sys.argv[3] / "rasters.json").is_file()
with open(d / "pids", "a") as f:
    f.write(str(os.getpid()) + "\\n")
with open(d / "trace", "a") as f:
    f.write("debut\\n")
time.sleep(float((d / "lenteur").read_text()) if (d / "lenteur").exists() else 0.05)
with open(d / "trace", "a") as f:
    f.write("fin\\n")
rep = json.loads((d / "reponses.json").read_text())[fonction]
if rep == "panne":
    sys.exit("Erreur : there is no package called 'nemetonmcp'")
print(json.dumps(rep))
'''


class Banc:
    def __init__(self, tmp):
        self.tmp = tmp
        self.projet = tmp / "projets" / "p1"
        (self.projet / "data").mkdir(parents=True)
        (self.projet / "metadata.json").write_text('{"name": "Couchey"}')
        for n in ("indicators.parquet", "action_plan.json", "ugs.json", "parcels.gpkg"):
            (self.projet / "data" / n).write_text("x")
        sorties = tmp / "sorties"
        sorties.mkdir()
        for n in ("atlas.geojson", "contexte.geojson", "plan.geojson", "ugs.geojson", "fordead.png"):
            (sorties / n).write_text("{}")
        (sorties / "rasters.json").write_text('{"couches": [{"id": "fordead"}]}')
        f = lambda n: str(sorties / n)
        self.reponses = {
            "vue_atlas": {"ok": True, "fichier": f("atlas.geojson")},
            "contexte_carto": {"ok": True, "fichier": f("contexte.geojson")},
            "plan_actions": {"ok": True, "nom": "Forêt é", "fichier": f("plan.geojson")},
            "vue_rasters": {"ok": True, "fichiers": {"manifeste": f("rasters.json"), "ugs": f("ugs.geojson"),
                                                     "images": [f("fordead.png")]}},
        }
        self.sorties = sorties
        self.ecrire()

    def ecrire(self):
        (self.tmp / "reponses.json").write_text(json.dumps(self.reponses))

    def appels(self):
        f = self.tmp / "appels"
        return f.read_text().split("\n")[:-1] if f.exists() else []

    def toucher(self, chemin="data/indicators.parquet"):
        f = self.projet / chemin
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("y")
        os.utime(f, ns=(2 * 10**18, 2 * 10**18))


@pytest.fixture
def banc(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("faux Rscript à shebang")
    (tmp_path / "bin").mkdir()
    r = tmp_path / "bin" / "Rscript"
    r.write_text(FAUX_R.format(python=sys.executable, dossier=str(tmp_path)))
    r.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")
    pages = tmp_path / "pages"
    for d in ("atlas", "plan", "rasters", "moteur"):
        (pages / d).mkdir(parents=True)
    for d in ("atlas", "plan", "rasters"):
        (pages / d / "index.html").write_text(f"<title>Forêt {d}</title>", encoding="utf-8")
    for n in vues.MOTEUR:
        (pages / "moteur" / n).write_text("/* moteur */")
    monkeypatch.setattr(vues, "PAGES", pages)
    monkeypatch.setattr(vues, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(vues, "EN_COURS", {})
    monkeypatch.setattr(vues, "VERROUS", {}, raising=False)
    monkeypatch.setattr(s, "NEMETON", True)
    monkeypatch.setattr(s, "NEMETON_PROJETS", tmp_path / "projets")
    monkeypatch.setattr(s, "ESPACES", {"nemeton": {"path": str(tmp_path / "mon espace"), "desc": ""}})
    monkeypatch.setattr(s, "CONVERSATIONS", cv.Conversations(None))
    return Banc(tmp_path)


def vider(ses):
    return [ses.out.get_nowait() for _ in range(ses.out.qsize())]


def demander(*demandes, attendre=True):
    """Joue des appels à nemeton_vue ; rend (résultats, envois à la page, annonces)."""
    async def scenario():
        ses = s.Session(None)
        annonces = []
        ses.notify = annonces.append
        res = [await ses.run_tool("nemeton_vue", d) for d in demandes]
        while attendre and ses.bg:
            await asyncio.gather(*list(ses.bg))
        return res, vider(ses), annonces

    return asyncio.run(scenario())


def onglets(envois):
    return [e["url"] for e in envois if e["type"] == "open_tab"]


ATLAS = {"projet": "Couchey", "type": "atlas"}
URL = f"http://127.0.0.1:{s.PORT}/vues/p1/atlas/"


def test_fabrication_reprise_et_peremption(banc):
    (r,), envois, annonces = demander(ATLAS)
    assert r["ok"] and r["en_preparation"] and "url" not in r
    assert onglets(envois) == [URL] and "est prête" in annonces[0]
    assert banc.appels() == ["vue_atlas p1", "contexte_carto p1"]
    # Rien n'a changé : ouverte tout de suite, sans R.
    (r,), envois, annonces = demander(ATLAS)
    assert r["ouverte"] and onglets(envois) == [URL] and not annonces
    assert len(banc.appels()) == 2
    for chemin in ("data/indicators.parquet", "data/action_plan.json", "data/ugs.json",
                   "data/parcels.gpkg"):
        banc.toucher(chemin)
        assert not vues.a_jour("p1", "atlas", banc.projet)
        (r,), _, _ = demander(ATLAS)
        assert r["en_preparation"]
    assert len(banc.appels()) == 10


def test_un_raster_refait_perime_les_cartes_seulement(banc):
    demander(ATLAS, {"projet": "p1", "type": "cartes"})
    banc.toucher("cache/layers/fordead/a.tif")
    assert vues.a_jour("p1", "atlas", banc.projet)
    assert not vues.a_jour("p1", "cartes", banc.projet)


def test_deux_demandes_une_seule_fabrication(banc):
    res, envois, annonces = demander(ATLAS, ATLAS)
    assert all(r["en_preparation"] for r in res)
    assert banc.appels().count("vue_atlas p1") == 1
    assert onglets(envois) == [URL] and len(annonces) == 1

    async def deux_pages():
        a, b = vues.fabriquer("p1", "plan", banc.projet), vues.fabriquer("p1", "plan", banc.projet)
        assert a is b
        await a

    asyncio.run(deux_pages())
    assert banc.appels().count("plan_actions p1") == 1


def test_plan_et_cartes(banc):
    demander({"projet": "p1", "type": "plan"}, {"projet": "p1", "type": "cartes"})
    plan = json.loads((vues.dossier("p1", "plan") / "plan.json").read_text(encoding="utf-8"))
    assert plan["nom"] == "Forêt é"
    for chemin in ("rasters.json", "ugs.geojson", "rasters/fordead.png", "contexte.geojson"):
        assert vues.fichier("p1", "cartes", chemin), chemin


def test_sans_fond_de_carte_la_vue_s_ouvre(banc):
    banc.reponses["contexte_carto"] = {"ok": False, "code": "x"}
    banc.ecrire()
    _, envois, annonces = demander(ATLAS)
    assert onglets(envois) == [URL] and "sans le fond de carte" in annonces[0]
    assert "sans fond de carte" in servir("p1", "atlas").body.decode("utf-8")
    # Pas gardée comme à jour : la demande suivante retente.
    banc.reponses["contexte_carto"] = {"ok": True, "fichier": str(banc.sorties / "contexte.geojson")}
    banc.ecrire()
    (r,), _, annonces = demander(ATLAS)
    assert r["en_preparation"] and "sans le fond" not in annonces[0]
    (r,), _, _ = demander(ATLAS)
    assert r["ouverte"]


@pytest.mark.parametrize("fonction, reponse, dit", [
    ("vue_atlas", {"ok": False, "code": "sans_indicateurs"}, "pas encore de calcul"),
    ("vue_atlas", "panne", "nemetonmcp n'est pas installé"),
    ("vue_atlas", {"ok": False, "erreur": "disque plein"}, "disque plein"),
    ("vue_atlas", {"ok": True, "fichier": "/nulle/part"}, "pas écrit les fichiers"),
])
def test_erreurs_de_fabrication_dites(banc, fonction, reponse, dit):
    banc.reponses[fonction] = reponse
    banc.ecrire()
    _, envois, annonces = demander(ATLAS)
    assert not onglets(envois) and dit in annonces[0]
    assert not vues.dossier("p1", "atlas").exists()
    assert list((vues.CACHE / "p1").iterdir()) == []


def test_cartes_absentes(banc):
    (banc.sorties / "rasters.json").write_text('{"couches": []}')
    _, envois, annonces = demander({"projet": "p1", "type": "cartes"})
    assert not onglets(envois) and "soit leur rendu a échoué" in annonces[0]


def test_pages_ou_rscript_absents(banc, monkeypatch):
    monkeypatch.setattr(vues.shutil, "which", lambda _: None)
    _, _, annonces = demander(ATLAS)
    assert "Rscript" in annonces[0]
    monkeypatch.setattr(vues, "PAGES", banc.tmp / "absent")
    (r,), _, _ = demander(ATLAS)
    assert not r["ok"] and "VICTOR_VUES_NEMETON" in r["erreur"]


def test_nom_approche_ne_delegue_pas_la_vue(banc):
    (r,), _, _ = demander({"projet": "Couché", "type": "atlas"})
    assert not r["ok"] and "deleguer" not in r and "rappelle nemeton_vue" in r["consigne"]


def servir(projet, type_vue, chemin=""):
    class Requete:
        headers = {"host": "127.0.0.1:8788"}

    return s.vue_locale(projet, type_vue, Requete(), chemin)


def test_le_serveur_sert_la_page_en_utf8_et_dit_perimee(banc):
    demander(ATLAS)
    r = servir("p1", "atlas")
    texte = r.body.decode("utf-8")
    # Le bandeau a sa place sous la page : il ne couvre ni attribution ni bouton.
    assert "html{box-sizing:border-box;padding-bottom:26px}" in texte
    # Signal des fonds de carte (mission 405) : posé avant la page de nemetonmcp.
    assert '<meta name="nemeton-fonds-externes" content="oui">' in texte.split("Forêt atlas")[0]
    assert '<meta charset="utf-8">' in texte and "Forêt atlas" in texte and "lecture seule" in texte and "[hidden]{display:none" in texte
    assert "connect-src http://127.0.0.1:8788/vues/p1/atlas/;" in r.headers["content-security-policy"]
    assert servir("p1", "atlas", "atlas.geojson").media_type.startswith("application/geo+json")
    assert servir("p1", "atlas", "nemeton-view.js").path == (vues.PAGES / "moteur" / "nemeton-view.js").resolve()
    banc.toucher()
    assert "PÉRIMÉE" in servir("p1", "atlas").body.decode("utf-8")


@pytest.mark.parametrize("projet, type_vue, chemin", [
    ("p1", "atlas", "cle.json"), ("p1", "atlas", "../plan/plan.json"), ("p1", "atlas", "plan.json"),
    ("p1", "atlas", "/etc/passwd"), ("p1", "atlas", "rasters/fordead.png"), ("..", "atlas", "atlas.geojson"),
    ("p1", "..", "atlas.geojson"), ("p1", "selection", ""), ("p2", "atlas", ""),
    ("p1", "cartes", "rasters/../../atlas/atlas.geojson"), ("p1", "cartes", "rasters/lien.png"),
])
def test_chemins_interdits(banc, projet, type_vue, chemin):
    demander(ATLAS, {"projet": "p1", "type": "cartes"})
    secret = banc.tmp / "secret.png"
    secret.write_text("secret")
    (vues.dossier("p1", "cartes") / "rasters" / "lien.png").symlink_to(secret)
    with pytest.raises(HTTPException) as e:
        servir(projet, type_vue, chemin)
    assert e.value.status_code == 404


def test_lien_a_partager_absent_donne_la_commande(banc):
    (r,), envois, _ = demander({**ATLAS, "partage": True})
    carte = next(e for e in envois if e["type"] == "card")["content"]
    assert r["code"] == "lien_absent" and "deleguer" not in r
    assert f"cd '{banc.tmp / 'mon espace'}' && claude" in carte and "publie la vue Atlas de Couchey" in carte
    assert not onglets(envois) and not banc.appels()


def test_lien_a_partager_publie(banc):
    data = banc.tmp / "mon espace" / "data"
    data.mkdir(parents=True)
    url = "https://claude.ai/artifact/abc"
    (data / "vues.json").write_text(json.dumps({"p1": {"atlas": {"url": url, "maj": "2026-12-01"}}}))
    (r,), envois, _ = demander({**ATLAS, "partage": True})
    assert r["ok"] and onglets(envois) == [url], r


@pytest.mark.parametrize("prompt, oui", [
    ("publie la vue Atlas du projet Couchey", True), ("Republie l'atlas", True),
    ("résume le projet Couchey", False), ("liste les publications sur le chêne", False),
    ("résume la publication scientifique sur les cartes de dépérissement", False),
    ("donne la date de publication des cartes IGN", False),
    ("montre le plan, sans publier de vue", False),
    ("corrige le README puis publie la release avec la vue des tests", False),
    ("mets en ligne l'Atlas de Couchey", True), ("publie sur claude.ai la vue Atlas", True),
])
def test_une_tache_ne_publie_pas(banc, monkeypatch, prompt, oui):
    assert s.publication_demandee(prompt) is oui
    if oui:
        monkeypatch.setattr(s, "start_task", lambda *a, **k: pytest.fail("tâche lancée"))

        async def scenario():
            return await s.Session(None).run_tool("delegate_to_claude", {"prompt": prompt, "espace": "nemeton"})

        assert asyncio.run(scenario())["code"] == "publication_impossible"


def test_la_suggestion_d_une_tache_est_ecartee(banc, monkeypatch):
    monkeypatch.setitem(s.TASKS, "t", {"id": "t", "status": "done", "title": "x", "espace": "nemeton",
                                       "output": "Voulez-vous que je publie l'Atlas ?"})

    async def scenario():
        ses = s.Session(None)
        annonces = []
        ses.notify = annonces.append
        await ses.watch_task("t")
        return annonces

    assert "ne le répète pas et ne le propose pas" in asyncio.run(scenario())[0]


def test_aucun_env_lu_par_les_tests():
    assert os.environ["VICTOR_ENV_FILE"] == ""


def test_publier_reste_possible_hors_de_l_espace_nemeton(banc, monkeypatch):
    monkeypatch.setattr(s, "ESPACES", {"nemeton": {"path": "n"}, "dev": {"path": "d"}})
    lancees = []

    def fausse(titre, prompt, espace):
        lancees.append(espace)
        raise RuntimeError("stop")

    monkeypatch.setattr(s, "start_task", fausse)

    async def scenario():
        return await s.Session(None).run_tool(
            "delegate_to_claude", {"prompt": "publie la vue des tests", "espace": "dev"})

    asyncio.run(scenario())
    assert lancees == ["dev"]


def test_attente_dite_au_depart_et_rappelee_une_fois(banc, monkeypatch):
    monkeypatch.setattr(s, "RAPPEL_VUE", 0.05, raising=False)
    (banc.tmp / "lenteur").write_text("0.2")
    (r,), _, annonces = demander(ATLAS)
    assert "3 minutes" in r["attente"]
    assert len(annonces) == 2 and "toujours" in annonces[0] and "est prête" in annonces[1]


def test_un_verrou_par_projet(banc):
    demander(ATLAS, {"projet": "p1", "type": "plan"}, {"projet": "p1", "type": "cartes"})
    trace = (banc.tmp / "trace").read_text().split()
    assert trace == ["debut", "fin"] * (len(trace) // 2)


def test_le_redemarrage_arrete_r(banc, monkeypatch):
    (banc.tmp / "lenteur").write_text("30")
    monkeypatch.setattr(s.os, "execv", lambda *a: None)

    async def scenario():
        tache = vues.fabriquer("p1", "atlas", banc.projet)
        while not (banc.tmp / "pids").exists() or not (banc.tmp / "pids").read_text():
            await asyncio.sleep(0.01)
        s.restart_server()
        with pytest.raises(vues.Erreur):
            await asyncio.wait_for(tache, 5)

    asyncio.run(scenario())


def test_la_page_est_isolee_de_la_fenetre_qui_l_ouvre(banc):
    demander(ATLAS)
    assert servir("p1", "atlas").headers["cross-origin-opener-policy"] == "same-origin"


def test_nouvelle_version_de_nemetonmcp_perime_la_vue(tmp_path, monkeypatch):
    desc = tmp_path / "DESCRIPTION"
    desc.write_text("Package: nemetonmcp\nVersion: 1.0.0\n")
    monkeypatch.setattr(vues, "_description", lambda: desc)
    avant = vues.cle_sources(tmp_path, "atlas")
    desc.write_text("Package: nemetonmcp\nVersion: 1.1.0\n")
    assert vues.cle_sources(tmp_path, "atlas") != avant
