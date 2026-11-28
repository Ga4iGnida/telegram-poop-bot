"""Волна E: ветка Яда под ДоТ-архетипы + обучение без лжи про AP."""
import sys
from pathlib import Path

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

from game_data.skills_tree import HERO_ASCENDANCIES, SKILL_TREE_NODES


def _all_nodes():
    yield from SKILL_TREE_NODES.values()
    for asc in HERO_ASCENDANCIES.values():
        yield from asc["nodes"]


def test_poison_no_decay_removed_everywhere():
    for node in _all_nodes():
        assert "poison_no_decay" not in node["stats"], node["id"]
        assert "не уменьшается" not in node["desc"], node["id"]
    js = (BOT_DIR / "static" / "game" / "js" / "profile_tree.js").read_text(encoding="utf-8")
    assert "poison_no_decay" not in js


def test_emerald_branch_has_dot_synergies():
    em = {nid: n for nid, n in SKILL_TREE_NODES.items() if n["branch"] == "emerald"}
    # Ожог / Молния / ДоТ-кап / Мороз на существующих ключах движка
    expected = {
        "em_9": "strip_bonus_dmg",
        "em_12": "armor_pen",
        "em_13": "debuff_dmg_pct",
        "em_14": "debuff_resist",
    }
    for nid, key in expected.items():
        assert key in em[nid]["stats"], (nid, key)
    assert em["em_13"]["tier"] == "notable"
    for n in em.values():
        assert n["icon"], n["id"]
        assert all(e in SKILL_TREE_NODES for e in n["edges"]), n["id"]


def test_liza_ulcer_replacement_node_is_engine_supported():
    nodes = HERO_ASCENDANCIES["liza_ulcer"]["nodes"]
    node = next(n for n in nodes if n["stats"].get("poison_start_tick"))
    assert node["desc"].startswith("КЛЮЧЕВОЙ")
    assert node["icon"]
    assert node["requires"], "узел должен остаться в графе восхождения"


def test_tutorial_has_four_dots_and_no_endless_ap():
    js = (BOT_DIR / "static" / "game" / "js" / "tutorial_hub.js").read_text(encoding="utf-8")
    for label in ("Яд:", "Ожог:", "Мороз:", "Молния:"):
        assert label in js, label
    assert "20-й волне" not in js
    assert "Бесконечный\n режим не платит" in js or "Бесконечный режим не платит" in js
    assert "+30% к статам" in js
