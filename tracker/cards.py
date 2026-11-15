"""Référentiel des cartes `/cards` → `data/cards/catalog.json` (T32, ARCHITECTURE §11.3, M41).

`python -m tracker.cards [--out data/cards/catalog.json] [--offline DIR]`

- Appelle `GET CARDS_PATH` via `ApiClient` (politique M4/M5 de la collecte), jeton `CR_API_TOKEN`.
- Écrit le catalogue trié par `id`, avec les seuls champs utiles au site et à `analyze` :
  `id`, `name` (anglais, tel que l'API le donne), `rarity`, `elixirCost`, `maxLevel`,
  `maxEvolutionLevel`, `iconUrls` (`medium`, `evolutionMedium`, `heroMedium`). Un champ absent
  de l'API vaut `null` (forme constante d'une carte à l'autre).
- Le fichier n'est réécrit **que si son contenu change** (il sert de cache ; aucun horodatage).
- Les icônes ne sont **pas** copiées : le site affiche les URL de l'API (décision du director).
- Échec de l'API (5xx/429/timeout après retries, 403, coupe-circuit, réponse inexploitable) :
  le catalogue précédent est gardé, un `::warning::` est émis et le code de sortie vaut 0
  (le site se construit quand même). Jeton absent : `::error::` et code 1 (erreur de config).
- Le jeton n'apparaît dans aucune sortie : les messages ne portent que le code HTTP et le
  chemin, et sont de plus expurgés de la valeur du jeton.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from tracker import cli, config
from tracker.api import ApiClient, CircuitOpenError, ForbiddenError
from tracker.models import CallOutcome

ICON_KEYS = ("medium", "evolutionMedium", "heroMedium")
SCALAR_KEYS = ("name", "rarity", "elixirCost", "maxLevel", "maxEvolutionLevel")

_REDACTED = "<secret>"


class CatalogError(ValueError):
    """Réponse `/cards` inexploitable (aucune carte valide)."""


def _card_entry(item: Any) -> dict[str, Any] | None:
    """Champs retenus d'une entrée `items[]` ; `None` si l'id n'est pas un entier."""
    if not isinstance(item, dict):
        return None
    card_id = item.get("id")
    if not isinstance(card_id, int) or isinstance(card_id, bool):
        return None
    entry: dict[str, Any] = {"id": card_id}
    for key in SCALAR_KEYS:
        entry[key] = item.get(key)
    icons = item.get("iconUrls") if isinstance(item.get("iconUrls"), dict) else {}
    entry["iconUrls"] = {key: icons.get(key) for key in ICON_KEYS}
    return entry


def build_catalog(payload: Any) -> list[dict[str, Any]]:
    """Fonction pure : réponse `/cards` → liste triée par `id` (doublons : la première gagne).

    Seul `items` est lu (les `supportItems`, cartes de tour, sont hors v1). Lève `CatalogError`
    si aucune carte valide n'est trouvée, pour ne jamais écraser un catalogue par un vide.
    """
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise CatalogError("réponse /cards sans liste `items`")
    by_id: dict[int, dict[str, Any]] = {}
    for item in items:
        entry = _card_entry(item)
        if entry is not None and entry["id"] not in by_id:
            by_id[entry["id"]] = entry
    if not by_id:
        raise CatalogError("réponse /cards sans carte valide")
    return [by_id[card_id] for card_id in sorted(by_id)]


def render_catalog(cards: list[dict[str, Any]]) -> str:
    """Texte déterministe du fichier (clés triées, une carte par ligne, saut de ligne final)."""
    lines = [json.dumps(card, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for card in cards]
    return '{"items":[\n' + ",\n".join(lines) + "\n]}\n"


def write_if_changed(path: Path, text: str) -> bool:
    """Écrit `text` dans `path` seulement si le contenu diffère. Renvoie `True` si écrit."""
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return True


def _redact(message: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret:
            message = message.replace(secret, _REDACTED)
    return message


async def fetch_payload(api: ApiClient) -> Any:
    """Payload de `/cards`, ou lève `RuntimeError` avec un message sans secret."""
    result = await api.get_cards()
    if result.outcome != CallOutcome.OK:
        raise RuntimeError(result.error or f"/cards : {result.outcome}")
    return result.payload


def run(
    out: str | Path,
    *,
    token: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    sleep: Callable[[float], object] | None = None,
) -> int:
    """Met à jour le catalogue. Code 0 si à jour ou API en échec (catalogue gardé), 1 sans jeton."""
    out_path = Path(out)
    if token is None:
        try:
            token = config.get_api_token()
        except RuntimeError as exc:
            cli.gh_error(f"tracker.cards : {exc}")
            return 1
    secrets = [token]

    async def main() -> Any:
        async with ApiClient(token, transport=transport, sleep=sleep) as api:
            return await fetch_payload(api)

    try:
        cards = build_catalog(asyncio.run(main()))
    except (RuntimeError, ForbiddenError, CircuitOpenError, CatalogError, httpx.HTTPError) as exc:
        kept = "catalogue précédent gardé" if out_path.is_file() else "aucun catalogue existant"
        cli.gh_warning(_redact(f"tracker.cards : /cards en échec ({exc}) ; {kept}", secrets))
        return 0
    changed = write_if_changed(out_path, render_catalog(cards))
    state = "mis à jour" if changed else "inchangé"
    print(f"tracker.cards : {len(cards)} cartes, {out_path} {state}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = cli.base_parser("tracker.cards", "Référentiel des cartes /cards → data/cards/catalog.json.")
    parser.add_argument("--out", default=config.CARDS_CATALOG_FILE, help="fichier du catalogue")
    parser.add_argument("--offline", help="répertoire de fixtures (cards.json ; aucun appel réseau)")
    args = parser.parse_args(argv)
    if args.check:
        return cli.run_check(parser.prog)
    if args.offline:
        from tracker.fake_api import fixture_transport

        return run(args.out, token="offline", transport=fixture_transport(args.offline))
    return run(args.out)


if __name__ == "__main__":
    raise SystemExit(main())
