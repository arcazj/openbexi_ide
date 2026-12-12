from hashlib import sha256
from importlib.resources import files
from itertools import combinations
import json

import pytest

from openbexi_timeline_resolver.planning import arrange, conflict
from openbexi_timeline_resolver.scenarios import fixture_rows, scenarios


# Original overlapping pairs and unresolved row indices after priority placement.
# Rows 1.4 and 7.2 retain material conflicts under the reconciled mixed-flag rule.
EXPECTED = {
    "1.1": (1, ["1"]),
    "1.2": (1, ["0"]),
    "1.3": (0, []),
    "1.4": (1, ["1"]),
    "1.5": (1, []),
    "1.6": (0, []),
    "1.7": (0, []),
    "2.1": (0, []),
    "2.2": (1, []),
    "2.3": (1, ["1"]),
    "2.4": (0, []),
    "3.1": (3, ["1"]),
    "3.2": (1, ["1"]),
    "3.3": (1, []),
    "4.1": (3, ["2"]),
    "4.2": (6, []),
    "4.3": (0, []),
    "5.1": (17, ["5", "6"]),
    "5.2": (36, ["4", "5", "7", "9"]),
    "6.1": (3, ["4"]),
    "7.1": (14, ["11", "18"]),
    "7.2": (16, ["14"]),
}


@pytest.mark.parametrize("name", EXPECTED)
def test_archived_scenario(name):
    rows = fixture_rows(scenarios()["scenario_" + name])
    overlaps, unresolved = EXPECTED[name]
    assert sum(bool(conflict(a, b)) for a, b in combinations(rows, 2)) == overlaps
    positions, problems = arrange([], rows)
    assert list(problems) == unresolved
    placed = []
    for r in rows:
        if r["id"] in positions:
            start, end = positions[r["id"]]
            assert r["earliest"] <= start <= r["latest"] and end <= r["latest_end"]
            assert end - start == r["duration"]
            placed.append(dict(r, start=start, end=end))
    assert all(not conflict(a, b) for a, b in combinations(placed, 2))


def test_vendor_material_and_fixture_coverage():
    package = files("openbexi_timeline_resolver")
    manifest = json.loads(package.joinpath("provenance.json").read_text())
    for directory, entries in (
        ("upstream", manifest["files"]),
        ("assets", manifest["three"]["files"]),
    ):
        for name, expected in entries.items():
            assert (
                sha256(
                    package.joinpath(directory, *name.split("/")).read_bytes()
                ).hexdigest()
                == expected
            )
    groups = scenarios()
    assert set(groups) == {"scenario_" + n for n in EXPECTED}
    assert sum(map(len, groups.values())) == 107


def test_partial_assignment_priority_half_open_and_overrun():
    a, b = fixture_rows(scenarios()["scenario_1.1"])
    start = a["requested"]
    a.update(id="first", type="CMD", resource=["rx-A", "rx-B"], exclusive=True)
    b.update(id="next", type="RNG", resource=["rx-C", "rx-B"], exclusive=False)
    assert conflict(a, b) == conflict(b, a) == ("exclusive_resource", "rx-B")
    assert conflict(a, dict(b, resource=["rx-B", "rx-C"])) == conflict(a, b)
    assert not conflict(a, dict(b, start=a["end"]))
    assert not conflict(a, dict(b, resource=["rx-C"], backup=["rx-B"]))
    b.update(latest=a["end"], latest_end=a["end"] + b["duration"])
    assert arrange([a], [b])[0][b["id"]][0] == a["end"]
    assert b["id"] in arrange([a], [dict(b, auto_adjust=False)])[1]
    assert arrange([a], [dict(b, latest=start)])[1][b["id"]]["resource"] == "rx-B"
