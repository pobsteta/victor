"""Règle de version AAAA.M.N de victor : vérifier, puis décider s'il faut publier.

    python .github/scripts/version.py verifier   # CI : échoue si la règle est rompue
    python .github/scripts/version.py publier    # après CI verte sur main
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

STABLE = re.compile(r"([1-9]\d{3})\.([1-9]|1[0-2])\.([1-9]\d*)")
DEV = re.compile(r"[1-9]\d{3}\.([1-9]|1[0-2])\.(0|[1-9]\d*)\.9000")


class Refus(Exception):
    pass


def lire_version(racine):
    texte = (racine / "pyproject.toml").read_text(encoding="utf-8")
    return re.search(r'^version\s*=\s*"([^"]+)"', texte, re.M).group(1)


def entree(journal):
    """(numéro, notes) de l'entrée en tête du journal des versions."""
    bloc = re.split(r"^## ", journal, flags=re.M)[1]
    titre, _, notes = bloc.partition("\n")
    return titre.split()[0], notes.strip()


def decider(version, tete, tags, head, release):
    """Rend rien, publier, release (tag posé ici, release manquante), deja ou tag-ailleurs.

    tags : {nom: commit} ; release : la release de cette version existe-t-elle ?
    """
    if DEV.fullmatch(version):
        return "rien"
    m = STABLE.fullmatch(version)
    if not m:
        raise Refus(f"version {version} : attendu AAAA.M.N ou AAAA.M.N.9000")
    if tete != version:
        raise Refus(f"le journal des versions commence par {tete}, pas par {version}")
    nom = f"v{version}"
    if tags.get(nom) == head:
        return "deja" if release else "release"

    cle = tuple(map(int, m.groups()))
    publiees = [tuple(map(int, t.groups())) for n in tags
                if n.startswith("v") and (t := STABLE.fullmatch(n[1:]))]
    if publiees and cle < max(publiees):
        raise Refus(f"{version} est antérieure au plus grand tag calendaire")
    if nom in tags:
        return "deja" if release else "tag-ailleurs"
    attendu = 1 + max((n for a, mo, n in publiees if (a, mo) == cle[:2]), default=0)
    if cle[2] != attendu:
        raise Refus(f"{version} n'est pas la suite : attendu {cle[0]}.{cle[1]}.{attendu}")
    return "publier"


def _sortie(*commande):
    return subprocess.run(commande, check=True, capture_output=True, text=True).stdout


def main(mode):
    racine = Path.cwd()
    version = lire_version(racine)
    tete, notes = entree((racine / "CHANGELOG.md").read_text(encoding="utf-8"))
    head = _sortie("git", "rev-parse", "HEAD").strip()
    # *objectname : le commit visé par un tag annoté (vide pour un tag léger).
    lignes = _sortie("git", "for-each-ref", "refs/tags",
                     "--format=%(refname:short) %(objectname) %(*objectname)")
    tags = {p[0]: p[-1] for p in map(str.split, lignes.splitlines())}
    nom = f"v{version}"
    release = False
    if mode == "publier" and nom in tags:
        # Une erreur de l'API fait échouer le job au lieu de passer pour « absente ».
        publiees = _sortie("gh", "api", "--paginate", "repos/{owner}/{repo}/releases",
                           "--jq", ".[].tag_name")
        release = nom in publiees.split()
    action = decider(version, tete, tags, head, release)
    print(f"version {version} : {action}")
    if mode != "publier":
        return
    if action == "tag-ailleurs":
        print(f"::warning::le tag {nom} est sur un autre commit et sa release manque")
    if action not in ("publier", "release"):
        return
    if action == "publier":
        # Le push échoue si le tag a été posé entre-temps : une seule publication.
        _sortie("git", "tag", nom, head)
        _sortie("git", "push", "origin", f"refs/tags/{nom}")
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8",
                                     dir=os.environ.get("RUNNER_TEMP")) as f:
        f.write(notes + "\n")
        f.flush()
        _sortie("gh", "release", "create", nom, "--verify-tag",
                "--title", nom, "--notes-file", f.name)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Refus as e:
        sys.exit(f"::error::{e}")
