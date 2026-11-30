
from backend.intelligence.code_retriever import (
    retrieve_relevant_functions as retrieve_tfidf
)

from backend.intelligence.semantic_retriever import (
    SemanticCodeRetriever
)


class HybridCodeRetriever:

    def __init__(
        self,
        semantic_retriever=None,
        tfidf_weight=0.4,
        semantic_weight=0.6
    ):

        if tfidf_weight < 0 or semantic_weight < 0:
            raise ValueError("Weights cannot be negative.")

        if tfidf_weight + semantic_weight == 0:
            raise ValueError("At least one weight must be positive.")

        # Normalize weights so they sum to 1
        total_weight = tfidf_weight + semantic_weight

        self.tfidf_weight = tfidf_weight / total_weight
        self.semantic_weight = semantic_weight / total_weight

        # Reuse an existing semantic retriever if supplied
        self.semantic_retriever = (
            semantic_retriever
            if semantic_retriever is not None
            else SemanticCodeRetriever()
        )

    @staticmethod
    def normalize_scores(scores: dict) -> dict:

        if not scores:
            return {}

        min_score = min(scores.values())
        max_score = max(scores.values())

        if max_score == min_score:
            return {
                key: 0.0
                for key in scores
            }

        normalized_scores = {}

        for key, score in scores.items():
            normalized_scores[key] = (
                (score - min_score) / (max_score - min_score)
            )

        return normalized_scores

        

    def retrieve_relevant_functions(
        self,
        bug_report: str,
        code_documents: list[dict],
        top_k: int = 5
    ) -> dict:

        if not isinstance(bug_report, str) or not bug_report.strip():
            raise ValueError("Bug report cannot be empty.")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        if not code_documents:
            return {
                "total_documents": 0,
                "results": []
            }

        # 1. Get TF-IDF retrieval results
        tfidf_result = retrieve_tfidf(
            bug_report=bug_report,
            code_documents=code_documents,
            top_k=len(code_documents)
        )

        # 2. Get semantic retrieval results
        semantic_result = (
            self.semantic_retriever.retrieve_relevant_functions(
                bug_report=bug_report,
                code_documents=code_documents,
                top_k=len(code_documents)
            )
        )

        # 3. Extract scores from both retrievers
        tfidf_scores = {
            item["qualified_name"]: item["similarity_score"]
            for item in tfidf_result["results"]
        }

        semantic_scores = {
            item["qualified_name"]: item["similarity_score"]
            for item in semantic_result["results"]
        }

        # Include zero scores for documents not retrieved by TF-IDF
        all_documents = {
            document["qualified_name"]: document
            for document in code_documents
            if document.get("searchable_text", "").strip()
        }

        complete_tfidf_scores = {
            name: tfidf_scores.get(name, 0.0)
            for name in all_documents
        }

        complete_semantic_scores = {
            name: semantic_scores.get(name, 0.0)
            for name in all_documents
        }

        # 4. Normalize both score distributions
        normalized_tfidf = self.normalize_scores(
            complete_tfidf_scores
        )

        normalized_semantic = self.normalize_scores(
            complete_semantic_scores
        )

        # 5. Calculate the hybrid score
        results = []

        for qualified_name, document in all_documents.items():

            tfidf_score = normalized_tfidf[qualified_name]
            semantic_score = normalized_semantic[qualified_name]

            hybrid_score = (
                self.tfidf_weight * tfidf_score
                + self.semantic_weight * semantic_score
            )

            results.append({
                "function_name": document["function_name"],
                "qualified_name": qualified_name,
                "file_path": document["file_path"],
                "start_line": document["start_line"],
                "end_line": document["end_line"],
                "tfidf_score": round(tfidf_score, 4),
                "semantic_score": round(semantic_score, 4),
                "hybrid_score": round(hybrid_score, 4),
                "source_code": document["source_code"]
            })

        # 6. Sort by hybrid score
        results.sort(
            key=lambda item: item["hybrid_score"],
            reverse=True
        )

        return {
            "total_documents": len(all_documents),
            "results": results[:top_k]
        }
    @staticmethod
    def reciprocal_rank_fusion(
        tfidf_results: list[dict],
        semantic_results: list[dict],
        k: int=60
    )-> dict:

        if k<=0:
            raise ValueError("k must be greater than zero")
        rrf_scores = {}

        for rank,item in enumerate(tfidf_results, start=1):
            name = item["qualified_name"]
            score = 1/(k+rank)
            rrf_scores[name] = (rrf_scores.get(name,0.0)+score)
        for rank,item in enumerate(semantic_results, start=1):
            name=item['qualified_name']
            score = 1/(k+rank)
            rrf_scores[name] = (rrf_scores.get(name, 0.0)+score)

        return rrf_scores

    def retrieve_relevant_functions_rrf(self, bug_report: str, code_documents: list[dict], top_k: int=5)-> dict:
        if not isinstance(bug_report, str) or not bug_report.strip():
            raise ValueError("Bug report cannot be empty.")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        if not code_documents:
            return {"total_documents": 0, "results": []}
        tfidf_output = retrieve_tfidf(
        bug_report,
        code_documents,
        top_k=len(code_documents)
    )
        semantic_output = self.semantic_retriever.retrieve_relevant_functions(
        bug_report,
        code_documents,
        top_k=len(code_documents)
    )
        tfidf_results = tfidf_output["results"]
        semantic_results = semantic_output["results"]

        rrf_scores = self.reciprocal_rank_fusion(
        tfidf_results,
        semantic_results
    )
        tfidf_ranks = {
        item["qualified_name"]: rank
        for rank, item in enumerate(tfidf_results, start=1)
    }
        semantic_ranks = {
        item["qualified_name"]: rank
        for rank, item in enumerate(semantic_results, start=1)
    }
        document_lookup = {
        document["qualified_name"]: document
        for document in code_documents
    }
        ranked_results = []

        for qualified_name, score in rrf_scores.items():

            document = document_lookup.get(qualified_name)

            if document is None:
                continue

            ranked_results.append({
            "function_name": document["function_name"],
            "qualified_name": qualified_name,
            "file_path": document["file_path"],
            "start_line": document["start_line"],
            "end_line": document["end_line"],
            "tfidf_rank": tfidf_ranks.get(qualified_name),
            "semantic_rank": semantic_ranks.get(qualified_name),
            "rrf_score": round(score, 6),
            "source_code": document["source_code"]
        })
        ranked_results.sort(
        key=lambda item: item["rrf_score"],
        reverse=True
    )
        return {
        "total_documents": len(code_documents),
        "results": ranked_results[:top_k]
    }

    def retrieve_tfidf_results(self, bug_report, code_documents):
        return retrieve_tfidf(bug_report=bug_report, code_documents=code_documents, top_k=len(code_documents))['results']