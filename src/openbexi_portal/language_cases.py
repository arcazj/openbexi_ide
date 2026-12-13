"""Runnable simulation cases for SES-SSO-SOE-SPELL-2015/06, February 2015.

Tests use the installed SPELL modules. An extension in openbexi_sim cannot
satisfy a SPELL language assertion. Each mapping is a probe, not a certificate.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Procedure:
    section: str
    pages: str
    title: str
    body: str
    items: tuple[str, ...]
    expected: str = "FINISHED"
    answer: str | None = None
    publish: bool = True
    commands: tuple[str, ...] = ()
    markers: tuple[str, ...] = ()

    @property
    def source(self):
        return (
            f'"""SPELL 2.4.4 section {self.section}. {self.title}"""\n'
            + self.body.strip()
            + "\n"
        )


CASES = {
    "lrm_logic": Procedure(
        "2.1.8",
        "20–21",
        "Compare telemetry flags without changing quoted operators.",
        """
left, right = 3, 4
literal = "A<>B"  # Preserve <> in comments, too.
assert left <> right and not (left == right)
assert not (left <> 3) and left != right
assert literal == "A" + "<" + ">" + "B"
""",
        (
            "OPERATOR-PYTHON-LEGACY-NOT-EQUAL",
            "OPERATOR-PYTHON-AND",
            "OPERATOR-PYTHON-EQUAL",
            "OPERATOR-PYTHON-NOT",
            "OPERATOR-PYTHON-NOT-EQUAL",
        ),
    ),
    "lrm_operators": Procedure(
        "2.1.8",
        "20–21",
        "Check arithmetic, bit masks and comparisons at equality.",
        """
bits = 6
assert bits & 3 == 2 and bits | 1 == 7
assert 2 + 3 * 4 - 6 / 2 == 11
assert 2 ** 4 % 3 == 1
assert 0 < bits <= 6 and bits >= 6 and (bits > 7 or bits > 5)
""",
        tuple(
            "OPERATOR-PYTHON-" + op
            for op in (
                "ADD",
                "SUBTRACT",
                "MULTIPLY",
                "DIVIDE",
                "MODULUS",
                "POWER",
                "BITWISE-AND",
                "BITWISE-OR",
                "LESS",
                "LESS-EQUAL",
                "GREATER",
                "GREATER-EQUAL",
                "OR",
            )
        ),
    ),
    "lrm_mapping": Procedure(
        "2.1",
        "18–25",
        "Look up status labels and recover from a missing key.",
        """
states = {0: "IDLE", 1: "BUSY"}
assert sorted(states.keys()) == [0, 1]
assert states[1] == "BUSY"
try:
    states[2]
except KeyError:
    states[2] = "UNKNOWN"
assert states[2] == "UNKNOWN" and len(states) == 3
""",
        (
            "TYPE-DICTIONARY",
            "SYNTAX-DICTIONARY-LITERAL",
            "SYNTAX-DICTIONARY-LOOKUP",
            "METHOD-DICTIONARY-KEYS",
        ),
    ),
    "lrm_sequence": Procedure(
        "2.1.9–2.1.12",
        "21–25",
        "Summarize a sequence with boundary values.",
        """
def classify(samples):
    result = []
    for index, value in enumerate(samples):
        if value < 0:
            label = "LOW"
        elif value > 10:
            label = "HIGH"
        else:
            label = "OK"
        result.append(str(index) + ":" + label)
    return result
assert classify([]) == []
assert classify([-1, 0, 10, 11]) == ["0:LOW", "1:OK", "2:OK", "3:HIGH"]
""",
        ("TYPE-LIST", "TYPE-STRING"),
    ),
    "lrm_utc": Procedure(
        "4.1",
        "32–35",
        "Read absolute UTC and relative time components.",
        """
from spell.lib.adapter.utctime import TIME
stamp = TIME("2006/04/02 20:32:34")
assert not stamp.isRel()
assert stamp.abs() == 1144009954
assert (stamp.year(), stamp.month(), stamp.julianDay()) == (2006, 4, 92)
assert (stamp.hour(), stamp.minute(), stamp.second()) == (20, 32, 34)
delay = TIME("+00:00:30")
assert delay.isRel() and delay.rel() == 30
""",
        ("TYPE-TIME",),
    ),
    "lrm_formats": Procedure(
        "4.1",
        "32–33",
        "Compare six documented UTC input formats.",
        """
from spell.lib.adapter.utctime import TIME
for text in ["23-May-2009 10:30:25", "2009-05-23 10:30:25",
             "23/05/2009 10:30:25", "23-May-2009:10:30:25",
             "2009-05-23:10:30:25", "23/05/2009:10:30:25"]:
    stamp = TIME(text)
    assert (stamp.year(), stamp.month(), stamp.julianDay()) == (2009, 5, 143)
    assert (stamp.hour(), stamp.minute(), stamp.second()) == (10, 30, 25)
""",
        ("TYPE-TIME",),
    ),
    "lrm_delta": Procedure(
        "4.1",
        "32–33",
        "Check signed subsecond and multi-day time offsets.",
        """
