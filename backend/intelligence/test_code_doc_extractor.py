import json
from backend.intelligence.code_document_extractor import extract_code_documents

REPO_PATH = r"D:\Repomedic"

result = extract_code_documents(REPO_PATH)
print("\n===========CODE DOCUMENT EXTRACTOR===============\n")
print("Total documents:", result["total_documents"])
print("Parse failures:", len(result['parse_failures']))

for document in result["documents"][:3]:
    print("\nFunction:", document["function_name"])
    print("File:", document["file_path"])
    print("Parameters:", document["parameters"])
    print("Calls:", document["function_calls"])
    print("Lines:", document["start_line"], "-", document["end_line"])
    print("Searchable text:", document["searchable_text"][:500])
print("\n==================================================")

