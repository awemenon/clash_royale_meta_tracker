"""M16 / D9 : archive jsonl.gz — T7."""

import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import TAG_A, TAG_B
from tracker import archive, config
from tracker.archive import ArchiveWriter, read_archive, release_tag_for


def _records(log_a, log_b, ranking):
    records = [
        {"kind": "meta", "run_id": 1, "started_at": "2026-11-13T06:17:04Z", "git_sha": "abc",
         "config_hash": config.config_hash(), "trigger": "manual"},
        {"kind": "ranking_page", "page": 1, "body": ranking},
    ]
    i = 0
    while len(records) < 1000:
        if i % 3 == 0:
            records.append({"kind": "battle", "observer": TAG_A, "body": log_a[i % len(log_a)]})
        elif i % 3 == 1:
            records.append({"kind": "battlelog", "tag": TAG_B, "status": 200, "body": log_b})
        else:
            records.append({"kind": "player", "tag": f"#P{i}", "status": 200, "entries": i,
                            "battle_ids": [i, -i, 2**63 - 1, -(2**63)],
                            "ignored_types": {"riverRacePvP": 2, "friendly": 1}, "note": "é ✓"})
        i += 1
    return records


def _write_all(path, records):
    with ArchiveWriter(path) as writer:
        for rec in records:
            fields = {k: v for k, v in rec.items() if k != "kind"}
            writer.write(rec["kind"], **fields)
    return writer


def test_roundtrip_1000_records(tmp_path, log_a, log_b, fixture):
    records = _records(log_a, log_b, fixture("ranking_page_1.json"))
    assert len(records) == 1000
    path = tmp_path / "run.jsonl.gz"
    writer = _write_all(path, records)
    assert writer.records_written == 1000
    assert list(read_archive(path)) == records


def test_bytes_written_equals_file_size(tmp_path, log_a, log_b, fixture):
    path = tmp_path / "run.jsonl.gz"
    writer = _write_all(path, _records(log_a, log_b, fixture("ranking_page_1.json")))
    assert writer.bytes_written == path.stat().st_size > 0


def test_file_is_plain_gzip_jsonl(tmp_path):
    path = tmp_path / "a.jsonl.gz"
    with ArchiveWriter(path) as w:
        w.write("player", tag=TAG_A, status=404, entries=0, battle_ids=[], ignored_types={})
        w.write("ranking_page", page=2, body={"items": []})
    lines = gzip.decompress(path.read_bytes()).decode("utf-8").splitlines()
    assert [json.loads(line)["kind"] for line in lines] == ["player", "ranking_page"]
    assert json.loads(lines[0]) == {"kind": "player", "tag": TAG_A, "status": 404, "entries": 0,
                                    "battle_ids": [], "ignored_types": {}}


def test_output_is_deterministic(tmp_path, log_a):
    paths = [tmp_path / "x" / "1.jsonl.gz", tmp_path / "y" / "2.jsonl.gz"]
    for p in paths:  # crée aussi les dossiers parents
        with ArchiveWriter(p) as w:
            w.write("battle", observer=TAG_A, body=log_a[0])
    assert paths[0].read_bytes() == paths[1].read_bytes()


def test_datetime_and_tuple_serialized(tmp_path):
    path = tmp_path / "m.jsonl.gz"
    started = datetime(2026, 11, 13, 7, 17, 4, tzinfo=timezone(timedelta(hours=1)))
    with ArchiveWriter(path) as w:
        w.write("meta", run_id=3, started_at=started, deck=(1, 2))
    (rec,) = read_archive(path)
    assert rec == {"kind": "meta", "run_id": 3, "started_at": "2026-11-13T06:17:04Z", "deck": [1, 2]}


def test_naive_datetime_or_unknown_value_rejected(tmp_path):
    with ArchiveWriter(tmp_path / "n.jsonl.gz") as w:
        with pytest.raises(ValueError):
            w.write("meta", started_at=datetime(2026, 11, 13))
        with pytest.raises(TypeError):
            w.write("meta", x=object())


def test_unknown_kind_rejected(tmp_path):
    with ArchiveWriter(tmp_path / "k.jsonl.gz") as w:
        with pytest.raises(ValueError):
            w.write("battels", body={})


def test_write_outside_context_fails(tmp_path):
    w = ArchiveWriter(tmp_path / "c.jsonl.gz")
    with pytest.raises(RuntimeError):
        w.write("meta", run_id=1)
    assert w.bytes_written == 0


def test_streaming_bytes_grow(tmp_path, log_b):
    path = tmp_path / "s.jsonl.gz"
    with ArchiveWriter(path) as w:
        for _ in range(200):
            w.write("battlelog", tag=TAG_B, status=200, body=log_b)
        during = w.bytes_written
    assert 0 < during <= w.bytes_written == path.stat().st_size


def test_empty_archive_reads_nothing(tmp_path):
    path = tmp_path / "e.jsonl.gz"
    with ArchiveWriter(path):
        pass
    assert list(read_archive(path)) == []


def test_read_rejects_record_without_kind(tmp_path):
    path = tmp_path / "bad.jsonl.gz"
    path.write_bytes(gzip.compress(b'{"kind":"meta"}\n{"x":1}\n'))
    it = read_archive(path)
    assert next(it) == {"kind": "meta"}
    with pytest.raises(ValueError):
        next(it)


def test_unsupported_format(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ARCHIVE_FORMAT", "parquet")
    with pytest.raises(NotImplementedError):
        ArchiveWriter(tmp_path / "p").__enter__()


def test_known_kinds():
    assert set(archive.KINDS) == {"meta", "ranking_page", "battle", "battlelog", "player"}


# ---------------------------------------------------------------------------
# D9 — release_tag_for
# ---------------------------------------------------------------------------


def test_release_tag_end_of_month():
    assert release_tag_for(datetime(2026, 11, 30, 23, 59, tzinfo=timezone.utc)) == "archive-2026-11"


def test_release_tag_uses_utc_date():
    # 2026-12-01T00:30 à UTC+1 = 2026-11-30T23:30Z → novembre.
    local = datetime(2026, 12, 1, 0, 30, tzinfo=timezone(timedelta(hours=1)))
    assert release_tag_for(local) == "archive-2026-11"
    assert release_tag_for(datetime(2027, 1, 1, tzinfo=timezone.utc)) == "archive-2027-01"


def test_release_tag_prefix_from_config(monkeypatch):
    monkeypatch.setattr(config, "ARCHIVE_RELEASE_PREFIX", "arch_")
    assert release_tag_for(datetime(2026, 3, 5, tzinfo=timezone.utc)) == "arch_2026-03"


def test_release_tag_rejects_naive():
    with pytest.raises(ValueError):
        release_tag_for(datetime(2026, 11, 30, 23, 59))