from spell.lib.adapter.utctime import TIME, HOUR, MINUTE, SECOND
assert TIME("+23.500").rel() == 23.5
assert TIME("-23.500").rel() == -23.5
span = 47 * HOUR + 10 * MINUTE + 30 * SECOND
assert TIME("+001 23:10:30").rel() == span.rel()
assert TIME("-001 23:10:30").rel() == -span.rel()
""",
        ("TYPE-TIME",),
    ),
    "lrm_rollover": Procedure(
        "4.1",
        "32–35",
        "Cross a leap-day boundary and reverse the offset.",
        """
from spell.lib.adapter.utctime import TIME, SECOND, MINUTE
start = TIME("2024/02/29 23:59:59")
end = start + 2 * SECOND
assert (end.month(), end.julianDay(), end.second()) == (3, 61, 1)
assert (end - start).rel() == 2
assert (start + MINUTE - 60 * SECOND).abs() == start.abs()
assert TIME("-00:00:05").rel() == -5
""",
        ("TYPE-TIME",),
    ),
    "lrm_wait": Procedure(
        "4.6.1",
        "56",
        "Hold a procedure using three documented delay formats.",
        """
import time
from spell.lang.functions import WaitFor
from spell.lib.adapter.utctime import SECOND
for delay in [1, 1 * SECOND, "+00:00:01"]:
    start = time.monotonic()
    WaitFor(delay)
    assert time.monotonic() - start >= 0.95
""",
        ("FUNCTION-WAITFOR",),
    ),
    "lrm_display": Procedure(
        "4.9",
        "68",
        "Display progress and warning messages.",
        """
from spell.lang.functions import Display
from spell.lang.constants import WARNING
assert Display("LRM244 start") is None
assert Display("LRM244 warning", WARNING) is None
""",
        ("FUNCTION-DISPLAY",),
    ),
    "lrm_steps": Procedure(
        "4.14.1",
        "75–76",
        "Enter a named step and display a substep.",
        """
from spell.runtime import Step
from spell.lang.functions import DisplayStep
Step("A1", "LRM244 begin")
DisplayStep("A1.1", "LRM244 verify")
Step("A2", "LRM244 end")
""",
        ("FUNCTION-CANDIDATE-STEP", "FUNCTION-DISPLAYSTEP"),
    ),
    "lrm_jump": Procedure(
        "4.14.2",
        "75–76",
        "Verify that a forward jump skips the forbidden branch.",
        """
from spell.runtime import Step, Goto
visited = []
Step("START", "LRM244 source")
visited.append("START")
Goto("CHECK")
visited.append("FORBIDDEN")
Step("CHECK", "LRM244 destination")
visited.append("CHECK")
assert visited == ["START", "CHECK"]
""",
        ("FUNCTION-CANDIDATE-STEP", "FUNCTION-CANDIDATE-GOTO"),
    ),
    "lrm_pause": Procedure(
        "4.14.3",
        "76",
        "Resume the programmed pause and verify continuity.",
        """
from spell.lang.functions import Pause, Display
marks = ["entered"]
Display("LRM244 before pause")
Pause()
marks.append("resumed")
assert marks == ["entered", "resumed"]
Display("LRM244 after resume")
""",
        ("FUNCTION-PAUSE",),
    ),
    "lrm_list": Procedure(
        "4.12",
        "71",
        "Select the second value to return its key.",
        """
from spell.lang.functions import Prompt
from spell.lang.constants import LIST
answer = Prompt("Choose coast", ["A:Begin", "B:Coast"], Type=LIST)
assert answer == "B"
""",
        ("FUNCTION-PROMPT", "CONSTANT-PROMPT-TYPE-LIST"),
        answer="1",
    ),
    "lrm_index": Procedure(
        "4.12",
        "71",
        "Select the first value and verify its numeric index.",
        """
from spell.lang.functions import Prompt
from spell.lang.constants import LIST, NUM
index = Prompt("Choose begin", ["Begin", "Coast"], Type=LIST|NUM)
assert type(index) is int and index == 0
""",
        ("FUNCTION-PROMPT", "SYNTAX-PROMPT-LIST-NUM"),
        answer="0",
    ),
    "lrm_value": Procedure(
        "4.12",
        "71",
        "Select the second value and verify the returned string.",
        """
from spell.lang.functions import Prompt
from spell.lang.constants import LIST, ALPHA
answer = Prompt("Choose coast", ["Begin", "Coast"], Type=LIST|ALPHA)
assert answer == "Coast"
""",
        ("FUNCTION-PROMPT", "SYNTAX-PROMPT-LIST-ALPHA"),
        answer="1",
    ),
    "lrm_confirm": Procedure(
        "4.12",
        "70–72",
        "Answer Yes to verify the boolean return type.",
        """
