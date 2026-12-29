"""Conversations gardées d'une session à l'autre : un fichier JSON par conversation.

Chaque fichier contient le fil envoyé à Claude (« fil ») et ce que la page a
affiché (« vue » : une liste d'événements, rejoués à la réouverture). Rien ne
quitte ce PC. VICTOR_CONVERSATIONS choisit le dossier ; « 0 » désactive
l'enregistrement : les conversations restent alors en mémoire.
"""
import json
import os
import re
import threading
import time
from pathlib import Path

DEFAUT = "~/.local/share/victor/conversations"
MAX_VUE = 600          # événements gardés par conversation
MAX_MEMOIRE = 40       # conversations gardées quand rien n'est écrit


def id_valide(v) -> str | None:
    """L'identifiant sert de nom de fichier : lettres, chiffres et tirets seulement."""
    return v if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", v) else None


def dossier_configure() -> Path | None:
    v = os.environ.get("VICTOR_CONVERSATIONS", "").strip() or DEFAUT
    return None if v.lower() in ("0", "false", "non", "off") else Path(v).expanduser()


def titre(texte: str) -> str:
    t = " ".join(texte.split())
    return t if len(t) <= 46 else t[:45].rstrip() + "…"


def noter(vue: list, evt: dict):
    """Ajoute à la vue un événement envoyé à la page, s'il fait partie de l'échange."""
    genre = evt.get("type")
    if genre == "assistant_text":
        if vue and vue[-1].get("type") == "assistant_text":
            vue[-1]["delta"] += evt["delta"]
        else:
            vue.append({"type": genre, "delta": evt["delta"]})
    elif genre in ("assistant_break", "assistant_done"):
        if vue and vue[-1].get("type") == "assistant_text":
            vue.append({"type": "assistant_break"})
    elif genre == "task_started":
        vue.append({"type": genre, "task": resume_tache(evt["task"])})
    elif genre == "user_final" and evt.get("suite") and vue and vue[-1].get("type") == genre:
        jointes = (vue[-1].get("pieces") or []) + (evt.get("pieces") or [])
        vue[-1] = {"type": genre, "text": evt["text"],          # la phrase reprise après une pause
                   **({"pieces": jointes} if jointes else {})}
    elif genre in ("user_final", "card", "report"):
        vue.append(evt)
    if len(vue) > MAX_VUE:
        del vue[:-MAX_VUE]


def resume_tache(t: dict) -> dict:
    return {**{k: t.get(k) for k in ("id", "title", "espace", "status", "started", "ended")},
            "output": (t.get("output") or "")[:8000]}


def actualiser(vue: list, taches: dict):
    """Reporte dans la vue l'état des tâches qu'elle croit encore en cours."""
    for evt in vue:
        if evt.get("type") != "task_started" or evt["task"].get("status") != "running":
            continue
        t = taches.get(evt["task"]["id"])
        if t is None:
            evt["task"].update(status="error", ended=evt["task"].get("started"),
                               output="Interrompue : le serveur a été arrêté.")
        elif t["status"] != "running":
            evt["task"] = resume_tache(t)


class Conversations:
    def __init__(self, dossier: Path | None):
        self.dossier = dossier
        self.memoire: dict[str, str] = {}
        self.supprimees: set[str] = set()     # une session encore ouverte dessus ne doit pas les recréer
        self.verrou = threading.RLock()       # la fin d'une tâche écrit depuis son propre fil

    def valide(self, id_) -> bool:
        return id_valide(id_) is not None

    def _chemin(self, id_: str) -> Path:
        return self.dossier / f"{id_}.json"

    def lire(self, id_) -> dict | None:
        if not id_valide(id_):
            return None
        with self.verrou:
            try:
                brut = self._chemin(id_).read_text(encoding="utf-8") if self.dossier else self.memoire[id_]
                c = json.loads(brut)
            except (OSError, ValueError, KeyError):
                return None
        if (not isinstance(c, dict) or not isinstance(c.get("fil"), list)
                or not isinstance(c.get("vue"), list)):
            return None
        return c

    def garder(self, id_, espace, fil: list, vue: list):
        if not id_valide(id_) or not vue:
            return
        premiere = next((e["text"] for e in vue if e.get("type") == "user_final"), "")
        joint = next((p["nom"] for e in vue for p in e.get("pieces") or [] if p.get("nom")), "")
        nom = titre(premiere or joint) if premiere or joint else ""
        with self.verrou:
            if id_ in self.supprimees:
                return
            ancien = self.lire(id_)
            if ancien and ancien["fil"] == fil and ancien["vue"] == vue:
                return                        # rien de neuf : l'ordre de la liste ne bouge pas
            c = {"id": id_, "titre": (ancien or {}).get("titre") or nom or "Sans titre", "espace": espace,
                 "maj": time.time(), "fil": fil, "vue": vue}
            # Première phrase reprise après une pause : le titre la suit.
            jadis = next((e["text"] for e in (ancien or {}).get("vue", []) if e.get("type") == "user_final"), "")
            reprise = jadis and premiere.startswith(jadis + " ") and c["titre"] == titre(jadis)
            if nom and (reprise or (ancien or {}).get("titre") == "Sans titre"):
                c["titre"] = nom
            try:
                self._ecrire(id_, json.dumps(c, ensure_ascii=False))
            except (OSError, TypeError, ValueError) as exc:
                print(f"  ⚠  conversation non enregistrée : {exc}", flush=True)

    def _ecrire(self, id_: str, brut: str):
        if not self.dossier:
            self.memoire.pop(id_, None)
            self.memoire[id_] = brut
            while len(self.memoire) > MAX_MEMOIRE:
                self.memoire.pop(next(iter(self.memoire)))
            return
        self.dossier.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self._chemin(id_).with_suffix(".tmp")
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write(brut)
        os.replace(tmp, self._chemin(id_))

    def finir_tache(self, id_, taches: dict):
        """Une tâche vient de se terminer, peut-être sans page ouverte pour le voir."""
        with self.verrou:
            c = self.lire(id_)
            if c:
                actualiser(c["vue"], taches)
                self.garder(id_, c.get("espace"), c["fil"], c["vue"])

    def lister(self) -> list[dict]:
        ids = [p.stem for p in self.dossier.glob("*.json")] if self.dossier else list(self.memoire)
        liste = [{k: c.get(k) for k in ("id", "titre", "espace", "maj")}
                 for c in map(self.lire, ids) if c]
        return sorted(liste, key=lambda c: c["maj"] or 0, reverse=True)

    def supprimer(self, id_) -> bool:
        if not id_valide(id_):
            return False
        with self.verrou:
            self.supprimees.add(id_)
            if not self.dossier:
                return self.memoire.pop(id_, None) is not None
            try:
                self._chemin(id_).unlink()
                return True
            except FileNotFoundError:
                return False
