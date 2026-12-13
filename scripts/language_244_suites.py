"""Run unmodified LRM oracle modules in a private native worker, including imports."""

import ast
import hashlib
import json
import re
import subprocess
import time

from openbexi_portal.language_cases import Procedure
from language_244_extension import build_extension


DIMENSIONS = ("positive", "boundary", "failure", "recovery")
PLAN_CASES = {
    "lrm_atomic_block": ("block", ("CMD1", "CMD2"), False),
    "lrm_grouped_pair": ("group", ("CMD1", "CMD2"), False),
    "lrm_block_repeat": ("block", ("CMD1", "CMD1"), False),
    "lrm_block_recover": ("block", ("CMD1", "CMD2"), False),
    "lrm_load_only": ("single", ("CMD1",), True),
    "lrm_time_tag": ("single", ("CMD2",), False),
}


def command_probes():
    result = {}
    for name, (mode, names, load) in PLAN_CASES.items():
        if mode == "single":
            opts = (
                "LoadOnly=True"
                if load
                else "Time=TIME('2020/01/01 00:00:00'),ReleaseTime=TIME('2020/01/01 00:00:00')"
            )
            call = f"command={names[0]!r},{opts}"
            modifiers = (
                ["MODIFIER-LOADONLY"]
                if load
                else ["MODIFIER-TIME", "MODIFIER-RELEASETIME"]
            )
        else:
            call = f"group={list(names)!r},{mode.title()}=True"
            modifiers = ["MODIFIER-" + mode.upper(), "KEYWORD-ARGUMENT-GROUP"]
        expected = str(not load and names[-1] == "CMD1")
        setup = (
            'assert Send(command="CMD2",Confirm=False,HandleError=False,PromptUser=False)'
            if load
            else ""
        )
        if name == "lrm_block_recover":
            setup = """
try:
    Send(group=["CMD1","CMD2"],Block="invalid",Confirm=False,HandleError=False,PromptUser=False)
except Exception:
    pass
else:
    raise AssertionError("Malformed block flag accepted")
"""
        result[name] = Procedure(
            "4.5",
            "48–55",
            f"Verify {mode} admission and the final simulated payload state.",
            f"""
from spell.lang.functions import Send,GetTM
from spell.lib.adapter.utctime import TIME
{setup}
assert Send({call},Confirm=False,HandleError=False,PromptUser=False) is True
assert GetTM("TM.PAYLOAD.ENABLED",Wait=False,HandleError=False) is {expected}
""",
            tuple(["FUNCTION-SEND", *modifiers]),
            publish=False,
            commands=(("CMD2",) if load else ()) + (names[0],),
        )
    return result


