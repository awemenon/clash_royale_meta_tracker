"""D19 / M8 : l'ordre des tags côté Python est l'ordre des octets ASCII, celui de `COLLATE "C"`.

La contrainte SQL `battles_tag_order check (tag_a < tag_b)` n'est sûre que si Postgres compare les
tags comme Python les trie dans `tracker.ids.battle_id`. Avec `COLLATE "C"`, Postgres compare les
octets (`memcmp`, puis la longueur) : c'est exactement `sorted()` sur des `str` ASCII. Ce test fige
la moitié Python de l'équivalence ; la migration doit déclarer `COLLATE "C"` (vérifié en bas).
"""

import random
import re
from pathlib import Path

from conftest import TAG_A, TAG_B, TAG_D
from tracker.ids import battle_id
from tracker.normalize import normalize_tag

MIGRATIONS = Path(__file__).resolve().parent.parent / "supabase" / "migrations"

# Alphabet des tags Clash Royale, plus des cas limites : chiffres contre lettres (ASCII : 0-9 < A-Z),
# préfixe commun de longueurs différentes, tags de 3 à 10 caractères après `#`.
TAG_ALPHABET = "0289PYLQGRJCUV"
EDGE_TAGS = [
    "#2", "#20", "#200", "#20RJ8YQ", "#20RQJ8PY", "#9CQ2U8LG", "#9CYV2L0G", "#8QVU2CGL",
    "#P0LYUQ8R", "#PPPPPPPP", "#00000000", "#VVVVVVVVV", "#Y9", "#YY", "#L0", "#C", "#CU",
]


def sample_tags(n: int = 500, seed: int = 19) -> list[str]:
    rng = random.Random(seed)
    tags = [
        "#" + "".join(rng.choice(TAG_ALPHABET) for _ in range(rng.randint(3, 10))) for _ in range(n)
    ]
    return tags + EDGE_TAGS


def test_python_order_equals_ascii_byte_order():
    tags = sample_tags()
    assert all(t.isascii() for t in tags)
    assert sorted(tags) == sorted(tags, key=lambda t: t.encode("ascii"))


def test_pairwise_less_than_equals_byte_comparison():
    tags = sample_tags(200)
    for x in tags:
        for y in tags:
            assert (x < y) == (x.encode("ascii") < y.encode("ascii"))


def test_digits_before_letters_and_prefix_before_longer():
    # Une collation linguistique peut s'écarter de ces deux règles ; "C" non.
    assert "#9CQ2U8LG" < "#P0LYUQ8R"
    assert "#20" < "#200" < "#20RJ8YQ"


def test_normalized_tags_are_ascii():
    for raw in (" #20rqj8py ", "9cyv2l0g", "#p0lyuq8r"):
        assert normalize_tag(raw).isascii()


def test_spec_example_orientation():
    """Exemple M9 du GDD v1.1 : `#20RJ8YQ` est `tag_a`, `#9CQ2U8LG` est `tag_b`."""
    assert sorted(("#9CQ2U8LG", "#20RJ8YQ")) == ["#20RJ8YQ", "#9CQ2U8LG"]
    assert TAG_A < TAG_D < TAG_B


def test_battle_id_orientation_follows_byte_order():
    from datetime import datetime, timezone

    t = datetime(2026, 11, 10, 18, 32, 45, tzinfo=timezone.utc)
    for x, y in [("#P0LYUQ8R", "#9CQ2U8LG"), ("#200", "#20")]:
        assert battle_id(t, "pathOfLegend", x, y) == battle_id(t, "pathOfLegend", *sorted((x, y), key=str.encode))


def test_migration_declares_c_collation_on_every_tag_column():
    """D19 : chaque colonne de tag joueur de la migration est en `COLLATE "C"`."""
    sql = "\n".join(p.read_text(encoding="utf-8") for p in sorted(MIGRATIONS.glob("*.sql")))
    columns = re.findall(r'^\s*(tag(?:_[ab])?)\s+text\b([^\n]*)$', sql, flags=re.MULTILINE)
    assert {name for name, _ in columns} == {"tag", "tag_a", "tag_b"}
    assert len(columns) == 4  # players.tag, player_rankings.tag, battles.tag_a, battles.tag_b
    for name, rest in columns:
        assert 'collate "C"' in rest, name
