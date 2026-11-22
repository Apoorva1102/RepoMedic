import ast
from pathlib import Path 
from backend.ingestion.repository_scanner import scan_python_files
from backend.analysis.dependency_analyzer import get_module_name

def get_call_name(node):
    if isinstance(node, ast.Name):
        return node.id 
    if isinstance(node, ast.Attribute):
        parent = get_call_name(node.value)
        return f"{parent}.{node.attr}"
    return "<dynamic>"

class CallGraphVisitor(ast.NodeVisitor):
    def __init__(self, module_name):
        self.module_name = module_name
        self.function_stack = []
        self.class_stack = []
        self.functions = []
        self.calls = [] 
    def get_current_function(self):
        if self.function_stack:
            return ".".join(self.function_stack)
        return "<module>"
    def visit_ClassDef(self, node):
        for decorator in node.decorator_list:
            self.visit(decorator)
        for base in node.bases:
            self.visit(base)
        for keyword in node.keywords:
            self.visit(keyword)
        self.class_stack.append(node.name)
        for statement in node.body:
            self.visit(statement)
        self.class_stack.pop()
    def visit_FunctionDef(self, node):
        self._visit_function(node)
    def visit_AsyncFunctionDef(self, node):
        self._visit_function(node)


    def _visit_function(self, node):
        for decorator in node.decorator_list:
            self.visit(decorator)
        for default in node.args.defaults:
            self.visit(default)
        for default in node.args.kw_defaults:
            if default is not None:
                self.visit(default)
        function_name = node.name
        if self.class_stack and not self.function_stack:
            function_name = f"{self.class_stack[-1]}.{function_name}"
        elif self.function_stack:
            function_name = f"{self.function_stack[-1]}.{function_name}"
        self.function_stack.append(function_name)

        self.functions.append({
            "name": function_name,
            "line": node.lineno,
            "is_async": isinstance(node, ast.AsyncFunctionDef)
        })
        for statement in node.body:
            self.visit(statement)
        self.function_stack.pop()
    def visit_Call(self, node):
        caller = self.get_current_function()
        callee = get_call_name(node.func)

        self.calls.append({
            "caller": caller,
            "callee": callee,
            "line": node.lineno 
        })
        self.generic_visit(node)
def analyze_call_graph(repo_path: str | Path):
    repo_path = Path(repo_path).resolve()
    if not repo_path.exists():
        raise FileNotFoundError(f"repository not found: {repo_path}")
    if not repo_path.is_dir():
        raise NotADirectoryError(f"expected a directory: {repo_path}")

    function_definitions = []
    call_edges = []
    parse_failures = []

    for relative_path in scan_python_files(repo_path):
        file_path = repo_path / relative_path
        module_name = get_module_name(relative_path)

        try:
            source_code = file_path.read_text(encoding="utf-8" , errors="replace")
            tree = ast.parse(source_code, filename=str(file_path))
        except SyntaxError as error:
            parse_failures.append({
                "file": str(relative_path),
                "error": error.msg,
                "line": error.lineno 
            })
            continue 
        visitor = CallGraphVisitor(module_name)
        visitor.visit(tree)

        for function in visitor.functions:
            qualified_name = f"{module_name}.{function['name']}"
            function_definitions.append({
                **function,
                "module": module_name,
                "qualified_name": qualified_name
            })
        for call in visitor.calls:
            caller = call['caller']
            if caller == "<module>":
                qualified_caller = f"{module_name}.<module>"
            else: qualified_caller = f"{module_name}.{caller}"

            call_edges.append({
                "module": module_name,
                "caller": qualified_caller,
                "callee_expression": call['callee'],
                "line": call['line']
            })
    
    definitions_by_module = {}

    for function in function_definitions:
        definitions_by_module.setdefault(
            function["module"], set()
        ).add(function["name"])

    resolved_calls = []
    unresolved_calls = []

    for edge in call_edges:

        module = edge["module"]
        caller = edge["caller"]
        callee = edge["callee_expression"]

        class_name = None
        resolved_callee = None

        caller_parts = caller.split(".")

        if len(caller_parts) >= 3:
            possible_class = caller_parts[-2]

            class_methods = definitions_by_module.get(
                module, set()
            )

            if f"{possible_class}.{caller_parts[-1]}" in class_methods:
                class_name = possible_class

        # Case 1: Direct function call within the same module.
        if callee in definitions_by_module.get(module, set()):
            resolved_callee = f"{module}.{callee}"

        # Case 2: self.method() or cls.method()
        elif callee.startswith(("self.", "cls.")) and class_name:

            method_name = callee.split(".", 1)[1]
            candidate = f"{class_name}.{method_name}"

            if candidate in definitions_by_module.get(module, set()):
                resolved_callee = f"{module}.{candidate}"

        # Case 3: Class.method()
        elif "." in callee:

            parts = callee.split(".")

            if len(parts) == 2:
                candidate = f"{parts[0]}.{parts[1]}"

                if candidate in definitions_by_module.get(module, set()):
                    resolved_callee = f"{module}.{candidate}"

        # Classify every call exactly once.
        if resolved_callee:

            resolved_calls.append({
                **edge,
                "resolved_callee": resolved_callee,
                "resolution_status": "resolved"
            })

        else:

            unresolved_calls.append({
                **edge,
                "resolution_status": "unresolved"
            })

    # IMPORTANT: Graph construction happens AFTER processing all calls.

    graph = {}

    for function in function_definitions:
        graph[function["qualified_name"]] = []

    for call in resolved_calls:
        graph.setdefault(
            call["caller"], []
        ).append(call["resolved_callee"])

    return {
        "repository_path": str(repo_path),
        "total_functions": len(function_definitions),
        "total_calls": len(call_edges),
        "resolved_calls": len(resolved_calls),
        "unresolved_calls": len(unresolved_calls),
        "parse_failures": parse_failures,
        "functions": function_definitions,
        "call_edges": call_edges,
        "resolved_call_edges": resolved_calls,
        "unresolved_call_edges": unresolved_calls,
        "call_graph": graph
    }
