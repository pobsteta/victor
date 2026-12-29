"""Vues Néméton fabriquées et servies depuis le PC (atlas, plan, cartes).

nemetonmcp (R) écrit les données, on les copie dans ~/.cache/victor/vues, et
le serveur de VICTOR les sert en lecture seule avec les pages de nemetonmcp
(jamais recopiées dans ce dépôt).
"""
import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

PAGES = Path(os.path.expanduser(
    os.environ.get("VICTOR_VUES_NEMETON") or "~/dev/nemetonmcp/clients/claude/vues"))
CACHE = Path(os.path.expanduser(os.environ.get("VICTOR_VUES_CACHE") or "~/.cache/victor/vues"))
DELAI = 600  # secondes : au-delà, la fabrication est abandonnée

TYPES = {"atlas": "l'Atlas", "plan": "le Plan d'actions", "cartes": "les Cartes"}
DOSSIERS_PAGES = {"atlas": "atlas", "plan": "plan", "cartes": "rasters"}
DONNEES = {"atlas": ("atlas.geojson", "contexte.geojson"),
           "plan": ("plan.json", "plan.geojson", "contexte.geojson"),
           "cartes": ("rasters.json", "ugs.geojson", "contexte.geojson")}
MOTEUR = ("nemeton-view.js", "nemeton-view.css")
MIMES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".geojson": "application/geo+json; charset=utf-8",
         ".png": "image/png"}
_ID = re.compile(r"[A-Za-z0-9_-]+")
_IMAGE = re.compile(r"rasters/[A-Za-z0-9_-]+\.png")
# Ajouté au résultat : l'état des sources lu AVANT la fabrication.
CLE = "cle.json"

SANS_FOND = "sans_fond"  # témoin : vue servie, mais à refaire à la prochaine demande

EN_COURS: dict = {}  # (projet, type) -> asyncio.Task : une seule fabrication à la fois
# Les trois vues d'un projet écrivent le même contexte.geojson : une à la fois.
VERROUS: dict = {}  # projet -> asyncio.Lock
PROCS: set = set()  # processus R lancés ici


def _tuer(proc):
    try:
        if os.name != "nt":
            os.killpg(proc.pid, signal.SIGKILL)  # le groupe que nous avons lancé
        else:
            proc.kill()
    except ProcessLookupError:
        pass


def arreter():
    """Arrête les R en cours (arrêt ou redémarrage de VICTOR)."""
    for proc in list(PROCS):
        _tuer(proc)


class Erreur(Exception):
    """Raison dite à l'utilisateur, en une phrase."""


def _sortie_r() -> Path:
    return CACHE / ".r"


def _amorcer_cartes(projet: str):
    """nemetonmcp 2026.11.10 échoue au premier rendu des cartes d'un projet,
    faute d'un manifeste précédent : on lui en donne un vide."""
    f = _sortie_r() / "projets" / projet / "rasters.json"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('{"couches": []}', encoding="utf-8")


_DESCRIPTION: Path | None = None


