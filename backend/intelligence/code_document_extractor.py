import ast
from pathlib import Path
from backend.ingestion.repository_scanner import scan_python_files
from backend.analysis.dependency_analyzer import get_module_name

class FunctionContentVisitor(ast.NodeVisitor):
    def __init__(self):
        self.identifiers = set()
        self.function_calls = set()

    def visit_FunctionDef(self, node):
        return 
    def visit_AsyncFunctionDef(self, node):
        return 
    def visit_ClassDef(self, node):
        return 

    def visit_Name(self,node):
        self.identifiers.add(node.id)
    def visit_Attribute(self,node):
        self.identifiers.add(node.attr)
        self.generic_visit(node)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name):
            self.function_calls.add(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            self.function_calls.add(node.func.attr)
        self.generic_visit(node)



class FunctionDocumentVisitor(ast.NodeVisitor):
    def __init__(self, module_name, relative_path, source_lines):
        self.module_name = module_name
        self.relative_path = str(relative_path)
        self.source_lines = source_lines
        self.class_stack = []
        self.function_stack = []
        self.documents = []

    def visit_ClassDef(self, node):
        self.class_stack.append(node.name)
        for statement in node.body:
            self.visit(statement)
        self.class_stack.pop()

    def visit_FunctionDef(self, node):
        self._process_function(node)

    def visit_AsyncFunctionDef(self,node):
        self._process_function(node)

    def _process_function(self, node):
        function_name = node.name 
        if self.class_stack and not self.function_stack:
            function_name = f"{self.class_stack[-1]}.{function_name}"
        elif self.function_stack:
            function_name = f"{self.function_stack[-1]}.{function_name}"
        self.function_stack.append(function_name)

        start_line = node.lineno
        end_line = node.end_lineno

        source_code = "\n".join(self.source_lines[start_line - 1:end_line])
        parameters = []

        for argument in node.args.posonlyargs:
            parameters.append(argument.arg)

        for argument in node.args.args:
            parameters.append(argument.arg)

        if node.args.vararg:
            parameters.append(node.args.vararg.arg)

        for argument in node.args.kwonlyargs:
            parameters.append(argument.arg)

        if node.args.kwarg:
            parameters.append(node.args.kwarg.arg)

        content_visitor = FunctionContentVisitor()

        for statement in node.body:
            content_visitor.visit(statement)

        identifiers = content_visitor.identifiers
        function_calls = content_visitor.function_calls
        
        docstring = ast.get_docstring(node) or ""
        searchable_text = " ".join([
            function_name,
            " ".join(parameters),
            " ".join(sorted(identifiers)),
            " ".join(sorted(function_calls)),
            docstring,
            source_code
        ])

        document = {
            "module": self.module_name,
            "file_path": self.relative_path,
            "function_name": function_name,
            "qualified_name": f"{self.module_name}.{function_name}",
            "start_line": start_line,
            "end_line": end_line,
            "parameters": parameters,
            "identifiers": sorted(identifiers),
            "function_calls": sorted(function_calls),
            "docstring": docstring,
            "source_code": source_code,
            "searchable_text": searchable_text
        }
        self.documents.append(document)
        for statement in node.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.visit(statement)
        self.function_stack.pop()

def extract_code_documents(repo_path: str | Path) -> dict:
    repo_path = Path(repo_path).resolve()
    if not repo_path.exists():
        raise FileNotFoundError(f"REPOSITORY NOT FOUND: {repo_path}")
    if not repo_path.is_dir():
        raise NotADirectoryError(f"EXPECTED A DIRECTORY: {repo_path}")

    documents = []
    parse_failures = []

    for relative_path in scan_python_files(repo_path):
        file_path = repo_path / relative_path
        module_name = get_module_name(relative_path)
        try: 
            source_code = file_path.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(source_code, filename=str(file_path))
        except SyntaxError as error:
            parse_failures.append({
                "file": str(relative_path),
                "error": error.msg,
                "line": error.lineno 
            })
            continue 
        visitor = FunctionDocumentVisitor(module_name, relative_path, source_code.splitlines())
        visitor.visit(tree)
        documents.extend(visitor.documents)
    return {
        "repository_path" : str(repo_path),
        "total_documents" : len(documents),
        "parse_failures" : parse_failures,
        "documents" : documents
    }
