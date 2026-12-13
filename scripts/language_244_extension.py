"""Portal-only LRM probes. Each procedure must run on the assigned test DSS.

The bindings describe observations, never replacements for native gate evidence.
Composite contracts require every contributing portal procedure to have passed.
"""

from dataclasses import dataclass, replace
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event
from hashlib import sha256
import importlib
import json
import sys
import textwrap
import time

from openbexi_portal.language_cases import Procedure


@dataclass(frozen=True)
class PortalProbe(Procedure):
    actions: tuple[tuple[str, str], ...] = ()
    samples: bool = False
    plans: tuple = ()
    children: tuple = ()


@contextmanager
def sample_clock(q, case):
    """Publish real packets for fresh reads on the test DSS's manual clock."""
    if not getattr(case, "samples", False):
        yield
        return
    done = Event()
    clock = q.Client()
    initial = clock("dss", sat="SAT-A", test=True)
    if initial["destination"] != "test-dss-a" or initial["state"]["automatic_clock"]:
        raise ValueError("Expected the isolated SAT-A manual test DSS")
    epoch = initial["state"]["epoch"]

    def step():
        data = clock("dss", sat="SAT-A", test=True)
        current = data["state"]
        assert data["destination"] == "test-dss-a" and current["epoch"] == epoch
        receipt = clock(
            "clock",
            sat="SAT-A",
            test=True,
            destination="test-dss-a",
            request=dict(
                action="STEP",
                expected_epoch=epoch,
                expected_revision=current["revision"],
            ),
        )
        assert receipt["tick"] == current["tick"] + 1 and receipt["epoch"] == epoch
        q.record(action="sample", tick=receipt["tick"], epoch=epoch)

    def loop():
        while not done.wait(0.32):
            step()

    step()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(loop)
        try:
            yield
        finally:
            done.set()
            future.result()


def interact(q, run, case):
    """Wait for a fresh server state before each real controller action."""
    previous = -1
    for phase, action in case.actions:
        deadline = time.monotonic() + 32
        while True:
            row = q.row(run)
            if row["state"] in {"FINISHED", "ABORTED", "ERROR", "Uncertain"}:
                return  # verify_interactions will report the missing action.
            if (
                row.get("phase") == phase
                and not row.get("pending")
                and row["serial"] > previous
            ):
                break
            if time.monotonic() >= deadline:
                raise AssertionError(
                    (phase, action, row.get("phase"), row.get("choices"))
                )
            time.sleep(0.12)
        assert row["test"] and row["destination"] == "test-dss-a"
        bound = q.admin.op(row, "bind")
        if phase == "PROMPT":
            if action.endswith(":"):
                (index,) = [
                    i
                    for i, label in enumerate(bound["choices"].split("\x04"))
                    if label.startswith(action)
                ]
                action = str(index)
            response = q.admin.op(bound, "answer", answer=action)
        else:
            response = q.admin.op(bound, action)
        previous = response["serial"]
        if action == "user_action":
            # A callback can complete while the original instruction stays paused.
            time.sleep(0.45)
            previous = row["serial"]
        if action == "interrupt":
            time.sleep(0.35)


def verify_interactions(case, detail):
    if not isinstance(case, PortalProbe):
        return
    if "probe-suppressed-line" in detail["report"]:
        raise ValueError("Suppressed procedure message was emitted")
    events = detail["events"]
    actions = []
    phase = None
    for event in events:
        if event["kind"] in {"PAUSED", "RUNNING", "PROMPT", "INTERRUPTED", "WAITING"}:
            phase = event["kind"]
        elif event["kind"] == "Controller action":
            actions.append((phase, event["detail"]))
    expected = [(p, "answer" if p == "PROMPT" else op) for p, op in case.actions]
    if case.children:
        pins = detail["test_library"]
        selected = [
            event["detail"] for event in events if event["kind"] == "Child revision"
        ]
        if (
            not pins["test_run"]
            or pins["author"] == pins["reviewer"]
            or pins["sha256"] != sha256(TEST_CHILD.encode()).hexdigest()
            or pins["local"] == pins["shared"]
            or selected != ["pass_report @ " + pins[user] for user in case.children]
        ):
            raise ValueError("The selected child differs from its reviewed revision")
    if actions != expected:
        raise ValueError(f"Unexpected controller trace {actions} for {expected}")


def answers(*indices):
    return tuple(("PROMPT", str(i)) for i in indices)


class Scenarios:
    def __init__(self):
        self.cases = {}

    def add(
        self, name, section, pages, title, source, items=(), *, library=False, **kwargs
    ):
        key = "lrm_probe_" + name.replace("-", "_")
        if key in self.cases:
            raise ValueError("Duplicate portal probe " + key)
        text = textwrap.dedent(source).strip() + "\n"
        compile(text, key, "exec")
        if library:
            # The same pattern as the Python/Time suites. The case module runs
            # under the worker's real SPELL interpreter on the active revision.
            text = (
                "from pathlib import Path\nimport runpy\n"
                f"Path('/tmp/{key}.py').write_text({text!r}, encoding='utf8')\n"
                f"runpy.run_path('/tmp/{key}.py')\n"
            )
        if kwargs.get("expected", "FINISHED") == "FINISHED" and name != "branches":
            marker = (
                "LRM244 verified " + name + " " + sha256(text.encode()).hexdigest()[:16]
            )
            text += f"from spell.lang.functions import Display\nDisplay({marker!r})\n"
            kwargs["markers"] = (*kwargs.get("markers", ()), marker)
        self.cases[key] = PortalProbe(
            section, pages, title, text, (), publish=False, **kwargs
        )
        self.bind([name], items)

    def bind(self, names, items):
        ids = tuple(
            f"EXAMPLE-{item:03d}" if isinstance(item, int) else item for item in items
        )
        for name in names:
            key = "lrm_probe_" + name.replace("-", "_")
            case = self.cases[key]
            self.cases[key] = replace(
                case, items=tuple(sorted(set(case.items) | set(ids)))
            )


def case_module(root, name):
    # Only trusted case generators from the companion checkout are imported.
    path = root / "conformance"
    sys.path.insert(0, str(path))
    try:
        module = importlib.import_module(name)
        if not (path / (name + ".py")).samefile(module.__file__):
            raise ValueError("Unexpected case generator " + name)
        return module
    finally:
        del sys.path[0]


