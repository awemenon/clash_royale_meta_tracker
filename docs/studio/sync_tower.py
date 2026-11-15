"""Convertit les documents du studio (docs/studio/*.md) en JSON pour la tour.

Usage : python docs/studio/sync_tower.py <dossier_de_sortie>
Écrit overview.json, lots.json, decisions.json, roadmap.json, questions.json,
journal.json : un document par fichier, à pousser dans la collection
`project` de la base de l'artefact (ArtifactData, écriture avec if_version).
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPE = re.compile(r"(?<!\\)\|")


def cells(line: str) -> list[str]:
    parts = PIPE.split(line.strip().strip("|"))
    return [p.strip().replace("\\|", "|") for p in parts]


def table(lines: list[str], start: int) -> tuple[list[list[str]], int]:
    """Lit la table qui commence à `start` (ligne d'en-tête). Renvoie lignes et fin."""
    rows, i = [], start + 2
    while i < len(lines) and lines[i].lstrip().startswith("|"):
        rows.append(cells(lines[i]))
        i += 1
    return rows, i


def first_table(text: str, header_start: str) -> list[list[str]]:
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip().startswith(header_start):
            return table(lines, i)[0]
    return []


def section(text: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\s*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def status_kind(s: str) -> str:
    s = s.lower()
    if s.startswith("fait"):
        return "done"
    if "en cours" in s:
        return "doing"
    if "bloqu" in s or "attente" in s:
        return "blocked"
    return "todo"


def lot_key(lot_id: str) -> tuple[int, str]:
    m = re.match(r"L(\d+)(.*)", lot_id)
    return (int(m.group(1)), m.group(2)) if m else (9999, lot_id)


def build() -> dict[str, dict]:
    board = (HERE / "BOARD.md").read_text(encoding="utf-8")
    decisions = (HERE / "DECISIONS.md").read_text(encoding="utf-8")
    roadmap = (HERE / "ROADMAP.md").read_text(encoding="utf-8")
    questions = (HERE / "QUESTIONS.md").read_text(encoding="utf-8")
    journal = (HERE / "JOURNAL.md").read_text(encoding="utf-8")

    head = {}
    for m in re.finditer(r"^- \*\*(.+?) :\*\* (.+)$", board, re.M):
        head[m.group(1)] = m.group(2).strip()

    lots = []
    for r in first_table(board, "| Lot "):
        if len(r) < 5:
            continue
        lots.append({"id": r[0], "content": r[1], "agent": r[2], "status": r[3],
                     "kind": status_kind(r[3]), "result": r[4]})
    lots.sort(key=lambda x: lot_key(x["id"]))

    decs = []
    for r in first_table(decisions, "| ID "):
        if len(r) < 5:
            continue
        decs.append({"id": r[0], "date": r[1], "text": r[2], "why": r[3], "alt": r[4],
                     "superseded": r[2].startswith("~~")})
    decs.sort(key=lambda d: int(re.sub(r"\D", "", d["id"]) or 0))

    jalons = []
    for r in first_table(roadmap, "| Jalon "):
        if len(r) < 5:
            continue
        jalons.append({"name": r[0], "goal": r[1], "content": r[2], "exit": r[3],
                       "status": r[4], "kind": status_kind(r[4])})

    qs = []
    for m in re.finditer(r"^## (Q\d+) — (.+?)\n(.*?)(?=^## |\Z)", questions, re.S | re.M):
        body = m.group(3).strip()
        answer = re.findall(r"^Réponse : (.+)$", body, re.M)
        rest = "\n".join(ln for ln in body.splitlines() if not ln.startswith("Réponse :")).strip()
        qs.append({"id": m.group(1), "title": m.group(2).strip(), "body": rest,
                   "answer": " ".join(answer), "open": not answer})

    jr = []
    for r in first_table(journal, "| Date"):
        if len(r) >= 2:
            jr.append({"when": r[0], "text": r[1]})
    jr.reverse()

    nexts = [ln[2:].strip() for ln in section(board, "Prochaines étapes").splitlines()
             if ln.startswith(("- ", "1. ", "2. ", "3. ", "4. ", "5. ", "6. ", "7. ", "8. ", "9. "))]
    nexts = [re.sub(r"^\d+\.\s*", "", n) for n in nexts]
    waiting = section(board, "En attente de l'humain")

    counts = {
        "lots_total": len(lots),
        "lots_done": sum(lot["kind"] == "done" for lot in lots),
        "lots_doing": sum(lot["kind"] == "doing" for lot in lots),
        "lots_todo": sum(lot["kind"] in ("todo", "blocked") for lot in lots),
        "decisions": len(decs),
        "questions_open": sum(q["open"] for q in qs),
    }
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "overview": {"project": head.get("Projet", ""), "milestone": head.get("Jalon en cours", ""),
                     "phase": head.get("Phase", ""), "spec": head.get("Version de la spec (`docs/GDD.md`)", ""),
                     "run": head.get("Lancer", ""), "next": nexts, "waiting": waiting,
                     "counts": counts, "syncedAt": now},
        "lots": {"items": lots, "syncedAt": now},
        "decisions": {"items": decs, "syncedAt": now},
        "roadmap": {"items": jalons, "current": section(roadmap, "Jalon en cours"),
                    "reviews": section(roadmap, "Revues de jalon"), "syncedAt": now},
        "questions": {"items": qs, "syncedAt": now},
        "journal": {"items": jr, "syncedAt": now},
    }


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    out.mkdir(parents=True, exist_ok=True)
    for name, doc in build().items():
        (out / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        print(name, len(json.dumps(doc, ensure_ascii=False)), "octets")


if __name__ == "__main__":
    main()