from spell.lang.functions import Prompt
from spell.lang.constants import YES_NO
from spell.lang.modifiers import Type
result = Prompt("Select Yes for the acceptance check", {Type: YES_NO})
assert result is True
""",
        ("FUNCTION-PROMPT", "CONSTANT-PROMPT-TYPE-YES-NO", "TYPE-BOOLEAN"),
        answer="0",
    ),
    "lrm_decline": Procedure(
        "4.12",
        "70–72",
        "Answer No and verify the negative branch.",
        """
from spell.lang.functions import Prompt
from spell.lang.constants import YES_NO
from spell.lang.modifiers import Type
result = Prompt("Select No for the rejection check", {Type: YES_NO})
assert result is False
""",
        ("FUNCTION-PROMPT", "CONSTANT-PROMPT-TYPE-YES-NO", "TYPE-BOOLEAN"),
        answer="1",
    ),
    "lrm_finish": Procedure(
        "4.14",
        "76",
        "Finish successfully before the unreachable guard.",
        """
from spell.lang.functions import Finish
Finish("LRM244 normal completion")
raise RuntimeError("Finish returned unexpectedly")
""",
        ("FUNCTION-FINISH",),
    ),
    "lrm_abort": Procedure(
        "4.14",
        "76",
        "Abort deliberately before the unreachable guard.",
        """
from spell.lang.functions import Abort
Abort("LRM244 deliberate abort")
raise RuntimeError("Abort returned unexpectedly")
""",
        ("FUNCTION-ABORT",),
        expected="ABORTED",
        publish=False,
    ),
    "lrm_files": Procedure(
        "4.17",
        "90–92",
        "Write and read two lines in the private sandbox.",
        """
from spell.lang.constants import WRITE, READ
from spell.lang.functions import OpenFile, WriteFile, ReadFile, CloseFile, DeleteFile
from spell.lib.adapter.file import File
name = "/tmp/lrm244.txt"
item = File(name)
assert item.basename() == "lrm244.txt" and not item.exists()
writer = OpenFile(name, Mode=WRITE)
assert WriteFile(writer, ["alpha", "beta"]) is True
CloseFile(writer)
assert item.exists() and item.isfile()
reader = OpenFile(name, Mode=READ)
lines = ReadFile(reader)
CloseFile(reader)
assert [line.rstrip("\\n") for line in lines] == ["alpha", "beta"]
DeleteFile(name)
assert not item.exists()
""",
        (
            "TYPE-FILE",
            "FUNCTION-OPENFILE",
            "FUNCTION-CLOSEFILE",
            "FUNCTION-READFILE",
            "FUNCTION-WRITEFILE",
            "FUNCTION-DELETEFILE",
        ),
    ),
    "lrm_ground": Procedure(
        "4.2, 4.7",
        "36–38, 59",
        "Inject an engineering value and recover its scaled raw representation.",
        """
from spell.lang.functions import GetTM, SetGroundParameter
from spell.lang.constants import RAW
assert SetGroundParameter('TMparam', 12.345, HandleError=False)
assert GetTM('TMparam', Wait=False, HandleError=False) == 12.345
assert GetTM('TMparam', ValueFormat=RAW, Wait=False, HandleError=False) == 12345
assert SetGroundParameter('TMparam',-12345, ValueFormat=RAW, HandleError=False)
assert GetTM('TMparam', Wait=False, HandleError=False) == -12.345
""",
        tuple(
            "FUNCTION-SETGROUNDPARAMETER FUNCTION-GETTM MODIFIER-VALUEFORMAT CONSTANT-VALUE-FORMAT-RAW MODIFIER-WAIT SYNTAX-TM-MNEMONIC EXAMPLE-084".split()
        ),
    ),
    "lrm_verify": Procedure(
        "4.3",
        "39–46",
        "Check a condition tree, a false result, tolerance and inclusive boundaries.",
        """
from spell.lang.functions import *
assert SetGroundParameter("TMparam", 24.5,HandleError=False)
assert SetGroundParameter("TMparam1", 27.0,HandleError=False)
rule = {Wait:False, Retries:0, PromptUser:False, OnFalse:NOACTION, OnFailure:ABORT}
assert Verify(AND(["TMparam",gt,20],["TMparam1",le,27.0]),config=rule)
assert not Verify(OR(["TMparam",lt,20],["TMparam1",neq,27.0]),config=rule)
assert Verify("TMparam",eq,24.0,Tolerance=0.6,config=rule)
assert Verify("TMparam",bw,24.5,24.5,config=rule)
assert Verify("TMparam",nbw,25.0,26.0,config=rule)
assert Verify("TMparam",ge,24.5,config=rule)
""",
        tuple(
            "FUNCTION-VERIFY FUNCTION-CANDIDATE-AND FUNCTION-CANDIDATE-OR OPERATOR-VERIFY-BW OPERATOR-VERIFY-NBW OPERATOR-VERIFY-LE OPERATOR-VERIFY-GE OPERATOR-VERIFY-EQ OPERATOR-VERIFY-NEQ OPERATOR-VERIFY-GT OPERATOR-VERIFY-LT SYNTAX-VERIFY-BOOLEAN-TREE SYNTAX-VERIFY-BETWEEN SYNTAX-VERIFY-CONDITION MODIFIER-TOLERANCE MODIFIER-RETRIES MODIFIER-PROMPTUSER MODIFIER-ONFALSE MODIFIER-ONFAILURE OUTCOME-BOOLEAN-TRUE OUTCOME-BOOLEAN-FALSE CONSTANT-ACTION-NOACTION".split()
        ),
    ),
    "lrm_recover": Procedure(
        "3, 4.2",
        "26–31, 36–38",
        "Recover from a missing mnemonic and perform a new acquisition.",
        """
