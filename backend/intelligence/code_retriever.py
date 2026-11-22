from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def retrieve_relevant_functions(
        bug_report: str,
        code_documents: list[dict],
        top_k: int=5)-> dict:
    if not bug_report or not bug_report.strip():
        raise ValueError("Bug report cannot be empty")
    if not code_documents:
        return {"total_documents":0, "results":[]}
    if top_k<1:
        raise ValueError("top_k must be atleast 1")
    documents = [document['searchable_text'] for document in code_documents if document.get('searchable_text', "").strip()]

    valid_documents = [document for document in code_documents if document.get('searchable_text', "").strip()]

    if not documents:
        return {"total_documents":0 , "results":[] }

#tfidf
    vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1,2), sublinear_tf=True)
    try:
        document_vectors = vectorizer.fit_transform(documents)
        bug_vector = vectorizer.transform([bug_report])
    except ValueError as error:
        if "empty vocabulary" in str(error).lower():
            return {"total_documents": len(valid_documents), "results": []}
        raise 

    similarity_scores = cosine_similarity(bug_vector, document_vectors).flatten()
    ranked_indices = similarity_scores.argsort()[::-1]
    results = []

    for index in ranked_indices:
        score = float(similarity_scores[index])
        if score<=0:
            continue 
        document = valid_documents[index]
        results.append({
            "function_name": document["function_name"],
            "qualified_name": document["qualified_name"],
            "file_path": document["file_path"],
            "start_line": document["start_line"],
            "end_line": document["end_line"],
            "similarity_score": round(score, 4),
            "source_code": document["source_code"]
        })
        if len(results) >= top_k:
            break 
    return {"total_documents": len(valid_documents) , "results": results}