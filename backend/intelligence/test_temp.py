from backend.intelligence.code_document_extractor import (
    extract_code_documents
)

result = extract_code_documents(".")

for document in result["documents"]:

    if document["file_path"].endswith("temp.py"):

        print("\nFunction:", document["function_name"])
        print("Identifiers:", document["identifiers"])
        print("Calls:", document["function_calls"])