def ground_cases(plan, root):
    # Keep every API call and assertion in the reference's positive scenarios.
    # The procedure directory and the job's private driver journal are separate.
    for module, prefix, section, pages in (
        ("limit_features_cases", "limits", "4.8", "59–67"),
        ("ranging_complete_cases", "range", "4.18", "92–95"),
        ("memory_complete_cases", "memory", "4.20–4.21", "99–102"),
    ):
        scenarios = case_module(root, module).CASES
        for key, entry in scenarios.items():
            if not key.endswith(":positive"):
                continue
            feature = key.split(":")[0]
            source = entry["source"].replace(
                "sqlite3.connect('driver.sqlite')",
                "sqlite3.connect('file:/out/continuation/driver.sqlite?mode=ro',uri=True)",
            )
            if module == "memory_complete_cases":
                source = source.replace(
                    "FilePath('data/mem/voltage.txt')",
                    "(FilePath(__import__('os').environ['SPELL_DATA'])/'mem'/'voltage.txt')",
                )
            plan.add(
                prefix + "_" + feature,
                section,
                pages,
                f"Verify {feature} against the procedure's isolated driver.",
                source,
                library=True,
            )

    def limits(names, *items):
        plan.bind(["limits_" + k for k in names.split()], items)

    limits(
        "named activation selectors",
        "CONSTANT-LIMIT-SELECTION-ACTIVE",
        "MODIFIER-ACTIVE",
        88,
        89,
        "SECTION-4-8-1-072",
    )
    limits("named metadata selectors", 85, 86)
    limits("status properties metadata", 87, 90)
    limits("properties", 91)
    limits("named paired-properties", 92)
    limits("paired-properties spike step", 93)
    limits("round-trip named", 94, 95)
    limits("round-trip status", 97)
    limits("properties status", 98)
    limits(
        "status properties adjust-status",
        "CONSTANT-LIMIT-TYPE-STATUS",
        "MODIFIER-NOMINAL",
        "MODIFIER-WARNING",
    )
    limits("spike selectors", "CONSTANT-LIMIT-TYPE-SPIKE", 100)
    limits("step selectors", "CONSTANT-LIMIT-TYPE-STEP", 101)
    limits("spike step paired-properties", "MODIFIER-DELTA")
    limits("paired-properties", "MODIFIER-HIBOTH", "MODIFIER-LOBOTH")
    limits("hysteresis metadata", "MODIFIER-HYSTERESIS")
    limits("activation metadata", "MODIFIER-ALGORITHM")
    limits("alarm-control hysteresis", 102, "SECTION-4-8-6-077")
    limits("adjust-analog adjust-filter", 103)
    limits("adjust-status adjust-filter", 104)
    limits(
        "adjust-analog adjust-status adjust-filter",
        "SECTION-4-8-7-078",
        "ERRATUM-ADJUSTLIMITS-NAME",
    )
    limits("limit-file", 105, "SECTION-4-8-8-079", "SYNTAX-URI-LIMITS")
    limits("properties paired-properties", "ERRATUM-LIMIT-KEY-LOHIGH")
    types = "metadata status spike step hysteresis activation paired-properties"
    reads = "named selectors properties round-trip " + types
    writes = reads + " adjust-analog adjust-status adjust-filter"
    limits(types, "SECTION-4-8-2-073", "SECTION-4-8-3-074")
    limits(reads, "SECTION-4-8-4-075")
    limits(writes, "SECTION-4-8-5-076", "MODIFIER-LIMITS")
    limits(writes + " limit-file alarm-control", "SECTION-4-8-071")
    limits("named selectors", "CONSTANT-LIMIT-SELECTION-ALL")
    limits("status adjust-status", "MODIFIER-IGNORE", "MODIFIER-ERROR")

    def ranging(names, *items):
        plan.bind(["range_" + k for k in names.split()], items)

    ranging("schedule-dual", "SECTION-4-18-1-125")
    ranging("dual schedule-dual status", 170, 171)
    ranging("dual calibration schedule-dual status", 172, "SECTION-4-18-2-126")
    ranging("baseband-batch baseband-format", 173, "SECTION-4-18-3-127")
    ranging("calibration status schedule-dual", 175)
    ranging("status", 176, "SECTION-4-18-4-128")
    ranging(
        "dual calibration schedule-dual status baseband-batch baseband-format",
        "SECTION-4-18-124",
    )
    plan.bind(["memory_report"], [191, "SYNTAX-URI-MEM", "SECTION-4-20-1-136"])
    plan.bind(
        ["memory_compare"],
        [192, 193, "FUNCTION-COMPAREMEMORYIMAGE", "SECTION-4-20-2-137"],
    )
    plan.bind(["memory_lookup"], [194, "SECTION-4-20-3-138"])
    plan.bind(["memory_tmtc"], [195, "SECTION-4-21-1-140", "SECTION-4-21-139"])
    plan.bind(
        ["memory_report", "memory_compare", "memory_lookup"], ["SECTION-4-20-135"]
    )


def observe(plan, root):
    base = """
from spell.lang.functions import GetTM,Verify,AND,OR,Display
from spell.lang.constants import *
from spell.lang.modifiers import ValueFormat
from spell.lib.exception import DriverException
from spell.lib.adapter.utctime import TIME,MINUTE
import time
v='TM.POWER.BUS_VOLTAGE'
mode='TM.THERMAL.MODE'
policy=dict(Wait=False, Retries=0, PromptUser=False, HandleError=False, OnFalse=NOACTION)
"""

    def probe(name, body, items, **kw):
        plan.add(
            name,
            "4.2–4.3",
            "36–47",
            "Observe " + name + " using actual DSS samples.",
            base + body,
            items,
            library=True,
            samples=True,
            **kw,
        )

    probe(
        "samples",
        """
assert GetTM(v,Wait=False,ValueFormat=ENG,HandleError=False)==28.0
assert GetTM('T '+v+' Bus voltage',HandleError=False)==28.0
assert GetTM(v,Wait=True,Timeout=1*MINUTE,HandleError=False)==28.0
assert GetTM(v,Wait=False,ValueFormat=RAW,HandleError=False)==28000
item=GetTM(v,Extended=True,HandleError=False)
assert item.description()=='Synthetic DC bus voltage'
assert item.fullName()==v+': Synthetic DC bus voltage'
assert item.name()==v and item.eng()==28.0 and item.raw()==28000
assert item.status() is True and isinstance(item.time(),TIME) and not item.time().isRel()
prior=item.time().abs()
item.refresh(Wait=True,Timeout=5)
assert item.time().abs()>prior and item.eng()==28.0
""",
        [
            30,
            31,
            32,
            33,
            34,
            "MODIFIER-EXTENDED",
            "MODIFIER-TIMEOUT",
            "CONSTANT-VALUE-FORMAT-ENG",
            "SYNTAX-TM-DESCRIBED-MNEMONIC",
            "TYPE-TELEMETRYITEM",
            "SECTION-4-2-1-025",
            "SECTION-4-2-2-026",
            "SECTION-4-2-3-027",
            *(
                "METHOD-TELEMETRY-ITEM-" + m
                for m in (
                    "DESCRIPTION",
                    "FULLNAME",
                    "NAME",
                    "ENG",
                    "RAW",
                    "STATUS",
                    "TIME",
                    "REFRESH",
                )
            ),
        ],
    )
    probe(
        "absent",
        """
try:
    GetTM("TM.ABSENT",HandleError=False)
except DriverException:
    pass
else:
    raise AssertionError('Unknown parameter was accepted')
assert GetTM("TM.ABSENT",OnFailure=SKIP,PromptFailure=False) is None
assert GetTM(v,Wait=False,HandleError=False)==28.0
""",
        ["SECTION-4-2-4-028", "SECTION-4-2-5-029"],
    )
    plan.bind(["absent", "samples"], ["SECTION-4-2-024"])
    probe(
        "comparisons",
        """
assert Verify([v,eq,28.0],**policy)
assert Verify([v,eq,28000],ValueFormat=RAW,**policy)
assert Verify([v,eq,28.0],**dict(policy,Wait=True,Timeout=5))
assert Verify([v,eq,28.07],Tolerance=.1,**policy)
assert not Verify([v,eq,28.2],Tolerance=.1,**policy)
assert not Verify(v,eq,0.0,Wait=False,Retries=0,PromptUser=False,OnFalse=NOACTION)
assert Verify(v,eq,0.0,Wait=False,Retries=0,PromptUser=False,OnFalse=SKIP) is True
assert not Verify(v,eq,0.0,Timeout=5,**dict(policy,Retries=2))
began=time.monotonic()
assert Verify(v,eq,28.0,Delay=.3,**policy)
assert time.monotonic()-began>=.3
assert Verify(mode,eq,'off',IgnoreCase=True,**policy)
assert not Verify(mode,eq,'off',IgnoreCase=False,**policy)
""",
        [
            35,
            36,
            37,
            38,
            42,
            43,
            44,
            45,
            46,
            "OUTCOME-VERIFY-PASS",
            "OUTCOME-VERIFY-FAIL",
            "MODIFIER-IGNORECASE",
            "MODIFIER-DELAY",
            *("SECTION-4-3-%d-%03d" % (i, 30 + i) for i in range(1, 9)),
        ],
    )
    probe(
        "conditions",
        """
result=Verify([[v,eq,28.0],[mode,eq,'OFF'],[v,lt,27.0]],**policy)
assert not result and len(result.keys())==3
assert [result[k] for k in result.keys()]==[True,True,False]
for key in result.keys():
    Display("Observation "+key+" "+str(result[key]))
assert Verify([['TMparam1',eq,28.0],['TMparam2',eq,28000,{ValueFormat:RAW}],['TMparam3',lt,10.5]],**policy)
assert Verify([[v,eq,28.0,{ValueFormat:ENG}],[v,eq,28000]],ValueFormat=RAW,**policy)
assert Verify(v,eq,[0.0,28.0],**policy)
one=GetTM('TMparam1',Extended=True,HandleError=False)
two=GetTM('TMparam2',Extended=True,HandleError=False)
assert Verify(['TMparam1',eq,two],**policy)
assert not Verify(['TMparam1',eq,'TMparam2'],**policy)
assert Verify([one,eq,two],**policy)
assert Verify([one,eq,[0.0,two]],**policy)
assert Verify(AND([v,eq,28.0],OR([mode,eq,'OFF'],[mode,eq,'wrong'])),**policy)
assert not Verify(OR([v,lt,27.0],[mode,eq,'wrong']),**policy)
""",
        [
            39,
            40,
            41,
            *range(47, 57),
            "SYNTAX-VERIFY-CONDITION-LIST",
            "TYPE-TELEMETRY-EXPRESSION",
            "TYPE-VERIFYRESULT",
            *("SECTION-4-3-%d-%03d" % (i, 30 + i) for i in range(9, 14)),
        ],
    )
    probe(
        "recheck",
        """
assert Verify(v,eq,0.0,Wait=False,Retries=0) is True
assert Verify(v,eq,0.0,Wait=False,Retries=0,OnFalse=CANCEL,OnFailure=SKIP) is False
assert Verify(v,eq,0.0,Wait=False,Retries=0,OnFalse=RECHECK|CANCEL) is False
""",
        [
            "ERRATUM-VERIFY-ONFALSE-DEFAULT",
            "ERRATUM-VERIFY-FALSE-ACTION-MODIFIER",
            "CONSTANT-ACTION-RECHECK",
        ],
        actions=answers("K:", "Q:", "C:", "Q:"),
    )
    plan.bind(["samples", "comparisons", "conditions", "recheck"], ["SECTION-4-3-030"])