EXTRA = {
    **command_probes(),
    "lrm_child_manual": Procedure(
        "4.16",
        "88–89",
        "Wait for a controller before a manual child runs.",
        """
from spell.lang.functions import StartProc,Display
assert StartProc("BUS/status_check",Automatic=False,Blocking=True,HandleError=False) is True
Display("LRM244 manual child completed")
""",
        ("FUNCTION-STARTPROC", "MODIFIER-AUTOMATIC", "MODIFIER-BLOCKING"),
        publish=False,
        markers=(
            "LRM244 manual child completed",
            "Child status_check#1 @ ",
            " FINISHED\n",
        ),
    ),
    "lrm_child_async": Procedure(
        "4.16",
        "88–89",
        "Let the parent proceed while an approved child is running.",
        """
from spell.lang.functions import StartProc,Display
import time
start=time.monotonic()
assert StartProc("pass_report",Blocking=False,HandleError=False) is True
assert time.monotonic()-start < 5
Display("LRM244 parent continued")
""",
        ("FUNCTION-STARTPROC", "MODIFIER-BLOCKING", "OUTCOME-STARTPROC-TRUE"),
        publish=False,
        markers=("LRM244 parent continued", "Child pass_report#1 @ ", " FINISHED\n"),
    ),
    "lrm_child_fault": Procedure(
        "4.16",
        "88–89",
        "Recover from a failed child and open a second native child.",
        """
from spell.lang.functions import StartProc,Display
from spell.lib.exception import DriverException
try:
    StartProc("commissioning", HandleError=False)
except DriverException:
    Display("LRM244 child failure caught")
else:
    raise AssertionError("Child failure lost")
assert StartProc("lrm_logic",HandleError=False) is True
Display("LRM244 child recovered")
""",
        ("FUNCTION-STARTPROC", "MODIFIER-BLOCKING"),
        publish=False,
        answer="1",
        markers=(
            "LRM244 child failure caught",
            "Child commissioning#1 @ ",
            " ERROR\n",
            "Child lrm_logic#2 @ ",
            " FINISHED\n",
            "LRM244 child recovered",
        ),
    ),
    "lrm_child_exec": Procedure(
        "4.16",
        "86–89",
        "Open an approved native child with arguments and wait for its ASRUN.",
        """
from spell.lang.functions import StartProc,Display
assert StartProc("lrm_logic",args=[["A",1],["B",2]],HandleError=False) is True
Display("LRM244 parent resumed")
""",
        (
            "FUNCTION-STARTPROC",
            "OUTCOME-STARTPROC-TRUE",
            "MODIFIER-BLOCKING",
            "SYNTAX-PROCEDURE-ARGUMENT",
        ),
        publish=False,
        markers=("LRM244 parent resumed", "Child lrm_logic#1 @ ", " FINISHED\n"),
    ),
    "lrm_child_reopen": Procedure(
        "4.16",
        "86–89",
        "Reject a missing child before starting a hidden child.",
        """
from spell.lang.functions import StartProc,Display
from spell.lib.exception import DriverException
try:
    StartProc("not_installed_child", HandleError=False)
except DriverException:
    Display("LRM244 missing child rejected")
else:
    raise AssertionError("Missing child admitted")
assert StartProc("lrm_logic",Visible=False,HandleError=False) is True
""",
        ("FUNCTION-STARTPROC", "MODIFIER-VISIBLE"),
        publish=False,
        markers=(
            "LRM244 missing child rejected",
            "Child lrm_logic#1 @ ",
            " FINISHED\n",
        ),
    ),
    "lrm_delay_recovery": Procedure(
        "4.5",
        "48–55",
        "Reject a negative delay and send one delayed command.",
        """
from spell.lang.functions import Send
from spell.lib.adapter.utctime import TIME
import time
def issue(delay):
    return Send(command="CMD1", SendDelay=delay, Confirm=False, HandleError=False, PromptUser=False)
try:
    issue(-1)
except Exception:
    pass
else:
    raise AssertionError("Negative delay accepted")
start=time.monotonic()
assert issue(TIME("+00:00:00.25")) is True
assert time.monotonic()-start >= 0.24
""",
        ("FUNCTION-SEND", "MODIFIER-SENDDELAY"),
        publish=False,
        commands=("CMD1",),
    ),
    "lrm_adjust": Procedure(
        "4.8",
        "59–67",
        "Adjust limits and check both endpoints after a rejected change.",
        """
from spell.lang.functions import AdjustLimits,GetLimits,RestoreNormalLimits
from spell.lang.constants import eq
from spell.lang.modifiers import Tolerance,LoRed,HiRed
from spell.lib.exception import DriverException
assert AdjustLimits([["TMparam",eq,0,{Tolerance:0}]],HandleError=False)
def thresholds():
    limits=GetLimits("TMparam",Select="GENERIC",HandleError=False)
    return limits[LoRed],limits[HiRed]
assert thresholds()==(0,0)
try:
    AdjustLimits([["TMparam",eq,25,{Tolerance:-1}]],HandleError=False)
    raise AssertionError("Accepted negative tolerance")
except DriverException:
    pass
assert thresholds()==(0,0)
assert AdjustLimits([["TMparam",eq,25]],Tolerance=5,HandleError=False)
assert thresholds()==(20,30)
assert RestoreNormalLimits(HandleError=False)
""",
        ("FUNCTION-CANDIDATE-ADJUSTLIMITS", "MODIFIER-TOLERANCE"),
        publish=False,
    ),
    "lrm_child_arguments": Procedure(
        "4.16",
        "86–89",
        "Reject invalid child identifiers and argument containers before launch.",
        """
from spell.lang.functions import StartProc
from spell.lib.exception import SyntaxException
def invalid(*pos, **kw):
    try:
        StartProc(*pos, HandleError=False, **kw)
    except SyntaxException:
        return
    raise AssertionError("Invalid child arguments accepted")
invalid()
invalid(7)
invalid("child", args={"A":1})
""",
        ("FUNCTION-STARTPROC",),
        publish=False,
    ),
    "lrm_build_recover": Procedure(
        "4.4–4.5",
        "47–55",
        "Reject an unknown item, then build a valid item with no sends.",
        """
from spell.lang.functions import BuildTC
from spell.lib.exception import DriverException
try:
    BuildTC("NO_SUCH_COMMAND",HandleError=False,Confirm=False,PromptUser=False)
    raise AssertionError("Expected lookup failure")
except DriverException:
    pass
item=BuildTC("CMD1",HandleError=False,Confirm=False,PromptUser=False)
assert item.name()=="CMD1"
""",
        ("FUNCTION-BUILDTC", "SYNTAX-TRY-EXCEPT-DRIVER"),
        publish=False,
    ),
}

for label, kind, answer, check in (
    ("text", "ALPHA", "Coast", "result=='Coast'"),
    ("number", "NUM", "1e-3", "result==0.001 and type(result) is float"),
    (
        "date",
        "DATE",
        "29-Feb-2000 00:00:00",
        "result.isAbs() and result.abs()==951782400",
    ),
):
    EXTRA["lrm_prompt_" + label] = Procedure(
        "4.12",
        "70–72",
        f"Validate the {label} prompt response.",
        f"""
from spell.lang.functions import Prompt
from spell.lang.constants import {kind}
result=Prompt("Enter {answer}",{kind},HandleError=False)
assert {check}
""",
        ("FUNCTION-PROMPT", "CONSTANT-PROMPT-TYPE-" + kind),
        answer=answer,
        publish=False,
    )

