"""SPELL 2.4.4 section 4.19. One transactional blackboard per simulator Context."""

import ast
import json
import math

GLOBAL = "__NONE__"
SEP = "\x03"
REQUESTS = {
    "REQ_ADD_SHARED_DATA_SCOPE",
    "REQ_DEL_SHARED_DATA_SCOPE",
    "REQ_GET_SHARED_DATA_SCOPES",
    "REQ_GET_SHARED_DATA_KEYS",
    "REQ_GET_SHARED_DATA",
    "REQ_SET_SHARED_DATA",
    "REQ_DEL_SHARED_DATA",
}


def literal(text):
    """The native reader evaluates a Python representation. Emit primitives only."""
    if len(text.encode()) > 16384:
        raise ValueError("Shared value too large")
    try:
        value = ast.literal_eval(text)
    except (SyntaxError, RecursionError, TypeError, ValueError, OverflowError):
        raise ValueError("Invalid shared value") from None

    def valid(v, depth=0):
        if depth > 16:
            return False
        if type(v) is list:
            return all(valid(x, depth + 1) for x in v)
        if type(v) is dict:
            return all(type(k) is str and valid(x, depth + 1) for k, x in v.items())
        return type(v) in (bool, int, str) or type(v) is float and math.isfinite(v)

    if not valid(value):
        raise ValueError("Unsupported shared data type")
    return repr(value)


def update(board, fields):
    """Mutate an isolated copy. Commit only after the complete request succeeds."""
    op = fields["Id"]
    scope = fields.get("SharedScope", GLOBAL)
    if op not in REQUESTS or SEP in scope or len(scope.encode()) > 256:
        raise ValueError("Invalid shared request")
    if op == "REQ_GET_SHARED_DATA_SCOPES":
        return dict(SharedScope=SEP.join(sorted(set(board) - {GLOBAL})))
    if op == "REQ_ADD_SHARED_DATA_SCOPE":
        if not scope or scope in board or len(board) >= 128:
            raise ValueError("Invalid or duplicate scope")
        board[scope] = {}
        return dict(SharedSuccess="True")
    if op == "REQ_DEL_SHARED_DATA_SCOPE":
        if "SharedScope" not in fields or scope == "":
            for key in list(board):
                if key != GLOBAL:
                    del board[key]
        elif scope != GLOBAL:
            del board[scope]
        return dict(SharedSuccess="True")
    table = board[scope]
    if op == "REQ_GET_SHARED_DATA_KEYS":
        return dict(SharedVar=SEP.join(sorted(table)))
    if op == "REQ_DEL_SHARED_DATA" and not fields.get("SharedVar"):
        table.clear()
        return dict(SharedSuccess="True")
    names = fields["SharedVar"].split(SEP)
    if len(names) > 256 or any(not k or len(k.encode()) > 256 for k in names):
        raise ValueError("Invalid shared names")
    if op == "REQ_GET_SHARED_DATA":
        values = SEP.join(table[k] for k in names)
        if len(values.encode()) > 65536:
            raise ValueError("Shared response too large")
        return dict(SharedValue=values)
    outcomes = []
    if op == "REQ_DEL_SHARED_DATA":
        for name in names:
            del table[name]
            outcomes.append("True")
    else:
        values = fields["SharedValue"].split(SEP)
        expected = fields["SharedExpected"].split(SEP)
        for key, value, compare in zip(names, values, expected, strict=True):
            passed = compare == GLOBAL or table[key] == literal(compare)
            if passed:
                table[key] = literal(value)
            outcomes.append(str(passed))
    return dict(SharedSuccess=SEP.join(outcomes))


def exchange(db, target, execution, request):
    row = db.execute(
        "SELECT data FROM blackboards WHERE target=?", (target,)
    ).fetchone()
    state = json.loads(row[0]) if row else dict(board={GLOBAL: {}}, replies={})
    replies = state["replies"]
    if replies.get(execution, {}).get("id") == request["id"]:
        return replies[execution]
    try:
        answer = update(state["board"], request["shared"])
        if len(json.dumps(state["board"])) > 262144:
            raise ValueError("Shared storage limit")
    except (KeyError, TypeError, ValueError, AttributeError):
        return dict(id=request["id"], error="Invalid shared value, key or scope")
    reply = dict(id=request["id"], data=answer)
    # At most 24 workers. A repeated mailbox delivery must never repeat a CAS.
    replies.pop(execution, None)
    replies[execution] = reply
    while len(replies) > 32:
        del replies[next(iter(replies))]
    db.execute(
        "INSERT OR REPLACE INTO blackboards VALUES(?,?)", (target, json.dumps(state))
    )
    return reply