def operator(plan, root):
    plan.add(
        "common",
        "3",
        "26–31",
        "Exercise shared data policies and configuration.",
        """
from spell.lang.functions import GetSharedData,SetSharedData,ClearSharedData,ChangeLanguageConfig,Display
from spell.lang.constants import NOACTION,SKIP,CANCEL
from spell.lib.registry import REGISTRY
from spell.lib.exception import DriverException
key='probe-common'
assert SetSharedData(Name=key,Value=12,OnTrue=NOACTION)
assert GetSharedData(key,HandleError=False)==12
assert SetSharedData(Name=key,Value=23,Expected=11,OnFalse=SKIP,PromptUser=False) is True
assert GetSharedData(key)==12
assert SetSharedData(Name=key,Value=13,OnTrue=CANCEL,PromptUser=False) is False
assert GetSharedData(key)==13
ChangeLanguageConfig(GetSharedData,HandleError=False)
assert REGISTRY['CTX'].getFunctionConfig('GetSharedData')['HandleError'] is False
try:
    GetSharedData('absent-portal-common')
except DriverException as error:
    assert error.message and error.reason
else:
    raise AssertionError('Missing data did not raise')
ChangeLanguageConfig(GetSharedData,HandleError=True)
assert ClearSharedData(key)
""",
        [
            19,
            23,
            24,
            "SECTION-3-1-015",
            "SECTION-3-2-016",
            "SECTION-3-2-1-017",
            "SECTION-3-4-019",
            "SECTION-3-5-020",
            "MODIFIER-NAME",
            "MODIFIER-VALUE",
            "MODIFIER-ONTRUE",
            "CONSTANT-ACTION-CANCEL",
            "CONSTANT-ACTION-SKIP",
            "ERRATUM-HANDLEERROR-DEFAULT",
        ],
    )
    plan.add(
        "policy",
        "3.3",
        "28–31",
        "Check interactive failure choices and custom Handle codes.",
        """
from spell.lang.functions import GetSharedData
from spell.lang.constants import SKIP,ABORT,HANDLE
from spell.lib.exception import Handle
name='missing-probe-policy'
assert GetSharedData(name,PromptUser=False,PromptFailure=True,OnFailure=ABORT|SKIP) is None
assert GetSharedData(name,PromptUser=True,PromptFailure=False,OnFailure=SKIP) is None
try:
    GetSharedData(name,OnFailure=HANDLE|SKIP,FailureCode=42)
except Handle as error:
    assert error.code==42 and error.type=='DATA' and error.item==name
else:
    raise AssertionError("Handler was bypassed")
""",
        [
            21,
            "SECTION-3-3-018",
            "MODIFIER-FAILURECODE",
            "MODIFIER-PROMPTFAILURE",
            "TYPE-HANDLEEXCEPTION",
            "CONSTANT-ACTION-HANDLE",
            "SYNTAX-ACTION-COMBINATION",
            "ERRATUM-PROMPT-FAILURE-MODIFIERS",
        ],
        actions=answers("K:", "H:"),
    )
    plan.add(
        "automatic_abort",
        "3.3",
        "28–31",
        "Verify automatic abort on a missing resource.",
        """
from spell.lang.functions import GetSharedData,Display
from spell.lang.constants import ABORT
Display('LRM244 before automatic failure')
GetSharedData('absent-common-edge',HandleError=True,PromptFailure=False,OnFailure=ABORT)
raise AssertionError("Expected automatic abort")
""",
        [22, "CONSTANT-ACTION-ABORT"],
        expected="ABORTED",
        markers=("LRM244 before automatic failure",),
    )
    plan.add(
        "silence",
        "3.6",
        "31",
        "Read back the effect of a silent write.",
        """
from spell.lang.functions import SetSharedData,GetSharedData,ClearSharedData,Display
assert SetSharedData(Name="probe-silent",Value=71,Verbosity=999,Notify=False)
Display("probe-suppressed-line",Verbosity=999,Notify=False)
assert GetSharedData("probe-silent",HandleError=False)==71
assert ClearSharedData("probe-silent")
Display("probe-feedback-restored")
""",
        [25, "MODIFIER-VERBOSITY", "SECTION-3-6-021"],
        markers=("probe-feedback-restored",),
    )
    plan.add(
        "messages",
        "4.9–4.10",
        "68–69",
        "Check native messages, event levels and item statuses.",
        """
from spell.lang.functions import Display,Notification,Event
from spell.lang.constants import WARNING,ERROR,INFORMATION,ITEM_SUCCESS,ITEM_PROGRESS,ITEM_FAILED
for level,label in [(INFORMATION,'info'),(WARNING,'warning'),(ERROR,'error')]:
    assert Display('probe '+label,Severity=level) is None
for state in (ITEM_PROGRESS,ITEM_SUCCESS,ITEM_FAILED):
    assert Notification('probe-state','42',state) is None
assert Event("probe-event",Severity=WARNING,HandleError=False)
""",
        [
            108,
            109,
            110,
            "MODIFIER-SEVERITY",
            "SECTION-4-9-082",
            "SECTION-4-10-083",
            *("CONSTANT-SEVERITY-" + k for k in ("ERROR", "INFORMATION", "WARNING")),
            *(
                "CONSTANT-ITEM-STATUS-ITEM-" + k
                for k in ("FAILED", "PROGRESS", "SUCCESS")
            ),
        ],
        markers=("probe info", "probe warning", "probe error", "probe-state"),
    )
    plan.add(
        "choices",
        "4.12",
        "70–72",
        "Check boolean prompt results, keys, zero-based indices and values.",
        """
from spell.lang.functions import Prompt
from spell.lang.constants import OK,CANCEL,YES,NO,OK_CANCEL,LIST,ALPHA,NUM
assert Prompt('Choose OK',OK) is True
assert Prompt('Choose Cancel',CANCEL) is False
assert Prompt('Choose Yes',YES) is True
assert Prompt('Choose No',NO) is False
assert Prompt('Decline',OK_CANCEL) is False
assert Prompt('Choose key',['A:Coast','B:Standby'],Type=LIST)=='B'
index=Prompt('Choose index',['Coast','Standby'],Type=LIST|NUM)
assert type(index) is int and index==1
assert Prompt('Choose value',['Coast','Standby'],Type=LIST|ALPHA)=='Standby'
""",
        [
            114,
            115,
            116,
            117,
            "TYPE-PROMPTRESULT",
            *(
                "CONSTANT-PROMPT-TYPE-" + k
                for k in ("OK", "CANCEL", "YES", "NO", "OK-CANCEL")
            ),
        ],
        actions=answers(0, 0, 0, 0, 1, 1, 1, 1),
    )
    plan.add(
        "expiry",
        "4.12",
        "70–72",
        "Let a timed prompt expire without a controller response.",
        """
from spell.lang.functions import Prompt
from spell.lang.constants import LIST
import time
started=time.monotonic()
result=Prompt('Wait for default',['A:Standby','B:Coast'],Type=LIST,Timeout=2,Default='A')
assert result=='A' and time.monotonic()-started>=1.9
""",
        [118, "MODIFIER-DEFAULT", "OUTCOME-PROMPT-TIMEOUT"],
    )
    plan.bind(["choices", "expiry"], ["SECTION-4-12-085"])


