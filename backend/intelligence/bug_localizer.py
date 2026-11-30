from pathlib import Path
from backend.intelligence.bug_report_analyzer import analyze_bug_report
from backend.intelligence.hybrid_retriever import HybridCodeRetriever

class BugLocalizer:
    def __init__(self, hybrid_retriever = None):
        self.retriever = hybrid_retriever or HybridCodeRetriever()

    @staticmethod
    def normalize_path(path):
        return str(path).replace("\\","/").lower().strip("/")

    def calculate_evidence(self, candidate, bug_analysis):
        searchable_text = candidate.get("source_code","").lower()
        file_path = self.normalize_path(candidate.get("file_path",""))

        evidence = {
            "retrieval": candidate.get("hybrid_score",0.0),
            "file_match": 0.0,
            "exception_match": 0.0,
            "keyword_match": 0.0,
            "line_match": 0.0
        }

        reported_paths = bug_analysis.get("file_path", [])
        for reported_path in reported_paths:
            normalized_reported_path = self.normalize_path(reported_path)

            if(
                normalized_reported_path in file_path or file_path.endswith(normalized_reported_path)
            ):
                evidence["file_match"] = 1.0
                break 
        exception_types = bug_analysis.get("exception_types",[])

        for exception_type in exception_types:
            if exception_type.lower() in searchable_text:
                evidence['exception_match'] = 1.0
                break 
        keywords = set(keyword.lower() for keyword in bug_analysis.get("keywords", []) if keyword.strip())

        matched_keywords = [keyword for keyword in keywords if keyword in searchable_text]

        if keywords:
            evidence['keyword_match'] = (len(matched_keywords)/len(keywords))

        reported_lines = bug_analysis.get("line_numbers", [])

        start_line = candidate.get("start_line")
        end_line = candidate.get("end_line")

        if start_line is not None and end_line is not None:
            for line_number in reported_lines:
                if start_line <= line_number <= end_line:
                    evidence["line_match"] = 1.0
                    break
        return evidence, matched_keywords

    def calculate_bug_score(self, evidence):

        score = (
            0.50 * evidence["retrieval"]
            + 0.15 * evidence["file_match"]
            + 0.15 * evidence["exception_match"]
            + 0.15 * evidence["keyword_match"]
            + 0.05 * evidence["line_match"]
        )

        return round(score, 4)

    def localize_bug(self, bug_report, code_documents, top_k=10):

        if not isinstance(bug_report, str) or not bug_report.strip():
            raise ValueError("Bug report cannot be empty.")

        if not code_documents:
            return {
                "bug_report_analysis": {},
                "total_candidates": 0,
                "ranked_candidates": []
            }

        # Step 1: Analyze the bug report.
        bug_analysis = analyze_bug_report(bug_report)

        # Step 2: Retrieve relevant functions.
        retrieval_output = self.retriever.retrieve_relevant_functions(
            bug_report=bug_report,
            code_documents=code_documents,
            top_k=top_k
        )

        # Step 3: Calculate evidence and bug-likelihood scores.
        ranked_candidates = []

        for candidate in retrieval_output["results"]:

            evidence, matched_keywords = self.calculate_evidence(
                candidate,
                bug_analysis
            )

            bug_score = self.calculate_bug_score(evidence)

            ranked_candidates.append({
                **candidate,
                "bug_score": bug_score,
                "evidence": evidence,
                "matched_keywords": matched_keywords
            })

        # Step 4: Rank candidates by bug-likelihood score.
        ranked_candidates.sort(
            key=lambda candidate: candidate["bug_score"],
            reverse=True
        )

        return {
            "bug_report_analysis": bug_analysis,
            "total_candidates": len(ranked_candidates),
            "ranked_candidates": ranked_candidates
        }