def _description() -> Path | None:
    """Le DESCRIPTION de nemetonmcp : son chemin est demandé à R une seule fois."""
    global _DESCRIPTION
    rscript = shutil.which("Rscript")
    if _DESCRIPTION is None and rscript:
        try:
            chemin = subprocess.run(
                [rscript, "-e", 'cat(system.file("DESCRIPTION", package = "nemetonmcp"))'],
                capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
        _DESCRIPTION = Path(chemin) if chemin.endswith("DESCRIPTION") else None
    return _DESCRIPTION


def version_nemetonmcp() -> str:
    """Lue à chaque fois (une mise à jour la change sans redémarrer victor)."""
    try:
        d = _description()
        texte = d.read_text(encoding="utf-8") if d else ""
    except OSError:
        return ""
    m = re.search(r"^Version:\s*(\S+)", texte, re.M)
    return m.group(1) if m else ""


def cle_sources(projet_dir: Path, type_vue: str) -> list:
    """Dates des fichiers dont dépend la vue : calcul, plan, unités de gestion ;
    pour les cartes, aussi tous les rasters calculés (cache du projet)."""
    fichiers = [projet_dir / "data" / n for n in ("indicators.parquet", "action_plan.json", "ugs.json", "parcels.gpkg")]
    cle = []
    for f in fichiers:
        try:
            cle.append(f.stat().st_mtime_ns)
        except OSError:
            cle.append(0)
    if type_vue == "cartes":
        dates = []
        for racine, _, noms in os.walk(projet_dir / "cache"):
            for n in noms:
                try:
                    dates.append(os.stat(os.path.join(racine, n)).st_mtime_ns)
                except OSError:
                    pass
        cle += [max(dates, default=0), len(dates)]
    return cle + [version_nemetonmcp()]


def dossier(projet: str, type_vue: str) -> Path:
    return CACHE / projet / type_vue


def a_jour(projet: str, type_vue: str, projet_dir: Path) -> bool:
    """La vue gardée existe et rien n'a changé depuis sa fabrication."""
    try:
        cle = json.loads((dossier(projet, type_vue) / CLE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return cle == cle_sources(projet_dir, type_vue)


def sans_fond(projet: str, type_vue: str) -> bool:
    return (dossier(projet, type_vue) / SANS_FOND).exists()


def verifier_pages(type_vue: str):
    for f in [PAGES / DOSSIERS_PAGES[type_vue] / "index.html", *(PAGES / "moteur" / m for m in MOTEUR)]:
        if not f.is_file():
            raise Erreur(f"les pages des vues Néméton sont introuvables ({PAGES}) : "
                         "vérifiez le réglage VICTOR_VUES_NEMETON.")


def _raison(code: str, message: str) -> str:
    if "sans_indicateurs" in code:
        return "ce projet n'a pas encore de calcul : lancez d'abord le calcul des indicateurs."
    if "projet_introuvable" in code:
        return "Néméton ne trouve pas ce projet."
    if "projet_ancien" in code:
        return "ce projet date d'une ancienne version de Néméton, il faut le recréer."
    message = " ".join(re.sub(r"\x1b\[[0-9;]*m", "", message or "").split())[:200]
    return f"Néméton a refusé : {message or code or 'erreur inconnue'}."


async def _r(fonction: str, projet: str, *args: str) -> dict:
    """Appelle nemetonmcp::<fonction>(projet, …) ; rend son JSON."""
    rscript = shutil.which("Rscript")
    if not rscript:
        raise Erreur("R (la commande Rscript) n'est pas installé sur ce PC.")
    extra = "".join(f", {a}" for a in args)  # constantes du code, jamais une entrée
    proc = await asyncio.create_subprocess_exec(
        rscript, "-e", f"cat(nemetonmcp::{fonction}(commandArgs(TRUE)[1]{extra}))", projet,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        start_new_session=os.name != "nt",
        # R écrit chez VICTOR, jamais dans le cache de nemetonmcp.
        env={**os.environ, "NEMETON_MCP_VUES_DIR": str(_sortie_r())})
    PROCS.add(proc)
    try:
        sortie, erreur = await asyncio.wait_for(proc.communicate(), DELAI)
    except (asyncio.TimeoutError, asyncio.CancelledError) as exc:
        _tuer(proc)
        await proc.wait()
        if isinstance(exc, asyncio.CancelledError):
            raise
        raise Erreur("Néméton met trop de temps à répondre, j'ai abandonné.") from None
    finally:
        PROCS.discard(proc)
    texte = sortie.decode("utf-8", "replace")
    rep = None
    debut = texte.find("{")
    if debut >= 0:
        try:
            rep = json.JSONDecoder().raw_decode(texte, debut)[0]
        except ValueError:
            pass
    if proc.returncode != 0 or not isinstance(rep, dict):
        err = erreur.decode("utf-8", "replace")
        if "nemetonmcp" in err and re.search(r"there is no package|aucun package|pas de package", err):
            raise Erreur("le paquet R nemetonmcp n'est pas installé sur ce PC.")
        print(f"[vues] {fonction} {projet} : {err.strip()[-500:]}", flush=True)
        raise Erreur(f"la fabrication a échoué dans R ({fonction}).")
    if rep.get("ok") is False:
        raise Erreur(_raison(str(rep.get("code") or rep.get("classe") or ""), str(rep.get("erreur") or "")))
    return rep


def _copier(source, cible: Path):
    if not isinstance(source, str) or not os.path.isfile(source):
        raise Erreur("Néméton n'a pas écrit les fichiers attendus.")
    cible.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, cible)


async def _remplir(projet: str, type_vue: str, tmp: Path):
    if type_vue == "atlas":
        _copier((await _r("vue_atlas", projet)).get("fichier"), tmp / "atlas.geojson")
    elif type_vue == "plan":
        rep = await _r("plan_actions", projet)
        _copier(rep.get("fichier"), tmp / "plan.geojson")
        (tmp / "plan.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    else:
        _amorcer_cartes(projet)
        rep = await _r("vue_rasters", projet)
        fichiers = rep.get("fichiers") or {}
        _copier(fichiers.get("manifeste"), tmp / "rasters.json")
        manifeste = json.loads((tmp / "rasters.json").read_text(encoding="utf-8"))
        if not manifeste.get("couches"):
            raise Erreur("Néméton n'a rendu aucune carte pour ce projet : soit aucune n'est calculée "
                         "(suivi sanitaire, accessibilité, régénération), soit leur rendu a échoué.")
        if fichiers.get("ugs"):
            _copier(fichiers["ugs"], tmp / "ugs.geojson")
        images = fichiers.get("images") or []
        for image in [images] if isinstance(images, str) else images:
            _copier(image, tmp / "rasters" / os.path.basename(str(image)))
    try:  # fond de carte facultatif : la vue s'ouvre sans lui
        _copier((await _r("contexte_carto", projet)).get("fichier"), tmp / "contexte.geojson")
    except Erreur as exc:
        print(f"[vues] {projet} sans fond de carte : {exc}", flush=True)
        (tmp / SANS_FOND).touch()


async def _fabriquer(projet: str, type_vue: str, projet_dir: Path):
    async with VERROUS.setdefault(projet, asyncio.Lock()):
        await _construire(projet, type_vue, projet_dir)


async def _construire(projet: str, type_vue: str, projet_dir: Path):
    cle = await asyncio.to_thread(cle_sources, projet_dir, type_vue)
    parent = CACHE / projet
    parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{type_vue}-", dir=parent))
    try:
        await _remplir(projet, type_vue, tmp)
        (tmp / CLE).write_text(json.dumps(cle), encoding="utf-8")
        cible = dossier(projet, type_vue)
        shutil.rmtree(cible, ignore_errors=True)
        tmp.rename(cible)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def fabriquer(projet: str, type_vue: str, projet_dir: Path) -> asyncio.Task:
    """Lance la fabrication en tâche de fond, ou rend celle déjà en cours."""
    if not _ID.fullmatch(projet) or type_vue not in TYPES:
        raise Erreur("identifiant de projet ou type de vue refusé.")
    verifier_pages(type_vue)
    cle = (projet, type_vue)
    tache = EN_COURS.get(cle)
    if tache is None:
        tache = EN_COURS[cle] = asyncio.create_task(_fabriquer(projet, type_vue, projet_dir))
        tache.add_done_callback(lambda _: EN_COURS.pop(cle, None))
    return tache


def page(projet: str, type_vue: str, perimee: bool) -> str:
    """La page de nemetonmcp (un fragment) dans un vrai document UTF-8."""
    fragment = (PAGES / DOSSIERS_PAGES[type_vue] / "index.html").read_text(encoding="utf-8")
    avis = ("Vue PÉRIMÉE : le projet a changé. Redemandez-la à VICTOR." if perimee
            else "Vue du PC, en lecture seule")
    if sans_fond(projet, type_vue):
        avis += " · sans fond de carte (redemandez-la pour réessayer)"
    fond = "#8a1c1c" if perimee else "#222"
    return ('<!doctype html>\n<html lang="fr">\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            # claude.ai fournit ces deux règles aux pages publiées.
            # Vue du PC : les fonds de carte externes sont permis (nemetonmcp,
            # mission 405). Jamais posé sur claude.ai, qui bloque ces images.
            '<meta name="nemeton-fonds-externes" content="oui">\n'
            "<style>body{margin:0}[hidden]{display:none!important}</style>\n"
            # Le bandeau (bas de fenêtre) a sa bande réservée : sinon il couvre
            # l'attribution des fonds de carte.
            "<style>html{box-sizing:border-box;padding-bottom:26px}</style>\n"
            f"{fragment}\n"
            '<div role="status" style="position:fixed;left:50%;bottom:4px;transform:translateX(-50%);'
            f"z-index:10000;background:{fond};color:#fff;font:12px sans-serif;padding:3px 10px;"
            f'border-radius:10px;pointer-events:none;white-space:nowrap">{avis}</div>\n')


def fichier(projet: str, type_vue: str, chemin: str) -> tuple[Path, str] | None:
    """Fichier servi pour /vues/<projet>/<type>/<chemin>, ou None. Liste fermée."""
    if not _ID.fullmatch(projet) or type_vue not in TYPES:
        return None
    base = dossier(projet, type_vue)
    if not (base / CLE).is_file():
        return None
    if chemin in MOTEUR:
        racine = PAGES / "moteur"
    elif chemin in DONNEES[type_vue] or (type_vue == "cartes" and _IMAGE.fullmatch(chemin)):
        racine = base
    else:
        return None
    f = (racine / chemin).resolve()
    if not f.is_file() or not f.is_relative_to(racine.resolve()):
        return None
    return f, MIMES[f.suffix]
