
from pprint import pprint

from backend.intelligence.code_document_extractor import (
    extract_code_documents,
)
from backend.intelligence.bug_localizer import BugLocalizer
from backend.intelligence.root_cause_analyzer import RootCauseAnalyzer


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

    if file_path.as_posix().lower() == (
        "backend/intelligence/bug_localizer.py"
    ):
        return False

    return True


def main():

    print("\nExtracting code documents...")

    extraction_result = extract_code_documents(REPO_PATH)

    code_documents = [
        document
        for document in extraction_result["documents"]
        if is_production_code(document)
    ]

    print(
        f"Production code documents: {len(code_documents)}"
    )

    print("\nInitializing Bug Localizer...")

    localizer = BugLocalizer()

    print("\nRunning bug localization...")

    localization_result = localizer.localize_bug(
        bug_report=BUG_REPORT,
        code_documents=code_documents,
        repo_path=REPO_PATH,
        top_k=10,
    )

    print("\nBug localization completed.")

    print("\nInitializing Root Cause Analyzer...")

    analyzer = RootCauseAnalyzer(max_hypotheses=5)

    print("\nRunning root cause analysis...")

    result = analyzer.analyze(
        bug_report=BUG_REPORT,
        localization_result=localization_result,
        code_documents=code_documents,
        top_k=10,
    )

    print("\n" + "=" * 80)
    print("ROOT CAUSE ANALYSIS RESULTS")
    print("=" * 80)

    print(
        "\nTotal candidates inspected:",
        result["total_candidates_inspected"],
    )

    print(
        "Total hypotheses generated:",
        result["total_hypotheses"],
    )

    print("\nBEST ROOT CAUSE HYPOTHESIS")
    print("-" * 80)

    pprint(
        result["best_hypothesis"],
        sort_dicts=False,
    )

    print("\nALL RANKED HYPOTHESES")
    print("-" * 80)

    for index, hypothesis in enumerate(
        result["hypotheses"],
        start=1,
    ):

        print(f"\nRank {index}")
        print("Function:", hypothesis["suspected_function"])
        print("File:", hypothesis["file_path"])
        print("Confidence:", hypothesis["confidence"])
        print("Hypothesis:", hypothesis["hypothesis"])

        print("\nSupporting evidence:")

        for evidence in hypothesis["supporting_evidence"]:
            print(
                f"  - [{evidence['type']}] "
                f"{evidence['description']}"
            )

        print("\nMissing evidence:")

        for item in hypothesis["missing_evidence"]:
            print("  -", item)

        print("-" * 80)

    print("\nANALYSIS NOTES")

    for note in result["analysis_notes"]:
        print("-", note)

    print("\nROOT CAUSE ANALYSIS COMPLETED!")


if __name__ == "__main__":
    main()
