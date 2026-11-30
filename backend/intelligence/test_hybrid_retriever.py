
from pathlib import Path

from backend.intelligence.code_document_extractor import (
    extract_code_documents
)
from backend.intelligence.hybrid_retriever import HybridCodeRetriever


def is_production_code(document):
    """
    Exclude test files from the retrieval corpus
    to avoid evaluation leakage.
    """
    file_path = Path(document["file_path"])

    if file_path.name.startswith("test_"):
        return False

    if any(
        part.lower() in {"test", "tests"}
        for part in file_path.parts
    ):
        return False

    return True


def print_results(title, results):
    print(f"\n{title}")
    print("-" * 90)

    if not results:
        print("No relevant functions found.")
        return

    for rank, item in enumerate(results, start=1):
        print(
            f"Rank {rank}: {item['qualified_name']}\n"
            f"  File: {item['file_path']}\n"
            f"  Score: {item['score']:.6f}"
        )



def evaluate_bug_report(
    retriever,
    bug_report,
    code_documents,
    expected_function
):
    print("\n" + "=" * 100)
    print("BUG REPORT")
    print("=" * 100)
    print(bug_report)

    # Check whether the expected function exists in the corpus.
    document_names = {
        document["qualified_name"]
        for document in code_documents
    }

    print("\nEXPECTED FUNCTION IN CORPUS:", 
          expected_function in document_names)
    print("\nTARGET DOCUMENT CONTENT")
    print("-" * 90)

    target_document = next(
    (
        document
        for document in code_documents
        if document["qualified_name"] == expected_function
    ),
    None
)

    if target_document:
        print("Function:", target_document["qualified_name"])
        print("File:", target_document["file_path"])
        print("Lines:", target_document["start_line"],
          "-", target_document["end_line"])

        print("\nIdentifiers:")
        print(target_document.get("identifiers", []))

        print("\nFunction calls:")
        print(target_document.get("function_calls", []))

        print("\nSearchable text:")
        print(target_document["searchable_text"])
    else:
        print("Target document not found!")


    print("\nRELATED FUNCTION DOCUMENTS")
    print("-"*90)

    related_functions = [
        "FunctionContentVisitor.visit_FunctionDef",
        "FunctionContentVisitor.visit_AsyncFunctionDef",
        "FunctionContentVisitor.visit_ClassDef",
        "FunctionDocumentVisitor._process_function"
    ]
    for function_name in related_functions:
        document = next((doc for doc in code_documents if doc['qualified_name'].endswith(function_name)), None
        )
        if document:
            print(f"\nFunction: {document['qualified_name']}")
            print(f"File: {document['file_path']}")
            print(f"Lines: {document['start_line']}-{document['end_line']}")
            print("Identifiers:", document["identifiers"])
            print("Calls:", document["function_calls"])
            print("Source:")
            print(document["source_code"])
        else:
            print(f"\nNot found: {function_name}")

    # Get complete TF-IDF ranking.
    tfidf_results = retriever.retrieve_tfidf_results(
        bug_report,
        code_documents
    )

    # Get complete semantic ranking.
    semantic_results = (
        retriever.semantic_retriever.retrieve_relevant_functions(
            bug_report=bug_report,
            code_documents=code_documents,
            top_k=len(code_documents)
        )["results"]
    )

    # Get complete weighted hybrid ranking.
    weighted_output = retriever.retrieve_relevant_functions(
        bug_report=bug_report,
        code_documents=code_documents,
        top_k=len(code_documents)
    )

    weighted_results = weighted_output["results"]

    # Generate RRF scores.
    rrf_scores = retriever.reciprocal_rank_fusion(
        tfidf_results=tfidf_results,
        semantic_results=semantic_results
    )

    print("\nRRF DEBUG INFORMATION")
    print("-"*90)

    print("TF-IDF result count:", len(tfidf_results))
    print("Semantic result count: " , len(semantic_results))
    print("RRF score count:", len(rrf_scores))
    print(
    "Expected function in semantic results:",
    any(
        item["qualified_name"] == expected_function
        for item in semantic_results
    ))
    print(
    "Expected function in RRF scores:",
    expected_function in rrf_scores
)

    if expected_function in rrf_scores:
        print(
            "Expected function RRF score:",
            rrf_scores[expected_function])


    documents_by_name = {
        document["qualified_name"]: document
        for document in code_documents
    }

    rrf_results = []

    for qualified_name, score in rrf_scores.items():
        document = documents_by_name.get(qualified_name)

        if document is None:
            continue

        rrf_results.append({
            "qualified_name": qualified_name,
            "file_path": document["file_path"],
            "score": score
        })

    rrf_results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    # Helper to find the rank of a function.
    def find_rank(results, function_name):
        for rank, item in enumerate(results, start=1):
            if item["qualified_name"] == function_name:
                return rank
        return None

    # Find expected function's rank in every retrieval method.
    tfidf_rank = find_rank(tfidf_results, expected_function)
    semantic_rank = find_rank(semantic_results, expected_function)
    weighted_rank = find_rank(weighted_results, expected_function)
    rrf_rank = find_rank(rrf_results, expected_function)

    print("\nEXPECTED FUNCTION RANKS")
    print("-" * 90)
    print(f"TF-IDF Rank:       {tfidf_rank or 'Not retrieved'}")
    print(f"Semantic Rank:     {semantic_rank or 'Not retrieved'}")
    print(f"Weighted Rank:     {weighted_rank or 'Not retrieved'}")
    print(f"RRF Rank:          {rrf_rank or 'Not retrieved'}")

    # Print top 10 from each retrieval strategy.
    def print_top_results(title, results, score_key):
        print(f"\n{title}")
        print("-" * 90)

        for rank, item in enumerate(results[:10], start=1):
            score = item.get(score_key)

            if score is None:
                score = item.get("similarity_score", item.get("score", 0))

            print(
                f"{rank}. {item['qualified_name']} "
                f"| Score: {score:.6f}"
            )

    print_top_results(
        "TF-IDF TOP 10",
        tfidf_results,
        "similarity_score"
    )

    print_top_results(
        "SEMANTIC TOP 10",
        semantic_results,
        "similarity_score"
    )

    print_top_results(
        "WEIGHTED HYBRID TOP 10",
        weighted_results,
        "hybrid_score"
    )

    print_top_results(
        "RRF TOP 10",
        rrf_results,
        "score"
    )


def main():
    repo_path = Path(__file__).resolve().parents[2]

    print("Extracting code documents...")

    extraction_result = extract_code_documents(repo_path)

    code_documents = [
        document
        for document in extraction_result["documents"]
        if is_production_code(document)
    ]

    print(f"Total documents: {len(code_documents)}")

    if not code_documents:
        print("No production code documents found.")
        return

    retriever = HybridCodeRetriever()

    test_cases = [
        {
            "bug_report": (
                "Nested functions are incorrectly including "
                "variables and function calls from their child functions."
            ),
            "expected_function": (
                "backend.intelligence.code_document_extractor."
                "FunctionDocumentVisitor._process_function"
            )
        },
        {
            "bug_report": (
                "The repository scanner is not ignoring virtual "
                "environment directories such as venv and .venv."
            ),
            "expected_function": (
                "backend.ingestion.repository_scanner.scan_python_files"
            )
        }
    ]

    for test_case in test_cases:
        evaluate_bug_report(
            retriever=retriever,
            bug_report=test_case["bug_report"],
            code_documents=code_documents,
            expected_function=test_case["expected_function"]
        )


if __name__ == "__main__":
    main()

