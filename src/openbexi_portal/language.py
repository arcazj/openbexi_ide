"""Source compatibility for the SPELL 2.4.4 language reference."""

import ast
import io
import tokenize


def executable_source(source):
    """Translate the p. 21 inequality token, preserving locations and quoted data."""
    if "<>" not in source:
        return source
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (SyntaxError, tokenize.TokenError):
        return source
    if any(t.type == tokenize.ERRORTOKEN for t in tokens):
        return source
    lines = source.split("\n")
    # Depending on the Python tokenizer this is one operator or two adjoining ones.
    for token, following in zip(tokens, tokens[1:]):
        if token.type != tokenize.OP:
            continue
        if token.string == "<>" or (
            token.string == "<"
            and following.type == tokenize.OP
            and following.string == ">"
            and token.end == following.start
        ):
            row, column = token.start
            line = lines[row - 1]
            lines[row - 1] = line[:column] + "!=" + line[column + 2 :]
    return "\n".join(lines)


def validate_source(source):
    """Enforce the static Step and Goto rules of sections 4.14.1–2 before dispatch."""
    executable = executable_source(source)
    tree = ast.parse(executable)
    # ast.parse alone accepts invalid top-level return, break and continue.
    compile(tree, "<procedure>", "exec", dont_inherit=True)
    steps = {"Step"}
    jumps = {"Goto"}
    runtime = {"spell.runtime"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "spell.runtime":
            for name in node.names:
                if name.name in ("Step", "Goto"):
                    (steps if name.name == "Step" else jumps).add(
                        name.asname or name.name
                    )
        if isinstance(node, ast.Import):
            for name in node.names:
                if name.name == "spell.runtime" and name.asname:
                    runtime.add(name.asname)
    labels = {}
    targets = []

    def reject(node, message):
        # AST columns count UTF-8 bytes, SyntaxError columns count characters.
        line = executable.split("\n")[node.lineno - 1]
        start = len(line.encode()[: node.col_offset].decode()) + 1
        end = (
            len(line.encode()[: node.end_col_offset].decode()) + 1
            if node.end_lineno == node.lineno
            else len(line) + 1
        )
        raise SyntaxError(
            message, ("<procedure>", node.lineno, start, line, node.lineno, end)
        )

    def visit(node, scope):
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.Lambda,
                ast.ClassDef,
                ast.For,
                ast.AsyncFor,
                ast.While,
            ),
        ):
            scope = node
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else None
            if isinstance(func, ast.Attribute) and ast.unparse(func.value) in runtime:
                name = func.attr
            arg = node.args[0] if node.args else None
            literal = isinstance(arg, ast.Constant) and isinstance(arg.value, str)
            if name in steps:
                if not literal:
                    reject(node, "Step requires a string literal identifier")
                labels.setdefault(arg.value, set()).add(scope)
            elif name in jumps and literal:
                targets.append((arg.value, scope, node))
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree, tree)
    for target, scope, call in targets:
        if target not in labels:
            reject(call, "Goto requires a Step target")
        if scope not in labels[target]:
            reject(call, "Goto cannot cross a function or loop boundary")
    return executable


def precompile(source):
    """Use the save-time compiler without importing, executing or storing the draft."""
    if "\0" in source:
        start = len(source[: source.index("\0")].encode("utf-16-le")) // 2
        return dict(message="Unexpected null character", start=start, end=start + 1)
    try:
        validate_source(source)
    except SyntaxError as exc:
        lines = source.split("\n")
        row = min(max(1, exc.lineno or 1), len(lines))
        line = lines[row - 1]
        start = max(0, (exc.offset or 1) - 1)
        end = (exc.end_offset or 0) - 1 if exc.end_lineno == row else len(line)
        if exc.text is None and exc.filename == "<procedure>":
            # Errors from compile(AST) still carry UTF-8 byte offsets.
            encoded = line.encode()
            start = len(encoded[:start].decode(errors="ignore"))
            end = len(encoded[: max(0, end)].decode(errors="ignore"))
        if exc.msg == "expected ':'":
            start, end = len(line) - len(line.lstrip()), len(line.rstrip())
        elif start >= len(line) or end <= start:
            start = min(start, max(0, len(line.rstrip()) - 1))
            end = start + 1
        base = sum(len(s) + 1 for s in lines[: row - 1])

        # Browser selections count UTF-16 code units, including surrogate pairs.
        def position(column):
            return len(source[: base + min(column, len(line))].encode("utf-16-le")) // 2

        return dict(message=exc.msg, start=position(start), end=position(end))
    except (ValueError, RecursionError, OverflowError):
        return dict(
            message="Invalid character or excessive expression depth",
            start=0,
            end=1,
        )
    return None
