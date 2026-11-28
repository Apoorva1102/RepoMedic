from pathlib import Path 
from backend.intelligence.code_document_extractor import extract_code_documents
from backend.intelligence.code_retriever import retrieve_relevant_functions

def evaluate_retrieval():
    repo_path = Path(__file__).resolve().parents[2]
    extraction = extract_code_documents(repo_path)
    code_documents = [document for document in extraction["documents"]
    if not document["file_path"].endswith("test_code_retrieval_evaulation.py")
]

    test_cases = [{
        "name": "Repository scanner bug",
        "report": (
            "The repository scanner is including Python files from virtual environments and cache directories. These directories should be ignored."
        ),
        "expected": "backend.ingestion.repository_scanner.scan_python_files"
    },
     {
            "name": "AST parsing bug",
            "report": (
                "Python source files are not being parsed correctly. "
                "The parser fails to extract imports, function definitions, "
                "and function calls from source code."
            ),
            "expected": "backend.analysis.ast_parser.parse_python_file"
        },
        {
            "name": "Dependency analysis bug",
            "report": (
                "Internal imports between Python modules are not being "
                "resolved, so the repository dependency graph is incomplete."
            ),
            "expected": "backend.analysis.dependency_analyzer.analyze_dependencies"
        },
        {
            "name": "Repository metadata bug",
            "report": (
                "Repository statistics are incorrect. Configuration files, "
                "directory counts, and file extensions are not being "
                "identified properly."
            ),
            "expected": "backend.ingestion.metadata_extractor.extract_repository_metadata"
        }
    ]

    precision_scores = []
    recall_scores = []
    reciprocal_ranks = []

    k=5

    print("\n================ RETRIEVAL EVALUATION =============\n")
    total = len(test_cases)
    for case in test_cases:
        result = retrieve_relevant_functions(
            bug_report=case["report"],
            code_documents=code_documents,
            top_k=k
        )
        ranked_results = result["results"]
        ranked_names = [
            item["qualified_name"] for item in ranked_results
        ]

        expected = case['expected']
        found = expected in ranked_names
        precision = 1/k if found else 0
        recall = 1.0 if found else 0.0

        if found: 
            rank = ranked_names.index(expected)+1 
            reciprocal_rank = 1/rank 
        else: 
            rank = None
            reciprocal_rank = 0.0
        precision_scores.append(precision)
        recall_scores.append(recall)
        reciprocal_ranks.append(1 / rank if rank is not None else 0.0)


        print(f"Test: {case['name']}")
        print(f"Expected: {expected}")
        print(f"Retrieved: {ranked_names}")
        print(f"Found: {found}")
        print(f"Rank: {rank}")
        print("-" * 50)
     
    
    mrr = sum(reciprocal_ranks) / total

    print("\n=========== EVALUATION METRICS ===========")
    print(f"Precision@{k}: {sum(precision_scores)/total:.4f}")
    print(f"Recall@{k}: {sum(recall_scores)/total:.4f}")
    print(f"MRR: {sum(reciprocal_ranks)/total:.4f}")
    print("\n==========================================")

if __name__ == "__main__":
    evaluate_retrieval()