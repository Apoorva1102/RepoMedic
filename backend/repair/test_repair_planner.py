
from pprint import pprint

from backend.intelligence.code_document_extractor import (
    extract_code_documents,
)
from backend.intelligence.bug_localizer import BugLocalizer
from backend.intelligence.root_cause_analyzer import RootCauseAnalyzer
from backend.repair.repair_planner import RepairPlanner


REPO_PATH = "."

BUG_REPORT = """
Nested functions are incorrectly including variables and
function calls from their child functions.
"""


def is_production_code(document):

    from pathlib import Path

    file_path = Path(document["file_path"])

    if file_path.name.startswith("test_"):
        return False

    if any(
        part.lower() in {"test", "tests"}
        for part in file_path.parts
    ):
        return False

    if file_path.as_posix().lower() in {
        "backend/intelligence/bug_localizer.py",
        "backend/intelligence/root_cause_analyzer.py",
    }:
        return False

    return True


def main():

    print("\nExtracting repository code...")

    extraction_result = extract_code_documents(REPO_PATH)

    code_documents = [
        document
        for document in extraction_result["documents"]
        if is_production_code(document)
    ]

    print(
        f"Production code documents: {len(code_documents)}"
    )

    # -----------------------------------------
    # BUG LOCALIZATION
    # -----------------------------------------

    print("\nInitializing Bug Localizer...")

    localizer = BugLocalizer()

    localization_result = localizer.localize_bug(
        bug_report=BUG_REPORT,
        code_documents=code_documents,
        repo_path=REPO_PATH,
        top_k=10,
    )

    print("\nBug localization completed.")

    # -----------------------------------------
    # ROOT CAUSE ANALYSIS
    # -----------------------------------------

    print("\nRunning Root Cause Analyzer...")

    root_cause_analyzer = RootCauseAnalyzer(
        max_hypotheses=5
    )

    root_cause_result = root_cause_analyzer.analyze(
        bug_report=BUG_REPORT,
        localization_result=localization_result,
        code_documents=code_documents,
        top_k=10,
    )

    best_hypothesis = root_cause_result.get(
        "best_hypothesis"
    )

    if not best_hypothesis:
        raise RuntimeError(
            "Root Cause Analyzer did not produce a hypothesis."
        )

    print("\nBest hypothesis:")
    pprint(best_hypothesis, sort_dicts=False)

    # -----------------------------------------
    # REPAIR PLANNING
    # -----------------------------------------

    print("\nInitializing Repair Planner...")

    planner = RepairPlanner()

    print("\nGenerating repair plan...")

    repair_plan = planner.generate_plan(
        repo_path=REPO_PATH,
        root_cause_result=root_cause_result,
    )

    # -----------------------------------------
    # DISPLAY RESULTS
    # -----------------------------------------

    print("\n" + "=" * 80)
    print("REPAIR PLANNING RESULTS")
    print("=" * 80)

    print("\nTarget file:")
    print(repair_plan["target_file"])

    print("\nTarget function:")
    print(repair_plan["target_function"])

    print("\nFunction location:")
    pprint(repair_plan["function_location"])

    print("\nRepair strategy:")
    print(repair_plan["repair_strategy"])

    print("\nRepair objective:")
    print(repair_plan["repair_objective"])

    print("\nOriginal function:")
    print(repair_plan["original_function"])

    print("\nSuggested approach:")

    for step in repair_plan["suggested_approach"]:
        print("-", step)

    print("\nValidation plan:")

    print("\nTargeted tests:")

    for test in repair_plan["validation_plan"]["targeted_tests"]:
        print("-", test)

    print("\nRegression tests:")

    for test in repair_plan["validation_plan"]["regression_tests"]:
        print("-", test)

    print("\nConstraints:")

    for constraint in repair_plan["constraints"]:
        print("-", constraint)

    print("\nConfidence:", repair_plan["confidence"])

    print(
        "Requires investigation:",
        repair_plan["requires_investigation"],
    )

    print("Status:", repair_plan["status"])

    print("\n" + "=" * 80)
    print("REPAIR PLANNING COMPLETED!")
    print("=" * 80)


if __name__ == "__main__":
    main()