from spell.lang.functions import GetTM,SetGroundParameter
from spell.lib.exception import DriverException
try:
    GetTM("NO_SUCH_TM",Wait=False,HandleError=False)
    raise AssertionError("Missing telemetry accepted")
except DriverException:
    pass
assert SetGroundParameter('TMparam', 10.0,HandleError=False)
assert GetTM('TMparam',Wait=False,HandleError=False)==10
""",
        tuple(
            "FUNCTION-GETTM TYPE-DRIVEREXCEPTION SYNTAX-TRY-EXCEPT-DRIVER MODIFIER-HANDLEERROR SYNTAX-KEYWORD-MODIFIER OUTCOME-OPERATION-FAILURE OUTCOME-OPERATION-SUCCESS".split()
        ),
    ),
    "lrm_limits": Procedure(
        "4.8",
        "59–67",
        "Read back four thresholds and change a single warning threshold.",
        """
from spell.lang.functions import *
limits = {LoRed:10, LoYel:20, HiYel:30, HiRed:40}
assert SetLimits("TMparam",Definition=limits,HandleError=False)
actual = GetLimits("TMparam", Select="GENERIC", HandleError=False)
assert actual==dict(limits, Type=HARDSOFT, Active=True)
assert SetLimits("TMparam",LoYel=19,HandleError=False)
assert GetLimits("TMparam",HandleError=False)["GENERIC"][LoYel]==19
assert RestoreNormalLimits(HandleError=False)
""",
        tuple(
            "FUNCTION-SETLIMITS FUNCTION-GETLIMITS FUNCTION-RESTORENORMALLIMITS MODIFIER-DEFINITION MODIFIER-SELECT MODIFIER-HIRED MODIFIER-HIYEL MODIFIER-LORED MODIFIER-LOYEL CONSTANT-LIMIT-TYPE-HARDSOFT TYPE-LIMITDEFINITION".split()
        ),
    ),
    "lrm_alarm": Procedure(
        "4.8",
        "59–67",
        "Cross a threshold and check alarm suppression and reactivation.",
        """
from spell.lang.functions import *
assert SetGroundParameter('TMparam', 22.0,HandleError=False)
assert SetLimits("TMparam",Midpoint=25.0,Tolerance=5.0,HandleError=False)
assert not IsAlarmed("TMparam", HandleError=False)
assert SetGroundParameter('TMparam', 32.0,HandleError=False)
assert IsAlarmed("TMparam", HandleError=False)
assert DisableAlarm('TMparam',HandleError=False)
assert not IsAlarmed("TMparam",HandleError=False)
assert EnableAlarm("TMparam",HandleError=False)
assert IsAlarmed("TMparam",HandleError=False)
assert RestoreNormalLimits(HandleError=False)
""",
        tuple(
            "FUNCTION-ISALARMED FUNCTION-DISABLEALARM FUNCTION-ENABLEALARM MODIFIER-MIDPOINT MODIFIER-TOLERANCE EXAMPLE-106 EXAMPLE-107".split()
        ),
    ),
    "lrm_profile": Procedure(
        "4.8",
        "59–67",
        "Load the normal GENERIC profile and restore limits.",
        """
from spell.lang.functions import *
assert LoadLimits("limits://normal",HandleError=False)
assert GetLimits("TMparam",Select="GENERIC",HandleError=False)[LoRed]==0
assert RestoreNormalLimits(HandleError=False)
""",
        tuple("FUNCTION-LOADLIMITS FUNCTION-RESTORENORMALLIMITS".split()),
    ),
    "lrm_event": Procedure(
        "4.9–4.10",
        "68–69",
        "Send a simulator event and a named item notification.",
        """
from spell.lang.functions import Event, Notify
Event("LRM244 event", HandleError=False)
Notify("Counter",12,"OK", HandleError=False)
""",
        tuple("FUNCTION-EVENT FUNCTION-NOTIFY".split()),
        markers=("LRM244 event",),
    ),
    "lrm_resources": Procedure(
        "4.11",
        "69",
        "Read a declared resource, change it and verify restoration.",
        """
from spell.lang.functions import GetResource, SetResource
assert GetResource('value',HandleError=False)==21
assert SetResource('value',42,HandleError=False)
assert GetResource('value',HandleError=False)==42
assert SetResource("value",21,HandleError=False)
assert GetResource("value",HandleError=False)==21
""",
        tuple(
            "FUNCTION-GETRESOURCE FUNCTION-SETRESOURCE EXAMPLE-111 EXAMPLE-112".split()
        ),
    ),
    "lrm_displays": Procedure(
        "4.13",
        "72–74",
        "Open a display, close it, then print a workspace display in the simulator.",
        """