def additional(plan, root):
    plan.add(
        "thresholds",
        "4.7–4.8",
        "59–67",
        "Exercise hard and midpoint thresholds and restore the original state.",
        """
from spell.lang.functions import SetGroundParameter,SetLimits,IsAlarmed,GetLimits,RestoreNormalLimits
from spell.lang.modifiers import LoRed,LoYel,HiRed,HiYel
name='TMparam'
cfg=dict(HandleError=False,PromptUser=False)
assert SetGroundParameter(name,25,**cfg)
assert SetLimits(name,Definition={LoRed:10,LoYel:20,HiYel:30,HiRed:40},**cfg)
assert not IsAlarmed(name,**cfg)
assert SetGroundParameter(name,45,**cfg)
assert IsAlarmed(name,**cfg)
assert RestoreNormalLimits(**cfg)
assert SetLimits(name,Midpoint=25.0,Tolerance=5.0,**cfg)
row=GetLimits(name,Select="GENERIC",**cfg)
assert row[LoRed]==20 and row[HiRed]==30
assert RestoreNormalLimits(**cfg)
""",
        [96, 99, "SECTION-4-7-070", "SECTION-4-8-10-081", "SECTION-4-8-9-080"],
    )
    plan.add(
        "display_driver",
        "4.13",
        "72–74",
        "Verify open, reuse, routing, timespan, printing and close against job-local display state.",
        """
from spell.lang.functions import OpenDisplay,OpenWorkspace,PrintDisplay,CloseDisplay,CloseWorkspace
from spell.lang.constants import PS,VECTOR
from spell.lib.adapter.utctime import HOUR
import sqlite3,json
from contextlib import closing
def read(key):
    with closing(sqlite3.connect("file:/out/continuation/driver.sqlite?mode=ro",uri=True)) as db:
        return json.loads(db.execute("SELECT state FROM ground").fetchone()[0])[key]
def apps(): return list(read('display_applications').values())
cfg=dict(HandleError=False,PromptUser=False,Delay=0)
a,p,w='DSS_TELEMETRY','DSS_TREND','DSS_WORKSPACE'
assert OpenDisplay(a,Host='DSS_AUX',Monitor=2,**cfg)
app,=apps()
assert (app['host'],app['monitor'])==('DSS_AUX',2)
assert CloseDisplay(a,Host='DSS_AUX',**cfg)
assert not apps()
assert OpenWorkspace(w,Host='DSS',Monitor=1,**cfg)
assert apps()[0]['workspaces']=={w:[a,p]}
assert CloseWorkspace(w,**cfg) and not apps()
assert OpenDisplay(a,Reuse=False,**cfg)
first=apps()[0]['id']
assert OpenDisplay(p,Time=1*HOUR,Reuse=True,**cfg)
app,=apps()
assert app['id']==first and app['displays'][p]['span_seconds']==3600
for fmt in [PS,VECTOR]:
    assert PrintDisplay(a,Format=fmt,Printer='DSS_REPORTS',**cfg)
    jobs=read('display_jobs')
    job=jobs[max(jobs,key=int)]
    assert job['format']==fmt and job['printer']=='DSS_REPORTS'
assert CloseDisplay(p,**cfg)
assert CloseDisplay(a,**cfg)
assert not apps()
""",
        [
            *range(119, 128),
            "CONSTANT-PRINT-FORMAT-PS",
            "CONSTANT-PRINT-FORMAT-VECTOR",
            "MODIFIER-HOST",
            "MODIFIER-MONITOR",
            "MODIFIER-PRINTER",
            "MODIFIER-REUSE",
            "MODIFIER-FORMAT",
            "SECTION-4-13-086",
            "SECTION-4-13-1-087",
            "SECTION-4-13-2-088",
            "SECTION-4-13-3-089",
        ],
        library=True,
    )
    plan.add(
        "wait_dates",
        "4.6",
        "56–58",
        "Compare relative, fixed UTC, and Until waits to the actual clock.",
        """
import time,datetime
from spell.lang.functions import WaitFor
from spell.lib.adapter.utctime import TIME
cfg=dict(HandleError=False,PromptUser=False)
for duration in [.4,'+00:00:00.40']:
    start=time.monotonic()
    assert WaitFor(duration,config=cfg) is True
    assert .39<=time.monotonic()-start<3
for keyword in (False,True):
    target=int(time.time())+2
    stamp=datetime.datetime.fromtimestamp(target,datetime.timezone.utc).strftime('%Y/%m/%d %H:%M:%S')
    if keyword:
        assert WaitFor(Until=TIME(stamp),config=cfg) is True
    else:
        assert WaitFor(stamp,config=cfg) is True
    assert target<=time.time()<target+2
""",
        [78, 79, "SECTION-4-6-1-065", "SECTION-4-6-2-066", "MODIFIER-UNTIL"],
        library=True,
    )
    plan.add(
        "wait_samples",
        "4.6.3",
        "57",
        "Check successful and expired telemetry holds on a real stream.",
        """
from spell.lang.functions import WaitFor
from spell.lang.constants import eq
import time
cfg=dict(Wait=False,Timeout=.5,HandleError=False,PromptUser=False)
assert WaitFor(['TM.POWER.BUS_VOLTAGE',eq,28.0],config=cfg) is True
t=time.monotonic()
assert WaitFor(['TM.POWER.BUS_VOLTAGE',eq,99.0],config=dict(cfg,Delay=1.0)) is False
assert time.monotonic()-t>=.9
""",
        [80, 81, "SECTION-4-6-3-067"],
        samples=True,
    )
    plan.add(
        "intervals",
        "4.6.5",
        "58–59",
        "Compare single and tiered progress intervals to elapsed time.",
        """
from spell.lang.functions import WaitFor
import time
for step in (1,[2,1]):
    start=time.monotonic()
    assert WaitFor(3.3,Interval=step,Message='portal interval',HandleError=False,PromptUser=False) is True
    assert 3.29<=time.monotonic()-start<5
""",
        [82, 83, "MODIFIER-INTERVAL", "MODIFIER-MESSAGE", "SECTION-4-6-5-069"],
        library=True,
    )
    plan.bind(["wait_dates", "wait_samples", "intervals"], ["SECTION-4-6-064"])
    plan.add(
        "radix",
        "4.4",
        "48–49",
        "Check typed command argument value, radix and units.",
        """
from spell.lang.functions import BuildTC
from spell.lang.modifiers import Radix,ValueType,Units
from spell.lang.constants import HEX,OCT,BIN,LONG
cfg=dict(HandleError=False,PromptUser=False)
item=BuildTC('CMDNAME',config=cfg)
assert item is not None
for kind in (BIN,HEX,OCT):
    item=BuildTC('CMDNAME',args=[['ARG1',1.25,{Units:'deg'}],['ARG2',255,{Radix:kind,ValueType:LONG}]],config=cfg)
    assert [v.name for v in item._getParams()]==['ARG1','ARG2']
    a,b=item._getParams()
    assert a.value.units()=='deg' and b.value.radix()==kind
""",
        [
            57,
            58,
            59,
            "SECTION-4-4-044",
            "SECTION-4-4-1-045",
            "CONSTANT-RADIX-BIN",
            "CONSTANT-RADIX-HEX",
            "CONSTANT-RADIX-OCT",
            "MODIFIER-UNITS",
        ],
    )


