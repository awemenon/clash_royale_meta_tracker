"""T32 : référentiel `/cards` → `data/cards/catalog.json` (ARCHITECTURE §11.3), hors réseau."""

from __future__ import annotations

import json

import pytest

from tracker import cards, config
from tracker.fake_api import TIMEOUT, Reply, fixture_transport
from conftest import FIXTURES, load_fixture

TOKEN = "tok-SECRET-ab12cd34ef56"
EXPECTED_IDS = [26000000, 26000001, 26000021, 28000000]


def _no_sleep(_seconds: float) -> None:
    return None


def _run(out, script=None, token=TOKEN):
    transport = fixture_transport(FIXTURES, script)
    code = cards.run(out, token=token, transport=transport, sleep=_no_sleep)
    return code, transport


def _assert_no_token(capsys, caplog):
    captured = capsys.readouterr()
    for text in (captured.out, captured.err, caplog.text):
        assert TOKEN not in text
    return captured


# -- logique pure -----------------------------------------------------------


def test_build_catalog_sorted_with_fields():
    catalog = cards.build_catalog(load_fixture("cards.json"))
    assert [c["id"] for c in catalog] == EXPECTED_IDS  # trié, entrée invalide et tour exclues
    knight = catalog[0]
    assert knight == {
        "id": 26000000,
        "name": "Knight",
        "rarity": "common",
        "elixirCost": 3,
        "maxLevel": 14,
        "maxEvolutionLevel": 1,
        "iconUrls": {
            "medium": "https://api-assets.clashroyale.com/cards/300/fixture-knight.png",
            "evolutionMedium": "https://api-assets.clashroyale.com/cardevolutions/300/fixture-knight.png",
            "heroMedium": "https://api-assets.clashroyale.com/cardheroes/300/fixture-knight.png",
        },
    }
    fireball = catalog[-1]
    assert fireball["maxEvolutionLevel"] is None
    assert fireball["iconUrls"] == {"medium": fireball["iconUrls"]["medium"], "evolutionMedium": None,
                                    "heroMedium": None}


def test_build_catalog_ignores_unknown_fields_and_duplicates():
    payload = {"items": [{"id": 2, "name": "B", "extra": 1}, {"id": 1, "name": "A"}, {"id": 2, "name": "B2"}]}
    catalog = cards.build_catalog(payload)
    assert [(c["id"], c["name"]) for c in catalog] == [(1, "A"), (2, "B")]
    assert all("extra" not in c for c in catalog)


@pytest.mark.parametrize("payload", [None, {}, {"items": []}, {"items": [{"id": "x"}]}, {"items": {}}])
def test_build_catalog_rejects_empty(payload):
    with pytest.raises(cards.CatalogError):
        cards.build_catalog(payload)


def test_render_is_deterministic_and_valid_json():
    catalog = cards.build_catalog(load_fixture("cards.json"))
    text = cards.render_catalog(catalog)
    assert text == cards.render_catalog(list(catalog))
    assert json.loads(text) == {"items": catalog}
    assert text.endswith("\n")


# -- exécution sur le faux client ---------------------------------------------


def test_run_writes_catalog_then_keeps_it_unchanged(tmp_path, capsys, caplog):
    out = tmp_path / "data" / "cards" / "catalog.json"
    code, transport = _run(out)
    assert code == 0
    assert [c.path for c in transport.calls] == [config.CARDS_PATH]
    assert [c["id"] for c in json.loads(out.read_text())["items"]] == EXPECTED_IDS
    assert "mis à jour" in _assert_no_token(capsys, caplog).out

    mtime = out.stat().st_mtime_ns
    out.touch()  # repère : un fichier réécrit changerait de mtime
    marker = out.stat().st_mtime_ns
    assert marker >= mtime
    code, _ = _run(out)
    assert code == 0
    assert out.stat().st_mtime_ns == marker  # contenu identique → pas de réécriture
    assert "inchangé" in _assert_no_token(capsys, caplog).out


def test_run_rewrites_when_content_changes(tmp_path):
    out = tmp_path / "catalog.json"
    out.write_text('{"items":[]}\n', encoding="utf-8")
    assert _run(out)[0] == 0
    assert len(json.loads(out.read_text())["items"]) == len(EXPECTED_IDS)


def test_no_icon_copied(tmp_path):
    out = tmp_path / "cards" / "catalog.json"
    _run(out)
    files = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    assert files == ["cards/catalog.json"]


@pytest.mark.parametrize(
    "script",
    [
        [503] * config.RETRY_MAX_ATTEMPTS,
        [500, 502, TIMEOUT][: config.RETRY_MAX_ATTEMPTS] + [503] * config.RETRY_MAX_ATTEMPTS,
        [403],
        [Reply(200, body={"items": []})],
        [Reply(200, body={"reason": "unexpected"})],
    ],
    ids=["5xx", "5xx-timeout", "403", "vide", "forme"],
)
def test_api_failure_keeps_catalog_warns_exit_zero(tmp_path, capsys, caplog, script):
    out = tmp_path / "catalog.json"
    previous = '{"items":[\n{"id":1,"name":"Old"}\n]}\n'
    out.write_text(previous, encoding="utf-8")
    code, _ = _run(out, {"cards": script})
    assert code == 0
    assert out.read_text(encoding="utf-8") == previous
    captured = _assert_no_token(capsys, caplog)
    assert "::warning::" in captured.out
    assert "catalogue précédent gardé" in captured.out


def test_api_failure_without_previous_catalog(tmp_path, capsys, caplog):
    out = tmp_path / "catalog.json"
    code, _ = _run(out, {"cards": [503] * config.RETRY_MAX_ATTEMPTS})
    assert code == 0
    assert not out.exists()
    assert "::warning::" in _assert_no_token(capsys, caplog).out


def test_token_redacted_even_if_echoed(tmp_path, capsys, caplog, monkeypatch):
    """Défense en profondeur : un message qui contiendrait le jeton est expurgé."""

    async def leaky(_api):
        raise RuntimeError(f"échec avec {TOKEN}")

    monkeypatch.setattr(cards, "fetch_payload", leaky)
    assert cards.run(tmp_path / "c.json", token=TOKEN, transport=fixture_transport(FIXTURES)) == 0
    assert "<secret>" in _assert_no_token(capsys, caplog).out


def test_missing_token_is_config_error(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv(config.ENV_API_TOKEN, raising=False)
    assert cards.run(tmp_path / "c.json") == 1
    assert "::error::" in capsys.readouterr().out


def test_cli_offline_and_check(tmp_path, capsys):
    out = tmp_path / "catalog.json"
    assert cards.main(["--out", str(out), "--offline", str(FIXTURES)]) == 0
    assert [c["id"] for c in json.loads(out.read_text())["items"]] == EXPECTED_IDS
    assert cards.main(["--check"]) == 0
