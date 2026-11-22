for document in result["documents"][:3]:
    print("\nFunction:", document["function_name"])
    print("File:", document["file_path"])
    print("Parameters:", document["parameters"])
    print("Calls:", document["function_calls"])
    print("Lines:", document["start_line"], "-", document["end_line"])
    print("Searchable text:", document["searchable_text"][:500])