def commanding(plan, root):
    base = """
from spell.lang.functions import *
from spell.lib.adapter.utctime import TIME
from spell.lib.exception import DriverException
import time
cfg=dict(HandleError=False,PromptUser=False,Confirm=False)
"""

    def send(name, body, items, commands, **kwargs):
        plan.add(
            "tc_" + name,
            "4.5",
            "48–55",
            "Verify " + name + " with the test DSS and ordered receipts.",
            base + body,
            items,
            commands=tuple(commands.split()),
            **kwargs,
        )

    def single(key, load=False):
        return ("single", (key,), load)

    send(
        "confirmation",
        """
assert Send(command='CMD1',Confirm=True,HandleError=False) is True
assert GetTM('TM.PAYLOAD.ENABLED',Wait=False,HandleError=False) is True
""",
        [60, 64, "KEYWORD-ARGUMENT-COMMAND", "SECTION-4-5-1-047", "SECTION-4-5-5-051"],
        "CMD1",
        actions=answers(0),
    )
    send(
        "decline",
        """
try:
    Send(command='TC.SIMULATOR.RESET',Confirm=False,ConfirmCritical=True,HandleError=False)
except DriverException as error:
    assert 'Critical command execution cancelled' in str(error)
else:
    raise AssertionError("A declined confirmation must reject the command")
""",
        [65, "MODIFIER-CONFIRMCRITICAL", "SECTION-4-5-6-052"],
        "",
        actions=answers(1),
    )
    send(
        "sequence",
        """
assert Send(sequence='SEQNAME',**cfg) is True
assert GetTM('TM.CORE.LAST_COMMAND',Wait=False,HandleError=False)=='CMD3'
""",
        [67, "KEYWORD-ARGUMENT-SEQUENCE", "SECTION-4-5-8-054"],
        "CMD1 CMD2 CMD3",
    )
    send(
        "items",
        """
one=BuildTC('CMD1',HandleError=False)
two=BuildTC('CMD2',HandleError=False)
assert Send(group=['CMD1','CMD2'],**cfg)
assert Send(group=[two,one],**cfg)
assert GetTM('TM.PAYLOAD.ENABLED',Wait=False,HandleError=False) is True
""",
        [68, 69, "SYNTAX-COMMAND-SEQUENCE", "SECTION-4-5-9-055"],
        "CMD1 CMD2 CMD2 CMD1",
    )
    send(
        "groups",
        """
items=[BuildTC(name,HandleError=False) for name in ('CMD1','CMD2')]
assert Send(group=items,Group=True,**cfg) is True
assert Send(group=items[::-1],Block=True,**cfg) is True
assert GetTM('TM.PAYLOAD.ENABLED',Wait=False,HandleError=False) is True
""",
        [70, 71, "SECTION-4-5-10-056"],
        "CMD1 CMD2",
        plans=(("group", ("CMD1", "CMD2"), False), ("block", ("CMD2", "CMD1"), False)),
    )
    send(
        "timed",
        """
past=TIME('2020/01/01 00:00:00')
assert Send(command='CMD2',Time=past,ReleaseTime=past,**cfg) is True
assert Send(command='CMD1',LoadOnly=True,**cfg) is True
assert GetTM("TM.PAYLOAD.ENABLED",Wait=False,HandleError=False) is False
""",
        [61, 62, 63, "SECTION-4-5-2-048", "SECTION-4-5-3-049", "SECTION-4-5-4-050"],
        "CMD2 CMD1",
        plans=(single("CMD2"), single("CMD1", True)),
    )
    send(
        "details",
        """
started=time.monotonic()
assert Send(command="CMD1",Timeout=5,addInfo={"attempt":1,"enabled":True},SendDelay=TIME("+00:00:00.25"),**cfg)
assert time.monotonic()-started>=.24
assert GetTM('TM.PAYLOAD.ENABLED',Wait=False,HandleError=False) is True
""",
        [
            72,
            73,
            74,
            "KEYWORD-ARGUMENT-ADDINFO",
            "SECTION-4-5-11-057",
            "SECTION-4-5-12-058",
            "SECTION-4-5-13-059",
        ],
        "CMD1",
        plans=(single("CMD1"),),
    )
    send(
        "adjust",
        """
v="TM.POWER.BUS_VOLTAGE"
assert SetLimits(v,Definition={LoRed:20,LoYel:20,HiRed:40,HiYel:40},HandleError=False)
assert Send(command="CMD1",verify=[[v,eq,28.0]],Wait=False,Timeout=3,Retries=0,AdjLimits=True,Tolerance=.5,**cfg)
limits=GetLimits(v,Select="GENERIC",HandleError=False)
assert limits[LoRed]==27.5 and limits[HiRed]==28.5
""",
        [
            75,
            76,
            "KEYWORD-ARGUMENT-VERIFY",
            "MODIFIER-ADJLIMITS",
            "SECTION-4-5-14-060",
            "SECTION-4-5-15-061",
        ],
        "CMD1",
    )
    send(
        "complex",
        """
args=[['ARG1',1.0],['ARG2',255,{Radix:HEX}]]
item=BuildTC('CMDNAME',args=args,config=cfg)
assert Send(command=item,config=cfg) is True
started=time.monotonic()
result=Send(command="CMDNAME",args=args,
    verify=[['TM.POWER.BUS_VOLTAGE',eq,28.0,{Tolerance:.1}],['TM.CORE.TICK',gt,0,{Timeout:5}]],
    Wait=False,Retries=0,Delay=.45,Tolerance=.5,**cfg)
from spell.lib.adapter.result import TmResult
assert isinstance(result,TmResult) and result and time.monotonic()-started>=.44
assert {k:bool(result[k]) for k in result.keys()}=={'0: TM.POWER.BUS_VOLTAGE':True,'1: TM.CORE.TICK':True}
assert GetTM('TM.CORE.LAST_COMMAND',Wait=False,HandleError=False)=='CMDNAME'
""",
        [
            66,
            77,
            "KEYWORD-ARGUMENT-ARGS",
            "SECTION-4-5-7-053",
            "SECTION-4-5-16-062",
            "SECTION-4-5-17-063",
        ],
        "CMDNAME CMDNAME",
        plans=(single("CMDNAME"), single("CMDNAME")),
    )
    plan.bind(
        [
            "tc_" + n
            for n in "confirmation decline sequence items groups timed details adjust complex".split()
        ],
        ["SECTION-4-5-046"],
    )