from spell.lang.functions import OpenDisplay,CloseDisplay,OpenWorkspace,PrintDisplay,CloseWorkspace
assert OpenDisplay('DSS_TELEMETRY',HandleError=False)
assert CloseDisplay('DSS_TELEMETRY',HandleError=False)
assert OpenWorkspace('DSS_WORKSPACE',HandleError=False)
assert PrintDisplay('DSS_TELEMETRY',HandleError=False)
assert CloseWorkspace('DSS_WORKSPACE',HandleError=False)
""",
        tuple(
            "FUNCTION-OPENDISPLAY FUNCTION-CLOSEDISPLAY FUNCTION-OPENWORKSPACE FUNCTION-PRINTDISPLAY FUNCTION-CLOSEWORKSPACE".split()
        ),
    ),
    "lrm_actions": Procedure(
        "4.14",
        "77",
        "Register, enable, disable and dismiss a user action.",
        """
from spell.lang.functions import SetUserAction,EnableUserAction,DisableUserAction,DismissUserAction,Display
def info():
    Display("LRM: detail")
SetUserAction(info,"Show detail")
EnableUserAction()
DisableUserAction()
DismissUserAction()
""",
        tuple(
            "FUNCTION-SETUSERACTION FUNCTION-ENABLEUSERACTION FUNCTION-DISABLEUSERACTION FUNCTION-DISMISSUSERACTION".split()
        ),
    ),
    "lrm_types": Procedure(
        "4.15",
        "84–85",
        "Check six data types, a bounded value and allowed choices.",
        """
from spell.lang.constants import LONG,FLOAT,BOOLEAN,STRING,DATETIME,RELTIME
from spell.lib.adapter.data import DataContainer,Var
from spell.lib.adapter.utctime import TIME
box=DataContainer("Check")
for name,kind,value in [("n",LONG,5),("m",FLOAT,0.25),("b",BOOLEAN,True),("s",STRING,"READY"),("t",DATETIME,TIME("03-Apr-2006 09:52:34")),("d",RELTIME,TIME("+00:00:05"))]:
    box[name]=Var(Default=value,Type=kind)
    assert box[name]==value
box["count"]=Var(Default=5,Type=LONG,Range=[0,10])
box["count"]=10
assert box["count"]==10
box["label"]=Var(Default="A",Expected=["A","B"])
box["label"]="B"
assert box["label"]=="B"
""",
        tuple(
            "TYPE-DATACONTAINER TYPE-VAR TYPE-DATA-CONTAINER-LONG TYPE-DATA-CONTAINER-FLOAT TYPE-DATA-CONTAINER-BOOLEAN TYPE-DATA-CONTAINER-STRING TYPE-DATA-CONTAINER-RELTIME TYPE-DATA-CONTAINER-DATETIME MODIFIER-RANGE MODIFIER-EXPECTED SYNTAX-DATA-CONTAINER-VAR".split()
        ),
    ),
    "lrm_ranging": Procedure(
        "4.18",
        "93–95",
        "Select a virtual path and verify the ranging lifecycle.",
        """
from spell.lang.functions import *
bbe,ant="DSS-BBE-1","DSS-ANTENNA-1"
assert bbe in GetBasebandNames(HandleError=False)
assert ant in GetAntennaNames(HandleError=False)
assert bbe+"/"+ant in GetRangingPaths(HandleError=False)
assert EnableRanging(HandleError=False)
assert StartRanging(bbe,ant,HandleError=False)
assert GetRangingStatus(HandleError=False)==RANGING
assert AbortRanging(HandleError=False)
assert GetRangingStatus(HandleError=False)==IDLE
assert DisableRanging(HandleError=False)
""",
        tuple(
            "FUNCTION-GETANTENNANAMES FUNCTION-GETBASEBANDNAMES FUNCTION-ENABLERANGING FUNCTION-STARTRANGING FUNCTION-GETRANGINGSTATUS FUNCTION-ABORTRANGING FUNCTION-DISABLERANGING CONSTANT-RANGING-STATE-IDLE CONSTANT-RANGING-STATE-RANGING EXAMPLE-169".split()
        ),
    ),
    "lrm_calibration": Procedure(
        "4.18",
        "93–95",
        "Configure the virtual baseband and verify its calibration state.",
        """
from spell.lang.functions import *
bbe,ant="DSS-BBE-1","DSS-ANTENNA-1"
assert bbe in GetBasebandNames(HandleError=False)
assert ant in GetAntennaNames(HandleError=False)
assert SetBasebandConfig(bbe,[["frequency_hz","2000000"],["integration_ms","250"]],HandleError=False)
assert GetBasebandConfig(bbe,"integration_ms",HandleError=False)=="250"
assert EnableRanging(HandleError=False)
assert GetRangingStatus(HandleError=False)==IDLE
assert StartRangingCalibration(bbe,ant,HandleError=False)
assert GetRangingStatus(HandleError=False)==CALIBRATING
assert AbortRanging(HandleError=False)
assert DisableRanging(HandleError=False)
""",
        tuple(
            "FUNCTION-SETBASEBANDCONFIG FUNCTION-GETBASEBANDCONFIG FUNCTION-STARTRANGINGCALIBRATION CONSTANT-RANGING-STATE-CALIBRATING".split()
        ),
    ),
    "lrm_shared": Procedure(
        "4.19",
        "95–99",
        "Use a unique scope, reject a stale replacement and verify cleanup.",
        """
