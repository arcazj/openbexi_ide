"""Executable language contracts and lossless, versioned source for 2.4.4."""

import subprocess

import pytest

from openbexi_portal import storage
from openbexi_portal.exercises import EXERCISES
from openbexi_portal.language import executable_source, precompile, validate_source
from openbexi_portal.language_cases import CASES


@pytest.mark.parametrize(
    ("source", "selection"),
    [
        ("if x > 24\n    pass", "if x > 24"),
        ("n = 4\nif :\n    pass", ":"),
        ("print('é')\nvalue =", "="),
        ('s = "😀"; return 1', "return 1"),
        ('s = "😀"; Goto("B")', 'Goto("B")'),
        ('Step(key, "title")', 'Step(key, "title")'),
        ('ReadTLM("TM.AOCS.ANGLE"', "("),
    ],
)
def test_precompile_reports_browser_selection(source, selection):
    error = precompile(source)
    assert error["message"]
    code = source.encode("utf-16-le")
    assert code[2 * error["start"] : 2 * error["end"]].decode("utf-16-le") == selection


def test_precompile_keeps_spell_compatibility():
    assert precompile('Step("A", "label")\nif x <> y: Goto("A")') is None
    assert precompile('Step("A","label")\nwhile True:\n    Goto("A")')[
        "message"
    ].startswith("Goto")
    assert precompile("x\x00")["start"] == 1


def test_inequality_preserves_literals_comments_columns_and_line_numbers():
    source = (
        '# preserve <> here\r\ns = "Ω<>"\r\n'
        'doc = """test\n<>\n"""\n'
        "if s<>doc and 3 <> 4: assert '<>' in doc  # <>\n"
    )
    result = validate_source(source)
    assert result == source.replace("s<>doc", "s!=doc").replace("3 <> 4", "3 != 4")
    assert len(result.encode()) == len(source.encode())
    assert executable_source(result) == result


@pytest.mark.parametrize(
    "text",
    [
        "assert a < > b",
        "s = 'unclosed <>",
        "x = (a <> b",
        "return 1",
        "continue",
        "assert x <>= 2",
    ],
)
def test_invalid_syntax_is_never_repaired(text):
    with pytest.raises(SyntaxError):
        validate_source(text)


@pytest.mark.parametrize(
    "example",
    [
        'key="k"\nStep(key, "check")',
        'Step("k" + "0", "constructed")',
        'from spell.runtime import Step as mark\nmark(str(1), "derived")',
        'import spell.runtime as runtime\nruntime.Step(3, "number")',
        'DisplayStep("label","not a target")\nGoto("label")',
        'def helper():\n    Step("nested","desc")\nGoto("nested")',
        'Step("outer","desc")\nwhile True:\n    Goto("outer")',
        'Goto("nested")\nfor i in [1]:\n    Step("nested","desc")',
    ],
)
def test_invalid_step_or_jump_reports_the_line_before_execution(example):
    with pytest.raises(SyntaxError, match="Step|Goto") as exc:
        validate_source(example)
    assert exc.value.lineno


def test_dynamic_titles_and_same_scope_labels_are_legal():
    source = 'title="event"\nStep("A1", title)\nDisplayStep(title,title)\nGoto("A1")'
    assert validate_source(source) == source
    assert validate_source("local.Step(1, variable)")


def test_stored_procedure_preserves_raw_syntax_and_rejects_invalid_targets(tmp_path):
    path = tmp_path / "test.db"
    storage.init(path, "test-only", {})
    with storage.transaction(path) as db:
        revisions = list(storage.records(db, "revision").values())
        (rev,) = [r for r in revisions if r["name"] == "lrm_logic"]
        source = CASES["lrm_logic"].source
        assert rev["source"] == source
        raw = subprocess.check_output(
            [
                "git",
                "--git-dir",
                str(tmp_path / "procedures.git"),
                "show",
                rev["id"] + ":lrm_logic.py",
            ]
        )
        assert raw == source.encode()
        assert validate_source(source) != source
        with pytest.raises(storage.Fault, match="Step"):
            storage.revision(
                db,
                path,
                "system",
                "invalid_step",
                "Test",
                "automatic",
                'Step(None,"title")',
                "SAT-A",
                "bad label",
            )
        assert len(storage.records(db, "revision")) == len(revisions)


@pytest.mark.parametrize("name", CASES)
def test_cases_compile_and_only_positive_procedures_are_published(name):
    case = CASES[name]
    validate_source(case.source)
    assert case.section and case.pages
    assert "openbexi_sim" not in case.source
    assert case.publish == (case.expected == "FINISHED" and not case.commands)
    if case.publish:
        assert EXERCISES[name] == ("Test", "automatic", case.source)
    else:
        assert name not in EXERCISES
