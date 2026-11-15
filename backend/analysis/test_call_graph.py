import json
from backend.analysis.call_graph_analyzer import analyze_call_graph

REPO_PATH = r"D:\Repomedic"
result = analyze_call_graph(REPO_PATH)

print("\n===============REPOMEDIC CALL GRAPH REPORT=============")
print(json.dumps(result, indent=4))
print("\n=======================================================")