SUITES = {
    "python": ("2", "14–25", "PY", 488),
    "time": ("4.1", "32–35", "TIME", 168),
    "data": ("4.19", "95–99", "DATA", 24),
    "files": ("4.17", "90–92", "FILES", 36),
}
TAIL = r"""from spell.lang.functions import Display
import hashlib
rows = json.loads(Path(RESULT).read_text(encoding="utf8"))["checks"]
bad = [(k,v.get("error","")) for k,v in rows.items() if v["passed"] is not True]
pairs = sorted({i+":"+v["dimension"] for v in rows.values() for i in v["contracts"]})
digest = hashlib.sha256("\n".join(pairs).encode()).hexdigest()
Display("LRM244 checks %d pairs %d failed %d digest %s" % (len(rows),len(pairs),len(bad),digest))
for failure in bad[:3]:
    Display("LRM244 problem "+str(failure)[:140])
assert rows and not bad, str(bad[:1])"""


def build_suites(root):
    original = root / "conformance"
    rows = json.loads((original / "inventory.json").read_bytes())["rows"]
    cases = {}
    for name, (section, pages, package, count) in SUITES.items():
        text = (original / (name + "_contracts.py")).read_text(encoding="utf8")
        if name in {"data", "files"}:
            entries = {
                x
                for node in ast.walk(ast.parse(text))
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "case"
                for x in ast.literal_eval(node.args[1])
            }
            if name == "files":
                entries.add("SECTION-4-17-115")
            result = "data-files-results.json"
        else:
            entries = {r["id"][11:] for r in rows if r["package"] == package}
            result = name + "-results.json"
        members = sorted(
            "CMP-LRM244-" + x + ":" + dim for x in entries for dim in DIMENSIONS
        )
        digest = hashlib.sha256("\n".join(members).encode()).hexdigest()
        marker = f"LRM244 checks {count} pairs {len(members)} failed 0 digest {digest}"
        fixture = ""
        if name == "python":
            module = (original / "python_fixture.py").read_text(encoding="utf8")
            fixture = (
                f"Path('python_fixture.py').write_text({module!r},encoding='utf8')\n"
            )
        # Embed the readable module in the immutable revision. Importing it separately
        # avoids tracing the report writer as thousands of procedure instructions.
        literal = " + ".join(
            'r"""' + x + '"""' if i % 2 == 0 else repr(x)
            for i, x in enumerate(re.split('(""")', text))
        )
        body = (
            "from pathlib import Path\nimport json,runpy\n"
            + fixture
            + "source="
            + literal
            + "\n"
            + "Path('/tmp/checks.py').write_text(source,encoding='utf8')\n"
            + "runpy.run_path('/tmp/checks.py')\n"
            + TAIL.replace("RESULT", repr(result))
        )
        cases["lrm_suite_" + name] = Procedure(
            section,
            pages,
            f"Run {count} independent {package} checks.",
            body,
            tuple(sorted(entries)),
            publish=False,
            markers=(marker,),
        )
    cases.update(build_extension(root))
    return cases


# Only available on the deliberately isolated Docker test project. A failed
# open must be repaired at its actual path before the controller retries it.
REPAIR = """
from pathlib import Path
import json,re,sys
job = json.loads(Path('/in/job').read_bytes())
assert job['id']==sys.argv[1] and job['test'] is True
root=Path('/tmp/procedure')
active=json.loads((root/'data-files-active.json').read_bytes())
assert active['check'] in ('error-policy:positive','error-policy:recovery')
row,=active['prompts']
assert row['answer']=='REPEAT' and row['choices']==['REPEAT','SKIP']
assert re.fullmatch('files-owned-[0-9a-f]{32}/repair',row['repair'])
file=root/row['repair']
assert file.resolve()==file
with file.open('x',encoding='utf8') as output:
    output.write('controller repaired\\n')
print(active['check'])
"""


def repair_files(q, run):
    answered = set()
    deadline = time.monotonic() + 140
    while time.monotonic() < deadline:
        row = q.row(run)
        if row["state"] in {"FINISHED", "ERROR", "ABORTED", "Uncertain"}:
            break
        if row.get("phase") == "PROMPT" and not row.get("pending"):
            if row.get("prompt") in answered:
                time.sleep(0.15)
                continue
            row = q.admin.op(row, "bind")
            slot = int(row["slot"])
            assert row["test"] and row["destination"] == "test-dss-a"
            choices = row["choices"]
            assert choices.startswith("R:") and "\x04K:" in choices
            output = subprocess.check_output(
                [
                    "docker",
                    "exec",
                    f"{q.project}-worker-{slot}-1",
                    "python",
                    "-c",
                    REPAIR,
                    row["execution_id"],
                ],
                text=True,
                timeout=8,
            ).strip()
            assert output == (
                "error-policy:positive" if not answered else "error-policy:recovery"
            )
            q.admin.op(row, "answer", answer="0")
            answered.add(row["prompt"])
            if len(answered) == 2:
                return
        time.sleep(0.15)
    raise AssertionError("Expected the two native file recovery prompts")