from uuid import uuid4
from spell.lang.functions import *
scope = "run-" + uuid4().hex
assert AddSharedDataScope(scope,HandleError=False)
assert SetSharedData(["count",10],Scope=scope,HandleError=False)
assert not SetSharedData(["count",12,9],Scope=scope,HandleError=False)
assert SetSharedData(["count",11,10],Scope=scope,HandleError=False)
assert GetSharedData("count",Scope=scope,HandleError=False)==11
assert GetSharedDataKeys(Scope=scope,HandleError=False)==["count"]
assert ClearSharedData("count",Scope=scope,HandleError=False)
assert ClearSharedDataScopes(scope,HandleError=False)
assert scope not in GetSharedDataScopes(HandleError=False)
""",
        tuple(
            "FUNCTION-ADDSHAREDDATASCOPE FUNCTION-SETSHAREDDATA FUNCTION-GETSHAREDDATA FUNCTION-GETSHAREDDATAKEYS FUNCTION-GETSHAREDDATASCOPES FUNCTION-CLEARSHAREDDATA FUNCTION-CLEARSHAREDDATASCOPES MODIFIER-SCOPE SYNTAX-SHARED-TEST-AND-SET".split()
        ),
    ),
    "lrm_memory": Procedure(
        "4.20",
        "100–101",
        "Capture a golden simulator image, compare it and request a JSON report.",
        """
from spell.lang.functions import CreateGoldenImage,MemoryLookup,CompareMemoryImages,GenerateMemoryReport
assert CreateGoldenImage('GENERIC','reference',HandleError=False)
v=MemoryLookup(Name='DSS_STATE',Image='reference',Type='JSON',Source='GENERIC',HandleError=False)
assert v['database_revision']=='GENERIC-r1'
assert CompareMemoryImages(Image=['reference','reference'],HandleError=False)
assert GenerateMemoryReport(Image="reference",Type="JSON",Source="GENERIC",Begin="",End="",Destination="mem://state.txt",HandleError=False)
import json,os
from pathlib import Path
report = Path(os.environ["SPELL_DATA"])/"mem"/"state.txt"
assert json.loads(report.read_text())["database_revision"]=="GENERIC-r1"
""",
        tuple(
            "FUNCTION-MEMORYLOOKUP FUNCTION-CANDIDATE-COMPAREMEMORYIMAGES FUNCTION-GENERATEMEMORYREPORT MODIFIER-IMAGE MODIFIER-DESTINATION MODIFIER-SOURCE".split()
        ),
    ),
    "lrm_lookup": Procedure(
        "4.21",
        "102–103",
        "Check TM and TC catalog fields and inclusive address filters.",
        """
from spell.lang.functions import TMTCLookup
v = TMTCLookup(Name="TM.POWER.BUS_VOLTAGE",Type="TM",Source="GENERIC",HandleError=False)
assert v["item_id"]=="TM.POWER.BUS_VOLTAGE" and v["unit"]=="V"
assert TMTCLookup("CMD1", Type="TC", Source="GENERIC",HandleError=False)["effect"]=="PAYLOAD_ON"
assert TMTCLookup(Name="TM.POWER.BUS_VOLTAGE",Type="TM",Source="GENERIC",Begin="2",End="3",HandleError=False)=={}
""",
        tuple(
            "FUNCTION-TMTCLOOKUP MODIFIER-BEGIN MODIFIER-END MODIFIER-TYPE MODIFIER-SOURCE".split()
        ),
    ),
    "lrm_command": Procedure(
        "4.4–4.5",
        "47–55",
        "Build an item, send once and check the resulting hardware simulation.",
        """
from spell.lang.functions import *
cfg={HandleError:False,Confirm:False,PromptUser:False}
item=BuildTC("CMD1",config=cfg)
assert item.name()=="CMD1"
assert Send(command=item,config=cfg) is True
assert GetTM("TM.PAYLOAD.ENABLED",Wait=False,HandleError=False) is True
""",
        tuple(
            "FUNCTION-BUILDTC FUNCTION-SEND TYPE-TELECOMMANDITEM MODIFIER-CONFIRM FUNCTION-GETTM".split()
        ),
        publish=False,
        commands=("CMD1",),
    ),
    "lrm_arguments": Procedure(
        "4.5",
        "48–55",
        "Check typed decimal command arguments and the resulting setpoint.",
        """