def dictionaries(plan, root):
    plan.add(
        "scdb",
        "4.15.1",
        "78–79",
        "Read installed keys and reject modification of the spacecraft dictionary.",
        """
from spell.runtime import SCDB
from spell.lang.functions import Display
from spell.lib.exception import DriverException
keys=list(SCDB.keys())
Display("Spacecraft entries "+str(keys))
assert SCDB['SC']=='SAT-A' and SCDB['Spacecraft_Name']=='SAT-A'
for key in keys:
    assert SCDB.has_key(key)
    value=SCDB[key]
    assert SCDB[key]==value
assert not SCDB.has_key("INVALID_TEST_KEY")
try:
    SCDB["INVALID_TEST_KEY"]=42
except (DriverException,TypeError,RuntimeError):
    pass
else:
    raise AssertionError("Spacecraft database is read only")
assert list(SCDB.keys())==keys
""",
        [135, 136, 137, "SECTION-4-15-1-096"],
    )
    plan.add(
        "mapping",
        "4.11 / 4.15.3",
        "69, 80–81",
        "Use the ground dictionary to set and retrieve the assigned resource.",
        """
from spell.runtime import GDB
from spell.lang.functions import GetResource,SetResource
GDB['PROBE_DECODER']='mode'
GDB['PROBE_CAL']={0:'DEC1',1:'DEC2'}
assert SetResource(GDB['PROBE_DECODER'],GDB['PROBE_CAL'][0],HandleError=False)
assert GetResource('mode',HandleError=False)=='DEC1'
assert SetResource('mode','DEC2',HandleError=False)
assert GetResource(GDB['PROBE_DECODER'],HandleError=False)==GDB['PROBE_CAL'][1]
""",
        [113, 139, 140, 141, "SECTION-4-11-084", "SECTION-4-15-3-098"],
    )
    plan.add(
        "typed_files",
        "4.15.2 / 4.15.5",
        "79–83",
        "Load a maneuver part, save typed values and read the modified user database.",
        """
from spell.lang.functions import CreateDictionary,SaveDictionary,LoadDictionary
from pathlib import Path
import os
root=Path(os.environ['SPELL_DATA'])/'ManeuvreMessage'/'Probe'
root.mkdir(exist_ok=True)
(root/'Part1.IMP').write_text("COUNT 035\\nCODE 0xFF\\nLABEL 'READY'\\nSCALE 45.67\\n",encoding="utf8")
part=LoadDictionary('mmd://Probe/Part1',HandleError=False)
assert part.has_key('COUNT') and not part.has_key('ABSENT')
assert part['COUNT']==29 and part['CODE']==255
assert part['LABEL']=='READY' and part['SCALE']==45.67
uri='usr://portaldata'
user=CreateDictionary(uri,HandleError=False)
for key in part.keys():
    user[key]=part[key]
SaveDictionary(user,HandleError=False)
loaded=LoadDictionary(uri,HandleError=False)
assert loaded['COUNT']==29 and loaded['LABEL']=='READY' and loaded['SCALE']==45.67
loaded['COUNT']=30
SaveDictionary(loaded,HandleError=False)
assert LoadDictionary(uri,HandleError=False)['COUNT']==30
""",
        [
            138,
            143,
            145,
            146,
            147,
            148,
            "SECTION-4-15-2-097",
            "SECTION-4-15-5-100",
            "SECTION-4-15-6-105",
            *("SECTION-4-15-5-%d-%03d" % (i, 100 + i) for i in range(1, 5)),
        ],
    )
    plan.add(
        "procedure_data",
        "4.15.4",
        "81–85",
        "Check procedure metadata and predefined typed variables.",
        """
from spell.runtime import PROC,ARGS,IVARS
from spell.lang.constants import INPUT_DATA,OUTPUT_DATA,LONG
from spell.lib.adapter.data import DataContainer,Var
assert isinstance(ARGS,DataContainer) and isinstance(IVARS,DataContainer)
assert len(ARGS)==0 and len(IVARS)==0
IVARS['CHECK']=Var(Default=5,Type=LONG)
assert IVARS['CHECK']==5
IVARS['CHECK']=7
assert IVARS['CHECK']==7
PROC['VAR']={'A':[1,False,'READY']}
assert PROC['VAR']=={'A':[1,False,'READY']}
assert isinstance(PROC['ARGS'],dict) and not PROC['ARGS']
assert isinstance(PROC[INPUT_DATA],str) and PROC[INPUT_DATA]
assert isinstance(PROC[OUTPUT_DATA],str) and PROC[OUTPUT_DATA]
""",
        [
            142,
            "CONSTANT-PROC-KEY-ARGS",
            "CONSTANT-PROC-KEY-INPUT-DATA",
            "CONSTANT-PROC-KEY-OUTPUT-DATA",
            "DATA-CONTAINER-IVARS",
            "DATA-CONTAINER-ARGS",
            "SECTION-4-15-4-099",
        ],
    )
    plan.add(
        "variables",
        "4.15",
        "84–85",
        "Declare, initialize and iterate native container entries.",
        """
from spell.lib.adapter.data import DataContainer,Var
from spell.lang.constants import LONG
box=DataContainer('PortalCheck')
assert not len(box)
box['count']=Var(Default=2,Type=LONG,Range=[0,10])
box['other']=Var()
assert box['other']==42
box['count']=9
assert box['count']==9 and set(box.keys())=={'count','other'}
""",
        [149, 150, "SECTION-1-2-106", "CONSTANT-PYTHON-SENTINEL-NONE"],
        actions=answers("42"),
    )
    plan.bind(
        ["scdb", "mapping", "typed_files", "procedure_data"], ["SECTION-4-15-095"]
    )
    plan.add(
        "scope",
        "4.19",
        "95–99",
        "Use the plural signature to clear the whole shared scope.",
        """
from spell.lang.functions import *
import uuid
name='probe-'+uuid.uuid4().hex
assert AddSharedDataScope(name,HandleError=False)
assert SetSharedData(["count",4],Scope=name,HandleError=False)
assert GetSharedData("count",Scope=name,HandleError=False)==4
assert ClearSharedDataScopes(name,HandleError=False)
assert name not in GetSharedDataScopes(HandleError=False)
""",
        ["FUNCTION-CANDIDATE-CLEARSHAREDDATASCOPE", "SECTION-4-19-129"],
    )


