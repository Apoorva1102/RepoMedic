import json
from backend.intelligence.bug_report_analyzer import analyze_bug_report

bug_report = """
The application crashes when a user tries to log in
with an incorrect password.

Sometimes it also throws an AuthenticationError.
The issue occurs in auth.py at line 45.
"""

result = analyze_bug_report(bug_report)

print("\n========== BUG REPORT ANALYSIS ==========\n")

print(json.dumps(result, indent=4))

print("\n=========================================")