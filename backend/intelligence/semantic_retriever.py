
import hashlib
import json

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity


class SemanticCodeRetriever:

    def __init__(
        self,
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    ):
        print("Loading semantic embedding model...")
        self.model = SentenceTransformer(model_name)
        print("Semantic embedding model loaded successfully!")

        self.code_embeddings = None
        self.cached_documents = None
        self.repository_fingerprint = None

    def generate_repository_fingerprint(
        self,
        code_documents: list[dict]
    ):

        document_data = []

        for document in code_documents:
            document_data.append({
                "qualified_name": document["qualified_name"],
                "file_path": document["file_path"],
                "source_code": document["source_code"],
                "searchable_text": document["searchable_text"]
            })

        serialized_data = json.dumps(
            document_data,
            sort_keys=True
        )

        fingerprint = hashlib.sha256(
            serialized_data.encode("utf-8")
        ).hexdigest()

        return fingerprint

    def index_code_documents(self, code_documents: list[dict]):

        valid_documents = [
            document
            for document in code_documents
            if document.get("searchable_text", "").strip()
        ]

        if not valid_documents:
            self.code_embeddings = None
            self.cached_documents = None
            self.repository_fingerprint = None
            return

        print("Generating code embeddings...")

        documents = [
            document["searchable_text"]
            for document in valid_documents
        ]

        self.code_embeddings = self.model.encode(
            documents,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False
        )

        self.cached_documents = valid_documents

        self.repository_fingerprint = (
            self.generate_repository_fingerprint(valid_documents)
        )

        print(
            f"Successfully indexed {len(valid_documents)} code documents."
        )

    def retrieve_relevant_functions(
        self,
        bug_report: str,
        code_documents: list[dict] = None,
        top_k: int = 5
    ) -> dict:

        if not isinstance(bug_report, str) or not bug_report.strip():
            raise ValueError("Bug report cannot be empty.")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        if code_documents is not None:

            valid_documents = [
                document
                for document in code_documents
                if document.get("searchable_text", "").strip()
            ]

            new_fingerprint = (
                self.generate_repository_fingerprint(valid_documents)
            )

            if new_fingerprint != self.repository_fingerprint:

                print("\nRepository changes detected!")
                self.index_code_documents(valid_documents)

            else:
                print("\nRepository unchanged. Reusing cached embeddings.")

        if self.code_embeddings is None:
            return {
                "total_documents": 0,
                "results": []
            }

        bug_embedding = self.model.encode(
            [bug_report],
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False
        )

        similarity_scores = cosine_similarity(
            bug_embedding,
            self.code_embeddings
        ).flatten()

        ranked_indices = similarity_scores.argsort()[::-1]

        results = []

        for index in ranked_indices[:top_k]:

            document = self.cached_documents[index]

            results.append({
                "function_name": document["function_name"],
                "qualified_name": document["qualified_name"],
                "file_path": document["file_path"],
                "start_line": document["start_line"],
                "end_line": document["end_line"],
                "similarity_score": round(
                    float(similarity_scores[index]), 4
                ),
                "source_code": document["source_code"]
            })

        return {
            "total_documents": len(self.cached_documents),
            "results": results
        }