def control(plan, root):
    for operation in ("step", "skip_wait"):
        duration = 4 if operation == "step" else 20
        check = "4<=elapsed<8" if operation == "step" else "elapsed<10"
        plan.add(
            "hold_" + operation,
            "4.6.4",
            "57–58",
            "Interrupt and settle a wait before resuming.",
            f"""
from spell.lang.functions import WaitFor
import time
start=time.monotonic()
result=WaitFor({duration},HandleError=False,PromptUser=False)
elapsed=time.monotonic()-start
assert result is True and {check},elapsed
again=time.monotonic()
assert WaitFor(.4,HandleError=False,PromptUser=False) is True
assert .39<=time.monotonic()-again<3
""",
            ["CONTROL-WAITFOR-" + ("STEP" if operation == "step" else "SKIP")],
            actions=(
                ("WAITING", "interrupt"),
                ("INTERRUPTED", operation),
                ("PAUSED", "run"),
            ),
        )
    plan.bind(
        ["hold_step", "hold_skip_wait"],
        [
            "CONTROL-WAITFOR-INTERRUPT",
            "OUTCOME-WAIT-ABORT",
            "STATE-WAITFOR-PAUSE",
            "STATE-WAITFOR-WAITING",
            "STATE-WAITFOR-INTERRUPTED",
            "SECTION-4-6-4-068",
            "SECTION-4-6-064",
        ],
    )
    plan.add(
        "branches",
        "4.14",
        "75–78",
        "Exercise a forward jump, user pause and explicit finish.",
        """
from spell.runtime import Step,Goto,PROC
from spell.lang.functions import DisplayStep,Pause,Finish,Display
path=[]
Step('SOURCE','probe source')
path.append('source')
Goto('TARGET')
path.append('forbidden')
Step('TARGET','probe destination')
path.append('destination')
assert path==['source','destination']
DisplayStep('TARGET.1','shown substep')
assert PROC['STEP']==['TARGET.1','shown substep']
Pause()
Display('branch resumed')
Finish('branch ended')
raise AssertionError('finish returned')
""",
        [
            128,
            129,
            130,
            131,
            "SECTION-4-14-1-091",
            "SECTION-4-14-2-092",
            "SECTION-4-14-3-093",
        ],
        markers=("probe destination", "branch resumed", "branch ended"),
        actions=(("PAUSED", "run"),),
    )
    plan.add(
        "callback",
        "4.14.4",
        "77–78",
        "Enable, disable, re-enable and dismiss a real callback.",
        """
from spell.lang.functions import SetUserAction,EnableUserAction,DisableUserAction,DismissUserAction,Pause
from spell.lang.constants import WARNING
from pathlib import Path
def record_action():
    with Path('actions.log').open('a') as file:
        file.write("called\\n")
    return
Path('actions.log').write_text('')
assert SetUserAction(record_action,'record',Severity=WARNING)
Pause()
assert Path('actions.log').read_text().splitlines()==['called']
assert DisableUserAction()
Pause()
assert Path('actions.log').read_text().splitlines()==['called']
assert EnableUserAction()
Pause()
assert Path('actions.log').read_text().splitlines()==['called','called']
assert DismissUserAction()
Pause()
assert Path('actions.log').read_text().splitlines()==['called','called']
""",
        [132, 133, 134, "ERRATUM-USER-ACTION-DISABLE", "SECTION-4-14-4-094"],
        actions=(("PAUSED", "user_action"), ("PAUSED", "run")) * 4,
    )
    plan.bind(["branches", "callback"], ["SECTION-4-14-090"])


def faults(plan, root):
    plan.add(
        "repeat",
        "3.3",
        "28–29",
        "Retry a failed open once, then choose skip.",
        """
from spell.lang.functions import OpenFile
from spell.lang.constants import REPEAT,SKIP
assert OpenFile('absent-probe-file.txt',OnFailure=REPEAT|SKIP) is None
""",
        ["CONSTANT-ACTION-REPEAT"],
        actions=answers("R:", "K:"),
    )
    plan.add(
        "resend",
        "3.3 / 4.5",
        "28–29, 48–55",
        "Refuse the first injection before transport. Only the authorized retry may send.",
        """
from spell.lang.functions import Send
from spell.lang.constants import RESEND,CANCEL,NOACTION
from spell.lib.registry import REGISTRY
from spell.lib.exception import DriverException
from types import MethodType
interface=REGISTRY['TC']
original=interface._sendCommand
calls=[]
def refuse_first(self,item,config=None):
    calls.append(item.name())
    if len(calls)==1:
        raise DriverException('Test-only refusal before transport')
    return original(item,config)
interface._sendCommand=MethodType(refuse_first,interface)
try:
    assert Send(command='CMD1',Confirm=False,Wait=False,HandleError=True,PromptFailure=True,OnFailure=RESEND|CANCEL,OnFalse=NOACTION) is True
finally:
    interface._sendCommand=original
assert calls==['CMD1','CMD1']
""",
        ["CONSTANT-ACTION-RESEND"],
        library=True,
        commands=("CMD1",),
        actions=answers("S:"),
    )
    # This published reference case deliberately interrupts a virtual group
    # before member two. Its real _sendCommand calls must each have a receipt.
    resume = case_module(root, "driver_extension_cases").CASES[
        "resume-extension:positive"
    ]["source"]
    if resume.count("fixture('feed',enabled=True)") != 1:
        raise ValueError("Extension fixture changed")
    plan.add(
        "resume",
        "Appendix",
        "116",
        "Resume a driver extension after the first group member.",
        resume.replace("fixture('feed',enabled=True)", ""),
        ["CONSTANT-ACTION-RESUME"],
        library=True,
        commands=("CMD1", "CMD2", "CMD3"),
        actions=answers("Z:"),
    )
    plan.add(
        "range_error",
        "4.18",
        "93–95",
        "Read both virtual antenna paths and recover from a simulated ranging error.",
        """
from spell.lang.functions import GetBasebandNames,GetAntennaNames,GetRangingStatus,StartRanging,AbortRanging
from spell.lang.constants import IDLE,ERROR,RANGING
from contextlib import closing
from pathlib import Path
import json,sqlite3
assert json.loads(Path('/in/job').read_bytes())['test'] is True
assert set(GetBasebandNames(HandleError=False))=={'DSS-BBE-1','DSS-BBE-2'}
assert set(GetAntennaNames(HandleError=False))=={'DSS-ANTENNA-1','DSS-ANTENNA-2'}
assert GetRangingStatus(HandleError=False)==IDLE
# Isolated fault injection. The original controller updates the same
# ground field. No command, receipt, alarm or authority row is modified.
with closing(sqlite3.connect("file:/out/continuation/driver.sqlite?mode=rw",uri=True)) as db:
    with db:
        ((ns,body),)=db.execute('SELECT namespace,state FROM ground').fetchall()
        state=json.loads(body)
        state['ranging']='ERROR'
        assert db.execute('UPDATE ground SET state=? WHERE namespace=? AND state=?',
            (json.dumps(state,sort_keys=True,separators=(',',':')).encode(),ns,body)).rowcount==1
assert GetRangingStatus(HandleError=False)==ERROR
assert GetRangingStatus(HandleError=False)==ERROR
assert StartRanging('DSS-BBE-1','DSS-ANTENNA-1',HandleError=False)
assert GetRangingStatus(HandleError=False)==RANGING
assert AbortRanging(HandleError=False)
assert GetRangingStatus(HandleError=False)==IDLE
""",
        [174, "CONSTANT-RANGING-STATE-ERROR"],
        library=True,
    )


