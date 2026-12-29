"""Reprise de la relecture : envoi pendant un dépôt, ménage à l'arrêt, erreurs 400, noms et droits."""
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

import pieces as pc
import server as s
from test_pieces import PNG, Flux, client, depot, jouer, poster  # noqa: F401

# Le bloc « écrire au lieu de parler » de la page, joué dans node avec une page factice.
BANC = r"""
const src = require("fs").readFileSync(process.argv[1], "utf8");
const bloc = src.slice(src.indexOf("/* écrire au lieu de parler */"), src.indexOf("/* ---------------------------------------------------------- pièces jointes */"));
const champ = { value: "" }, envois = [], ecoutes = {}, statusEl = { innerHTML: "" };
const $ = (id) => id === "saisie" ? champ : { addEventListener: (t, f) => ecoutes[id] = f };
const A = { id: "a", attente: [], enCours: 1 }, B = { id: "b", attente: [] };
let courante = A, finir;
const depots = new Promise((r) => finir = r);
const page = new Function("$", "conv", "depots", "send", "statusEl", "document", "ws", "start", "clearAudio", "peindreAttente",
  bloc + "; return { reprendre: typeof reprendreBrouillon === 'function' ? reprendreBrouillon : null };")(
  $, () => courante, depots, (m) => envois.push(m), statusEl, { addEventListener() {}, querySelector: () => null }, {}, async () => {}, () => {}, () => {});
const entree = () => ecoutes.ask({ preventDefault() {} });
(async () => {
  const cas = process.argv[2];
  champ.value = "question";
  const un = entree();
  if (champ.value !== "") throw new Error("champ pas vidé avant l'attente");
  if (cas === "double") { champ.value = "question"; entree(); champ.value = "suite"; }
  if (cas === "change") courante = B;
  A.attente.push({ id: "p" }); A.enCours = 0; finir();
  await un; await new Promise((r) => setTimeout(r, 10));
  if (cas === "double") {
    if (envois.length !== 1 || envois[0].pieces[0] !== "p") throw new Error("envois " + JSON.stringify(envois));
    if (champ.value !== "suite") throw new Error("texte tapé ensuite effacé");
  } else {
    if (envois.length) throw new Error("parti dans l'autre conversation");
    if (champ.value !== "" || !/non envoyé/.test(statusEl.innerHTML)) throw new Error("perte non dite");
    courante = A; page.reprendre(A);
    if (champ.value !== "question") throw new Error("texte perdu");
  }
})().catch((e) => { console.error(e.message); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
@pytest.mark.parametrize("cas", ["double", "change"])
def test_envoi_pendant_un_depot(cas):
    r = subprocess.run(["node", "-e", BANC, str(s.ROOT / "index.html"), cas], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_la_page_montre_le_depot_et_rend_le_brouillon():
    page = (s.ROOT / "index.html").read_text(encoding="utf-8")
    assert "Ajout en cours" in page and "c.enCours" in page and "reprendreBrouillon(c);" in page


@pytest.mark.skipif(os.name == "nt", reason="signaux POSIX")
def test_sigterm_efface_les_pieces_non_enregistrees(tmp_path):
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    env = {**os.environ, "VICTOR_PORT": str(port), "VICTOR_CONVERSATIONS": "0", "TMPDIR": str(tmp_path)}
    proc = subprocess.Popen([sys.executable, str(s.ROOT / "server.py")], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = f"http://127.0.0.1:{port}"
        req = urllib.request.Request(f"{base}/api/conversations/c1/pieces?nom=a.png", data=PNG,
                                     headers={"Origin": base, "X-Victor": "piece"})
        for _ in range(100):
            try:
                urllib.request.urlopen(req, timeout=2).close()
                break
            except OSError:
                time.sleep(0.1)
        assert list(tmp_path.glob("victor-pieces-*"))
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=20)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert not list(tmp_path.glob("victor-pieces-*"))


def test_redemarrage_par_les_reglages_efface_les_pieces(monkeypatch):
    depot_memoire = pc.Pieces(s.cv.Conversations(None))
    monkeypatch.setattr(s, "PIECES", depot_memoire)
    monkeypatch.setattr(s, "IS_WINDOWS", False)
    monkeypatch.setattr(s.vues, "arreter", lambda: None)
    monkeypatch.setattr(s.os, "execv", lambda *a: None)
    fiche = depot_memoire.ajouter("c1", "a.png", PNG)
    chemin = depot_memoire.chemin("c1", fiche)
    s.restart_server()
    assert not chemin.exists()


@pytest.mark.parametrize("texte,piece", [
    ("Your credit balance is too low to access the Anthropic API.", False),
    ("messages.0.content.1.image.source.base64: invalid base64 data", True),
    ("A maximum of 100 PDF pages may be provided.", True),
    ("Could not process image", True),
    ("prompt is too long: 250000 tokens > 200000 maximum", True),
])
def test_erreur_400_mise_sur_la_piece_seulement_si_elle_en_parle(client, monkeypatch, texte, piece):
    import anthropic
    refus = anthropic.BadRequestError.__new__(anthropic.BadRequestError, texte)
    p = poster(client).json()["id"]
    faux = Flux(refus)
    ses, emis = jouer(monkeypatch, faux, {"type": "text", "text": "x", "pieces": [p]})
    erreur = next(e["message"] for e in emis if e["type"] == "error")
    bloc = next(b for b in ses.history[0]["content"] if b["type"] == "piece")
    assert bool(bloc.get("illisible")) == piece and ("pièce" in erreur) == piece
    assert len(faux.appels) == (2 if piece else 1)


def test_nom_long_garde_son_extension(client, depot):
    f = poster(client, b"a;b", "x" * 120 + ".csv").json()
    assert len(f["nom"]) == 80 and f["nom"].endswith(".csv") and f["ext"] == "csv"


@pytest.mark.skipif(os.name == "nt", reason="droits POSIX")
def test_dossier_cree_par_une_piece_reserve_a_son_proprietaire(client, depot):
    ancien = os.umask(0o022)
    try:
        poster(client)
    finally:
        os.umask(ancien)
    assert depot.dossier.stat().st_mode & 0o077 == 0
    assert (depot.dossier / "c1").stat().st_mode & 0o077 == 0
