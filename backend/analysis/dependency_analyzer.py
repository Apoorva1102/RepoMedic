from pathlib import Path 
from backend.ingestion.repository_scanner import scan_python_files
from backend.analysis.ast_parser import parse_python_file

def get_module_name(relative_path: Path) -> str:
    module_path = relative_path.with_suffix("")
    if module_path.name == '__init__':
        module_path = module_path.parent
    return ".".join(module_path.parts)

def resolve_imports(source_module: str, import_info: dict, module_names: set[str])->list[str]:
    resolved =[]
    imported_module = import_info.get("module")
    level = import_info.get("level",0)

    if level>0:
        source_parts = source_module.split(".")
        package_parts = source_parts[:-1]
        remove_count = level-1
        if remove_count > len(package_parts):
            return []
        
        base_parts = package_parts[:len(package_parts)-remove_count]
        if imported_module:
            base_parts.extend(imported_module.split("."))
        base_module = ".".join(base_parts)

    else:
        base_module = imported_module or ""

    if base_module in module_names:
        resolved.append(base_module)

    imported_names = import_info.get("imported_names",[])

    for item in imported_names:
        name = item['name']
        if name=="*":
            continue 
        candidate = f"{base_module}.{name}" if base_module else name 
        if candidate in module_names:
            resolved.append(candidate)
    return sorted(set(resolved))

def analyze_dependencies(repo_path: str | Path)->dict :
    repo_path = Path(repo_path).resolve()

    if not repo_path.exists():
        raise FileNotFoundError(f"repository not found {repo_path}")
    if not repo_path.is_dir():
        raise NotADirectoryError(f"expected a directory: {repo_path}")

    python_files = scan_python_files(repo_path)

    # build mapping btw file paths and python module names
    
    file_to_module = {
        relative_path: get_module_name(relative_path) for relative_path in python_files
    }
    module_names = set(file_to_module.values())
    dependencies = {
        module: [] for module in sorted(module_names)
    }
    parse_failures = []
    for relative_path, source_module in file_to_module.items():
        file_path = repo_path/relative_path
        parsed_data = parse_python_file(file_path)

        if not parsed_data['parse_success']:
            parse_failures.append({
                "file": str(relative_path),
                "error": parsed_data['error']
            })
            continue 

        for import_info in parsed_data['imports']:
            targets = resolve_imports(source_module, import_info, module_names)
            for target in targets:
                dependencies[source_module].append({"module": target, "line": import_info['line'], "imported_module":import_info.get("module")})
    for module,edges in dependencies.items():
        unique_edges = {}
        for edge in edges:
            key = (edge['module'], edge['line'])
            unique_edges[key]=edge 
        dependencies[module] = list(unique_edges.values())
    dependents = {
        module: []
        for module in sorted(module_names)
    }
    for source_module, edges in dependencies.items():
        for edge in edges:
            target_module = edge['module']
            dependents[target_module].append(source_module)

    total_dependencies = sum(
        len(edges) for edges in dependencies.values()
    )

    return {
        "repository_path": str(repo_path),
        "total_modules": len(module_names),
        "total_dependencies" : total_dependencies,
        "dependencies" : dependencies,
        "dependents": dependents,
        "parse_failure" : parse_failures
    }