from spell.lang.functions import *
CFG={HandleError:False,Confirm:False,PromptUser:False}
assert Send(command="CMDNAME",args=[["ARG1",2.5],["ARG2",255,{ValueType:LONG,Radix:DEC}]],config=CFG)
assert GetTM("TM.CORE.LAST_COMMAND",Wait=False,HandleError=False)=="CMDNAME"
""",
        tuple(
            "FUNCTION-SEND MODIFIER-VALUETYPE MODIFIER-RADIX CONSTANT-RADIX-DEC SYNTAX-COMMAND-ARGUMENT".split()
        ),
        publish=False,
        commands=("CMDNAME",),
    ),
    "lrm_sequence_tc": Procedure(
        "4.5",
        "48–55",
        "Issue two ordered commands and check the final payload state.",
        """
from spell.lang.functions import *
CFG={HandleError:False,Confirm:False,PromptUser:False}
assert Send(group=['CMD1','CMD2'],config=CFG) is True
assert GetTM("TM.PAYLOAD.ENABLED",Wait=False,HandleError=False) is False
""",
        tuple("FUNCTION-SEND FUNCTION-GETTM".split()),
        publish=False,
        commands=(
            "CMD1",
            "CMD2",
        ),
    ),
    "lrm_dictionary": Procedure(
        "4.15.5",
        "81–83",
        "Write, save and reload a typed value in a private user dictionary.",
        """
from spell.lang.functions import CreateDictionary,SaveDictionary,LoadDictionary
uri="usr://lrm"
d=CreateDictionary(uri,HandleError=False)
d["COUNT"]=42
SaveDictionary(d,HandleError=False)
assert LoadDictionary(uri,HandleError=False)["COUNT"]==42
""",
        tuple(
            "FUNCTION-CREATEDICTIONARY FUNCTION-SAVEDICTIONARY FUNCTION-LOADDICTIONARY SYNTAX-URI-USR TYPE-DATABASEDICTIONARY EXAMPLE-144".split()
        ),
    ),
    "lrm_imports": Procedure(
        "4.15",
        "79–83",
        "Parse octal, hexadecimal and string values from a maneuver dictionary.",
        """
from spell.lang.functions import LoadDictionary
from pathlib import Path
import os
path=Path(os.environ["SPELL_DATA"])/"ManeuvreMessage"/"part.IMP"
path.write_text("COUNT 035\\nCODE 0xFF\\nLABEL 'READY'\\n", encoding="utf8")
table=LoadDictionary("mmd://part",HandleError=False)
assert table.has_key("COUNT") and not table.has_key("MISSING")
assert table["COUNT"]==29 and table["CODE"]==255 and table["LABEL"]=="READY"
""",
        tuple(
            "METHOD-DICTIONARY-HAS-KEY SYNTAX-INTEGER-OCTAL SYNTAX-INTEGER-HEXADECIMAL SYNTAX-URI-MMD FUNCTION-LOADDICTIONARY".split()
        ),
    ),
    "lrm_databases": Procedure(
        "4.15",
        "78–81",
        "Check named database protection and isolate changes to the local ground database.",
        """
from spell.runtime import SCDB,GDB
from spell.lib.exception import DriverException
assert not SCDB.has_key("LRM244_TEST")
try:
    SCDB["LRM244_TEST"]=42
    raise AssertionError("SCDB accepted a write")
except (DriverException,TypeError,RuntimeError):
    pass
assert not SCDB.has_key("LRM244_TEST")
GDB["LRM244_TEST"]=42
assert GDB["LRM244_TEST"]==42
""",
        tuple("DATABASE-SCDB DATABASE-GDB METHOD-DICTIONARY-HAS-KEY".split()),
    ),
    "lrm_metadata": Procedure(
        "4.14, 4.15",
        "75, 80–81",
        "Read the procedure identity, parent and previous step.",
        """
from spell.runtime import PROC, Step
from spell.lang.functions import DisplayStep
assert PROC["NAME"].endswith("#1") and PROC["PARENT"]==""
assert PROC["STEP"] is None and PROC["PREV_STEP"] is None
Step("FIRST","Start")
DisplayStep("NEXT","Inspect")
assert PROC["STEP"]==["NEXT","Inspect"] and PROC["PREV_STEP"]==["FIRST","Start"]
""",
        tuple(
            "DATABASE-PROC CONSTANT-PROC-KEY-NAME CONSTANT-PROC-KEY-PARENT CONSTANT-PROC-KEY-STEP CONSTANT-PROC-KEY-PREV-STEP FUNCTION-DISPLAYSTEP FUNCTION-CANDIDATE-STEP".split()
        ),
    ),
    "lrm_defaults": Procedure(
        "3",
        "26–31",
        "Change a function default without changing the TM interface.",
        """