TEST_CHILD = """from spell.runtime import PROC, ARGS
from spell.lang.functions import Display,Abort
if PROC['PARENT']:
    assert ARGS['A']==1 and type(ARGS['A']) is int and ARGS['B']==2
    assert PROC['ARGS']['A']==1 and PROC['ARGS']['B']==2
    Display('read child arguments 1 and 2')
    if ARGS['mode']=='abort':
        Abort('expected child abort')
    if ARGS['mode']=='error':
        raise RuntimeError('expected child error')
    assert ARGS['mode']=='normal'
else:
    assert len(ARGS)==0
    Display('standalone validation')
"""


def test_library(q):
    """Exercise short-name precedence and explicit folder selection in disposable QA only."""
    if not q.project.startswith(
        ("spell-redesign-qa", "spell-redesign-check", "spell-redesign-closure")
    ):
        raise ValueError("Use the isolated development project")
    file = q.output / "test-library.json"
    if file.exists():
        return json.loads(file.read_bytes())
    rows = [
        r for r in q.state()["revisions"] if r["name"] == "pass_report" and r["active"]
    ]
    (shared,) = [r for r in rows if r["folder"] == "Test" and r["sat"] == "*"]
    if any(r["sat"] == "SAT-A" for r in rows):
        raise ValueError(
            "A clean test project is required for the library priority fixture"
        )
    revision = q.admin(
        "save",
        name="pass_report",
        folder="Validation",
        source=TEST_CHILD,
        mode="automatic",
        summary="Qualification of the isolated child fixture",
        sat="SAT-A",
        parent=None,
    )
    trial = q.test_draft(revision)
    assert (
        trial["source"] == TEST_CHILD
        and trial["booking"]["destination"] == "test-dss-a"
    )
    reviewer = q.newuser("review", ["engineer"])
    approved = q.review(reviewer, q.submit(q.admin, revision), True)
    assert approved["active"] and approved["evidence"] == trial["booking"]["id"]
    assert approved["author"] == q.admin.name and approved["reviewer"] == reviewer.name
    pins = dict(
        shared=shared["id"],
        local=approved["id"],
        test_run=trial["booking"]["execution_id"],
        test_booking=trial["booking"]["id"],
        author=approved["author"],
        reviewer=approved["reviewer"],
        sha256=sha256(TEST_CHILD.encode()).hexdigest(),
    )
    file.write_text(json.dumps(pins, indent=2), encoding="utf8")
    q.ready()
    return pins


def children(plan, root):
    base = """
from spell.lang.functions import StartProc,Display
from spell.lib.exception import DriverException
def params(mode):
    return [['A',1],['B',2],['mode',mode]]
"""

    def add(name, body, items, children, markers, **kw):
        plan.add(
            "child_" + name,
            "4.16",
            "86–89",
            "Verify child " + name + " on approved revisions.",
            base + body,
            items,
            children=children,
            markers=tuple(markers),
            **kw,
        )

    add(
        "priority",
        """
assert StartProc("pass_report",args=params("normal"),HandleError=False) is True
assert StartProc("Test/pass_report",HandleError=False) is True
assert StartProc("Validation/pass_report",args=params("normal"),HandleError=False) is True
""",
        [
            151,
            152,
            153,
            154,
            155,
            160,
            161,
            "SECTION-4-16-1-1-109",
            "SECTION-4-16-1-5-113",
            "CONSTANT-EXECUTION-STATE-FINISHED",
        ],
        ("local", "shared", "local"),
        [
            "Child pass_report#1 @ ",
            "Child pass_report#2 @ ",
            "Child pass_report#3 @ ",
            "read child arguments 1 and 2",
            " FINISHED\n",
        ],
    )
    add(
        "manual",
        """
assert StartProc("Validation/pass_report",args=params("normal"),Automatic=False,Visible=False,Blocking=True,HandleError=False) is True
""",
        [157, 158, 159, "SECTION-4-16-1-3-111", "SECTION-4-16-1-4-112"],
        ("local",),
        [
            "Child pass_report#1 @ ",
            "read child arguments 1 and 2",
            "Automatic:False",
            "Visible:False",
            " FINISHED\n",
        ],
        actions=(("PAUSED", "run"),),
    )
    add(
        "concurrent",
        """
assert StartProc("pass_report",args=params("normal"),Blocking=False,HandleError=False) is True
Display("non-blocking return")
""",
        [156, "SECTION-4-16-1-2-110"],
        ("local",),
        [
            "Child pass_report#1 @ ",
            "Blocking:False",
            "non-blocking return",
            "read child arguments 1 and 2",
            " FINISHED\n",
        ],
    )
    add(
        "outcomes",
        """
for failure in ('abort','error'):
    try:
        StartProc('pass_report',args=params(failure),Blocking=True,HandleError=False)
    except DriverException:
        Display("child failure propagated "+failure)
    else:
        raise AssertionError("Expected child failure")
assert StartProc("pass_report",args=params('normal'),Blocking=True,HandleError=False) is True
""",
        [
            "CONSTANT-EXECUTION-STATE-ABORTED",
            "CONSTANT-EXECUTION-STATE-ERROR",
            "SECTION-4-16-1-6-114",
            "SECTION-4-16-1-2-110",
        ],
        ("local", "local", "local"),
        [
            "Child pass_report#1 @ ",
            "Child pass_report#2 @ ",
            "Child pass_report#3 @ ",
            " ABORTED\n",
            " ERROR\n",
            " FINISHED\n",
            "child failure propagated abort",
            "child failure propagated error",
        ],
    )
    plan.bind(
        ["child_priority", "child_manual", "child_concurrent", "child_outcomes"],
        ["SECTION-4-16-107", "SECTION-4-16-1-108"],
    )


def build_extension(root):
    plan = Scenarios()
    ground_cases(plan, root)
    observe(plan, root)
    operator(plan, root)
    additional(plan, root)
    commanding(plan, root)
    dictionaries(plan, root)
    control(plan, root)
    faults(plan, root)
    children(plan, root)
    return plan.cases
