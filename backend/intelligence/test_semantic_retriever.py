
from pathlib import Path

from backend.intelligence.code_document_extractor import extract_code_documents
from backend.intelligence.semantic_retriever import SemanticCodeRetriever


def test_semantic_retrieval():

    repo_path = Path(__file__).resolve().parents[2]

    print("\nExtracting code documents...")
    extraction = extract_code_documents(repo_path)

    code_documents = [
        document
        for document in extraction["documents"]
        if not document["file_path"].endswith(
            "test_semantic_retriever.py"
        )
    ]

    print(f"Total documents: {len(code_documents)}")

    # Create retriever
    retriever = SemanticCodeRetriever()

    # TEST 1: Initial indexing
    print("\n========== TEST 1: INITIAL INDEXING ==========")

    retriever.index_code_documents(code_documents)

    original_fingerprint = retriever.repository_fingerprint

    # TEST 2: Unchanged repository
    print("\n========== TEST 2: UNCHANGED REPOSITORY ==========")

    retriever.retrieve_relevant_functions(
        bug_report="The repository scanner is not ignoring virtual environments.",
        code_documents=code_documents
    )

    assert retriever.repository_fingerprint == original_fingerprint

    # TEST 3: Modified repository
    print("\n========== TEST 3: MODIFIED REPOSITORY ==========")

    modified_documents = [document.copy() for document in code_documents]

    modified_documents[0]["searchable_text"] += " simulated code modification"

    retriever.retrieve_relevant_functions(
        bug_report="The repository scanner is not ignoring virtual environments.",
        code_documents=modified_documents
    )

    assert retriever.repository_fingerprint != original_fingerprint

    print("\nALL CACHE INVALIDATION TESTS PASSED!")

    

    # Index the repository only once
    retriever.index_code_documents(code_documents)

    bug_reports = [
        (
            "The code document extractor fails to identify nested "
            "functions correctly. Parent functions are incorrectly "
            "including variables and function calls from child functions."
        ),
        (
            "The repository scanner is not ignoring virtual environment "
            "directories and is including unnecessary Python files."
        )
    ]

    for index, bug_report in enumerate(bug_reports, start=1):

        print(f"\n========== BUG REPORT {index} ==========")
        print(bug_report)

        result = retriever.retrieve_relevant_functions(
            bug_report=bug_report,
            top_k=5
        )

        print("\nRelevant functions:")

        for rank, item in enumerate(result["results"], start=1):
            print(f"\nRank: {rank}")
            print(f"Function: {item['qualified_name']}")
            print(f"Similarity: {item['similarity_score']}")

    print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    test_semantic_retrieval()
