
from pathlib import Path

from backend.intelligence.code_document_extractor import (
    extract_code_documents
)

from backend.intelligence.hybrid_retriever import (
    HybridCodeRetriever
)


def test_hybrid_retrieval():

    repo_path = Path(__file__).resolve().parents[2]

    print("\nExtracting code documents...")

    extraction = extract_code_documents(repo_path)

    code_documents = [
        document
        for document in extraction["documents"]
        if not document["file_path"].endswith(
            "test_hybrid_retriever.py"
        )
    ]

    print(f"Total documents: {len(code_documents)}")

    retriever = HybridCodeRetriever()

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

        result = retriever.retrieve_relevant_functions(
            bug_report=bug_report,
            code_documents=code_documents,
            top_k=5
        )

        for rank, item in enumerate(result["results"], start=1):

            print(f"\nRank: {rank}")
            print(f"Function: {item['qualified_name']}")
            print(f"TF-IDF: {item['tfidf_score']}")
            print(f"Semantic: {item['semantic_score']}")
            print(f"Hybrid: {item['hybrid_score']}")

    print("\n========== HYBRID RETRIEVAL COMPLETED ==========")


if __name__ == "__main__":
    test_hybrid_retrieval()
