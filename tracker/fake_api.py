"""Transport httpx simulé sur un répertoire de fixtures (T4). Aucun appel réseau.

`fixture_transport(dir, script=None)` renvoie un `FixtureTransport` (un `httpx.MockTransport`)
qui sert :
- le classement (`RANKING_PATH`) : `ranking_page_1.json` sans curseur, puis la page suivante
  pour le curseur `after` trouvé dans `paging.cursors.after` de la page précédente ;
- `BATTLELOG_PATH` : `battlelog_<TAG sans #>.json` ; tag sans fichier → 404 (`error_404.json`) ;
- `CARDS_PATH` : `cards.json` (T32) ; sans fichier → 404 ;
- tout autre chemin → 404.

`script` injecte des réponses avant le comportement normal, pour les tests :
- une séquence d'étapes, appliquée aux requêtes dans l'ordre d'arrivée, quel que soit le chemin ;
- ou un dict `{clé: séquence}` où la clé est `"ranking"`, `"cards"`, un tag (avec ou sans `#`) ou `"*"`
  (toute requête) ; la clé spécifique est consommée avant `"*"`.
Une étape est un code HTTP (`429`, `503`, `403`, `404`…), `TIMEOUT`, `NETWORK_ERROR`, ou une
`Reply` (code, en-têtes, corps). Une fois la séquence épuisée, les fixtures sont servies.

Le transport compte les requêtes (`calls`) et les requêtes en vol (`in_flight`,
`max_in_flight`) : chaque réponse rend la main à la boucle avant d'être servie.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx

from tracker import config

TIMEOUT = "timeout"
NETWORK_ERROR = "network"
RANKING_KEY = "ranking"
CARDS_KEY = "cards"
ANY_KEY = "*"

_RANKING_PAGE_GLOB = "ranking_page_*.json"
_BATTLELOG_FILE = "battlelog_{tag}.json"
_CARDS_FILE = "cards.json"
_ERROR_FILE = "error_{status}.json"
_DEFAULT_ERROR_BODY = {"reason": "simulated"}


@dataclass(frozen=True)
class Reply:
    """Réponse scriptée. Sans `body`, le corps vient de `error_<status>.json` s'il existe."""

    status: int
    headers: Mapping[str, str] = field(default_factory=dict)
    body: Any = None


def rate_limited(retry_after: float | None = None) -> Reply:
    """429, avec en-tête `Retry-After` si `retry_after` est donné."""
    headers = {} if retry_after is None else {"Retry-After": f"{retry_after:g}"}
    return Reply(429, headers)


Step = int | str | Reply


@dataclass(frozen=True)
class Call:
    method: str
    path: str  # chemin décodé, relatif à la base de l'API
    params: dict[str, str]


def _path_template_regex(template: str) -> re.Pattern[str]:
    parts = template.split("{tag}")
    return re.compile("^" + "(?P<tag>[^/]+)".join(re.escape(p) for p in parts) + "$")


class FixtureTransport(httpx.MockTransport):
    def __init__(
        self,
        fixtures_dir: str | Path,
        script: Sequence[Step] | Mapping[str, Sequence[Step]] | None = None,
    ) -> None:
        self.fixtures_dir = Path(fixtures_dir)
        self.calls: list[Call] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self._script: dict[str, deque[Step]] = {}
        if isinstance(script, Mapping):
            for key, steps in script.items():
                self._script[self._script_key(key)] = deque(steps)
        elif script is not None:
            self._script[ANY_KEY] = deque(script)
        self._battlelog_re = _path_template_regex(config.BATTLELOG_PATH)
        self._pages = self._load_ranking_pages()
        super().__init__(self._handle)

    # -- fixtures ----------------------------------------------------------

    def _load_json(self, name: str) -> Any | None:
        path = self.fixtures_dir / name
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _load_ranking_pages(self) -> dict[str | None, Any]:
        """Curseur `after` reçu → page à servir (`None` = première page)."""
        files = sorted(
            self.fixtures_dir.glob(_RANKING_PAGE_GLOB),
            key=lambda p: int(re.sub(r"\D", "", p.stem) or 0),
        )
        pages: dict[str | None, Any] = {}
        cursor: str | None = None
        for file in files:
            page = json.loads(file.read_text(encoding="utf-8"))
            pages[cursor] = page
            cursor = ((page.get("paging") or {}).get("cursors") or {}).get("after")
            if not cursor:
                break
        return pages

    @staticmethod
    def _script_key(key: str) -> str:
        if key in (ANY_KEY, RANKING_KEY, CARDS_KEY):
            return key
        return "".join(key.split()).upper().lstrip(config.TAG_PREFIX)

    # -- requêtes ----------------------------------------------------------

    def _relative_path(self, request: httpx.Request) -> str:
        path = unquote(request.url.raw_path.decode("ascii").split("?", 1)[0])
        for template_root in (config.RANKING_PATH, config.BATTLELOG_PATH.split("{tag}")[0], config.CARDS_PATH):
            index = path.find(template_root)
            if index >= 0:
                return path[index:]
        return path

    def _route(self, path: str) -> tuple[str | None, str | None]:
        """(clé de script, tag sans préfixe) pour un chemin relatif."""
        if path == config.RANKING_PATH:
            return RANKING_KEY, None
        if path == config.CARDS_PATH:
            return CARDS_KEY, None
        match = self._battlelog_re.match(path)
        if match:
            tag = self._script_key(match.group("tag"))
            return tag, tag
        return None, None

    def _next_step(self, key: str | None) -> Step | None:
        for candidate in (key, ANY_KEY):
            queue = self._script.get(candidate) if candidate else None
            if queue:
                return queue.popleft()
        return None

    def _reply(self, step: Step, request: httpx.Request) -> httpx.Response:
        if step == TIMEOUT:
            raise httpx.ReadTimeout("simulated timeout", request=request)
        if step == NETWORK_ERROR:
            raise httpx.ConnectError("simulated network error", request=request)
        reply = step if isinstance(step, Reply) else Reply(int(step))
        body = reply.body
        if body is None:
            body = self._load_json(_ERROR_FILE.format(status=reply.status)) or _DEFAULT_ERROR_BODY
        return httpx.Response(reply.status, headers=dict(reply.headers), json=body)

    def _serve(self, key: str | None, tag: str | None, request: httpx.Request) -> httpx.Response:
        if key == RANKING_KEY:
            after = request.url.params.get("after") or None
            page = self._pages.get(after)
            if page is not None:
                return httpx.Response(200, json=page)
        elif key == CARDS_KEY:
            cards = self._load_json(_CARDS_FILE)
            if cards is not None:
                return httpx.Response(200, json=cards)
        elif tag is not None:
            log = self._load_json(_BATTLELOG_FILE.format(tag=tag))
            if log is not None:
                return httpx.Response(200, json=log)
        return self._reply(404, request)

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        path = self._relative_path(request)
        self.calls.append(Call(request.method, path, dict(request.url.params)))
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(0)  # laisse les autres requêtes entrer en vol
            key, tag = self._route(path)
            step = self._next_step(key)
            if step is not None:
                return self._reply(step, request)
            return self._serve(key, tag, request)
        finally:
            self.in_flight -= 1


def fixture_transport(
    fixtures_dir: str | Path,
    script: Sequence[Step] | Mapping[str, Sequence[Step]] | None = None,
) -> FixtureTransport:
    """Transport simulé sur `fixtures_dir` (voir la docstring du module)."""
    return FixtureTransport(fixtures_dir, script)
