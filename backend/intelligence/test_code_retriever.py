
from backend.intelligence.code_document_extractor import (
    extract_code_documents
)

from backend.intelligence.code_retriever import (
    retrieve_relevant_functions
)


REPO_PATH = r"D:\Repomedic"

bug_report = """
The repository scanner is failing to discover Python files
inside the project directories. The scan_python_files function
is returning an incorrect list of file paths.
"""


# Extract function documents
extraction_result = extract_code_documents(REPO_PATH)

code_documents = extraction_result["documents"]


# Retrieve relevant functions
retrieval_result = retrieve_relevant_functions(
    bug_report=bug_report,
    code_documents=code_documents,
    top_k=5
)


print("\n========== REPOMEDIC CODE RETRIEVAL ==========\n")

print("Total documents:", retrieval_result["total_documents"])

print("\n---------- RANKED FUNCTIONS ----------\n")

for rank, result in enumerate(retrieval_result["results"], start=1):

    print(f"Rank: {rank}")
    print("Function:", result["qualified_name"])
    print("File:", result["file_path"])

    print(
        "Lines:",
        result["start_line"],
        "-",
        result["end_line"]
    )

    print("Similarity:", result["similarity_score"])
    print("--------------------------------------")

print("\n=============================================\n")
