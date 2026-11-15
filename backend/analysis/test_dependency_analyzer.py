import json 
from backend.analysis.dependency_analyzer import analyze_dependencies

REPO_PATH = r'D:\Repomedic'
result = analyze_dependencies(REPO_PATH)
print("\n===========REPOMEDIC DEPENDENCY REPORT===============")
print(json.dumps(result, indent=4))
print("\n====================================================")