from spell.lib.registry import REGISTRY
from spell.lang.functions import ChangeLanguageConfig,GetTM
from spell.lang.modifiers import Wait,Notify
from spell.lang.helpers.tmhelper import GetTM_Helper
interface=REGISTRY["CTX"].getInterfaceConfig("TM").copy()
ChangeLanguageConfig(GetTM,Wait=True,Notify=False)
helper=GetTM_Helper()
helper.configure()
assert helper.getConfig(Wait) is True and helper.getConfig(Notify) is False
assert REGISTRY["CTX"].getInterfaceConfig("TM")==interface
""",
        tuple(
            "FUNCTION-CHANGELANGUAGECONFIG MODIFIER-WAIT MODIFIER-NOTIFY EXAMPLE-020".split()
        ),
    ),
    "lrm_freshness": Procedure(
        "4.2",
        "36–38",
        "Expect an expired snapshot to fail and a newer one to recover.",
        """
import time
from spell.lang.functions import GetTM,Send
from spell.lib.exception import DriverException
assert Send(command="CMD2",Confirm=False,HandleError=False,PromptUser=False)
assert GetTM("TM.PAYLOAD.ENABLED",Wait=False,HandleError=False) is False
time.sleep(5.3)
try:
    GetTM("TM.PAYLOAD.ENABLED", Wait=False, HandleError=False)
    raise AssertionError("Stale sample was valid")
except DriverException:
    pass
assert Send(command="CMD1",Confirm=False,HandleError=False,PromptUser=False)
assert GetTM("TM.PAYLOAD.ENABLED",Wait=False,HandleError=False) is True
""",
        tuple(
            "FUNCTION-GETTM FUNCTION-SEND TYPE-DRIVEREXCEPTION MODIFIER-WAIT".split()
        ),
        publish=False,
        commands=(
            "CMD2",
            "CMD1",
        ),
    ),
    "lrm_exports": Procedure(
        "Appendices A–D",
        "104–118",
        "Inspect callable and configuration names separately from behavior.",
        """
from spell.lang import functions as fn, constants as cn, modifiers as md
from spell import runtime
from spell.lib.adapter.file import File
from spell.lib.adapter import utctime
from spell.lang.functions import Display
fs="Abort AbortRanging AddSharedDataScope BuildTC AdjustLimits AND CompareMemoryImages File Goto OR Step ChangeLanguageConfig ClearSharedData ClearSharedDataScopes CloseDisplay CloseFile CloseWorkspace CreateDictionary DeleteFile DisableAlarm DisableRanging DisableUserAction DismissUserAction Display DisplayStep EnableAlarm EnableRanging EnableUserAction Event Finish GenerateMemoryReport GetAntennaNames GetBasebandConfig GetBasebandNames GetLimits GetRangingStatus GetResource GetSharedData GetSharedDataKeys GetSharedDataScopes GetTM IsAlarmed LoadDictionary LoadLimits MemoryLookup Notify OpenDisplay OpenFile OpenWorkspace Pause PrintDisplay Prompt ReadDirectory ReadFile RestoreNormalLimits SaveDictionary Send SetBasebandConfig SetGroundParameter SetLimits SetResource SetSharedData SetUserAction StartProc StartRanging StartRangingCalibration TMTCLookup Verify WaitFor WriteFile".split()
ms="Active AdjLimits Algorithm Automatic Begin Block Blocking Confirm ConfirmCritical Default Definition Delay Delta Destination End Error Expected Extended FailureCode Format Group HandleError HiBoth HiRed HiYel Host Hysteresis Ignore IgnoreCase Image Interval Limits LoadOnly LoBoth LoRed LoYel Message Midpoint Mode Monitor Name Nominal Notify OnFailure OnFalse OnTrue Printer PromptFailure PromptUser Radix Range ReleaseTime Retries Reuse Scope Select SendDelay Severity Source Time Timeout Tolerance Type Units Until Value ValueFormat ValueType Verbosity Visible Wait Warning".split()
cs="ABORT CANCEL HANDLE NOACTION RECHECK REPEAT RESEND RESUME SKIP ERROR APPEND READ READ_WRITE WRITE ITEM_FAILED ITEM_PROGRESS ITEM_SUCCESS ACTIVE ALL HARDSOFT SPIKE STATUS STEP PS VECTOR ALPHA DATE LIST NO NUM OK OK_CANCEL YES YES_NO BIN DEC HEX OCT CALIBRATING IDLE RANGING GLOBAL INFORMATION WARNING HOUR MINUTE NOW SECOND TODAY TOMORROW YESTERDAY ENG RAW".split()
missing=[k for k in fs if not callable(getattr(fn,k,getattr(runtime,k,File if k=="File" else None)))]
missing.extend(k for k in ms if not hasattr(md,k))
missing.extend(k for k in cs if not (hasattr(cn,k) or hasattr(utctime,k)))
assert (len(fs),len(ms),len(cs)) == (70,72,53)
Display("LRM244 names checked. Missing "+str(missing))
assert not missing
""",
        (),
        markers=("LRM244 names checked. Missing []",),
    ),
    "lrm_failure": Procedure(
        "2.1.12",
        "24–25",
        "Check that a failed assertion cannot be recorded as a successful test.",
        """
def reject(value):
    assert value == 1, "LRM244 deliberate rejection"
reject(0)
""",
        (),
        expected="ERROR",
        publish=False,
    ),
}
