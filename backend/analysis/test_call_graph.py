
from backend.analysis.call_graph_analyzer import analyze_call_graph

REPO_PATH = r"D:\Repomedic"

result = analyze_call_graph(REPO_PATH)

print("\n========== REPOMEDIC CALL GRAPH REPORT ==========\n")

print(f"Total functions:  {result['total_functions']}")
print(f"Total calls:      {result['total_calls']}")
print(f"Resolved calls:   {result['resolved_calls']}")
print(f"Unresolved calls: {result['unresolved_calls']}")
print(f"Parse failures:   {len(result['parse_failures'])}")

print("\n---------- RESOLVED CALL GRAPH ----------")

for caller, callees in result["call_graph"].items():
    if callees:
        print(f"\n{caller}")

        for callee in callees:
            print(f"    └── {callee}")

print("\n---------- PARSE FAILURES ----------")

for failure in result["parse_failures"]:
    print(failure)

print("\n==============================================")
