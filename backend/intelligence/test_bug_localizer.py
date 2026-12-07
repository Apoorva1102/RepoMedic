
from pathlib import Path

from backend.intelligence.code_document_extractor import extract_code_documents
from backend.intelligence.bug_localizer import BugLocalizer


def is_production_code(document):

    file_path = Path(document["file_path"])
    normalized_path = file_path.as_posix().lower()
    if file_path.name.startswith("test_"):
        return False
    
    if any(part.lower() in {"test","tests"} for part in file_path.parts):
        return False 
    
    excluded_files = {"backend/intelligence/bug_localizer.py"}
    if normalized_path in excluded_files:
        return False

    return True


def main():

    repo_path = Path(__file__).resolve().parents[2]

    print("Extracting code documents...")

    extraction = extract_code_documents(repo_path)

    code_documents = [
        document
        for document in extraction["documents"]
        if is_production_code(document)
    ]

    print(f"Production code documents: {len(code_documents)}")

    bug_report = """
    Nested functions are incorrectly including variables and
    function calls from their child functions.
    """

    print("\nInitializing Bug Localizer...")

    localizer = BugLocalizer()

    print("\nRunning bug localization...")

    result = localizer.localize_bug(
        bug_report=bug_report,
        code_documents=code_documents,
        repo_path=repo_path,
        top_k=10
    )

    print("\n" + "=" * 80)
    print("BUG LOCALIZATION RESULTS")
    print("=" * 80)

    print("\nBug report analysis:")
    print(result["bug_report_analysis"])

    print("\nCall graph summary:")
    print(result["call_graph_summary"])

    print("\nRanked suspicious functions:\n")

    for rank, candidate in enumerate(
        result["ranked_candidates"],
        start=1
    ):

        print(f"Rank {rank}: {candidate['qualified_name']}")
        print(f"File: {candidate['file_path']}")
        print(
            f"Lines: {candidate['start_line']}-"
            f"{candidate['end_line']}"
        )

        print(f"Bug score: {candidate['bug_score']:.4f}")
        print(
            f"Structural score: "
            f"{candidate['structural_score']:.4f}"
        )
        print(f"Final score: {candidate['final_score']:.4f}")

        print("\nEvidence:")

        for signal, score in candidate["evidence"].items():
            print(f"  {signal}: {score:.4f}")

        print(f"Matched keywords: {candidate['matched_keywords']}")

        print(f"Callers: {candidate['graph_evidence']['callers']}")
        print(f"Callees: {candidate['graph_evidence']['callees']}")

        print("-" * 80)


if __name__ == "__main__":
    main()
