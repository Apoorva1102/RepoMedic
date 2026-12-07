
from backend.intelligence.bug_report_analyzer import analyze_bug_report
from backend.intelligence.hybrid_retriever import HybridCodeRetriever
from backend.analysis.call_graph_analyzer import analyze_call_graph


class BugLocalizer:

    def __init__(self, hybrid_retriever=None):
        self.retriever = hybrid_retriever or HybridCodeRetriever()

    @staticmethod
    def normalize_path(path):
        return str(path).replace("\\", "/").lower().strip("/")

    def calculate_evidence(self, candidate, bug_analysis):

        searchable_text = candidate.get("source_code", "").lower()
        file_path = self.normalize_path(candidate.get("file_path", ""))

        evidence = {
            "retrieval": candidate.get("hybrid_score", 0.0),
            "file_match": 0.0,
            "exception_match": 0.0,
            "keyword_match": 0.0,
            "line_match": 0.0
        }

        # File path evidence
        for reported_path in bug_analysis.get("file_paths", []):

            normalized_path = self.normalize_path(reported_path)

            if (
                normalized_path in file_path
                or file_path.endswith(normalized_path)
            ):
                evidence["file_match"] = 1.0
                break

        # Exception evidence
        for exception_type in bug_analysis.get("exception_types", []):

            if exception_type.lower() in searchable_text:
                evidence["exception_match"] = 1.0
                break

        # Keyword evidence
        keywords = set(
            keyword.lower()
            for keyword in bug_analysis.get("keywords", [])
            if keyword.strip()
        )

        matched_keywords = [
            keyword for keyword in keywords
            if keyword in searchable_text
        ]

        if keywords:
            evidence["keyword_match"] = (
                len(matched_keywords) / len(keywords)
            )

        # Line number evidence
        start_line = candidate.get("start_line")
        end_line = candidate.get("end_line")

        if start_line is not None and end_line is not None:

            for line_number in bug_analysis.get("line_numbers", []):

                if start_line <= line_number <= end_line:
                    evidence["line_match"] = 1.0
                    break

        return evidence, matched_keywords

    @staticmethod
    def calculate_bug_score(evidence):

        return round(
            0.50 * evidence["retrieval"]
            + 0.15 * evidence["file_match"]
            + 0.15 * evidence["exception_match"]
            + 0.15 * evidence["keyword_match"]
            + 0.05 * evidence["line_match"],
            4
        )

    @staticmethod
    def calculate_graph_evidence(candidate, call_graph):

        candidate_name = candidate["qualified_name"]

        callers = []
        callees = call_graph.get(candidate_name, [])

        for caller, dependencies in call_graph.items():

            if candidate_name in dependencies:
                callers.append(caller)

        return {
            "callers": callers,
            "callees": callees,
            "caller_count": len(callers),
            "callee_count": len(callees)
        }

    @staticmethod
    def calculate_structural_score(
        graph_evidence,
        suspicious_functions
    ):

        connected_functions = (
            set(graph_evidence["callers"])
            | set(graph_evidence["callees"])
        )

        if not suspicious_functions:
            return 0.0

        matched_connections = (
            connected_functions & suspicious_functions
        )

        return round(
            len(matched_connections) / len(suspicious_functions),
            4
        )

    def localize_bug(
        self,
        bug_report,
        code_documents,
        repo_path,
        top_k=10
    ):

        if not isinstance(bug_report, str) or not bug_report.strip():
            raise ValueError("Bug report cannot be empty.")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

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

        # Step 3: Build repository call graph.
        graph_output = analyze_call_graph(repo_path)
        call_graph = graph_output["call_graph"]

        # Step 4: Calculate initial bug scores.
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

        # Step 5: Identify retrieved suspicious candidates.
        suspicious_functions = {
            candidate["qualified_name"]
            for candidate in ranked_candidates
        }

        # Step 6: Calculate structural evidence.
        for candidate in ranked_candidates:

            graph_evidence = self.calculate_graph_evidence(
                candidate,
                call_graph
            )

            other_suspicious_functions = (
                suspicious_functions - {candidate["qualified_name"]}
            )

            structural_score = self.calculate_structural_score(
                graph_evidence,
                other_suspicious_functions
            )

            candidate["graph_evidence"] = graph_evidence
            candidate["structural_score"] = structural_score

            candidate["final_score"] = round(
                0.80 * bug_score if False else
                0.80 * candidate["bug_score"]
                + 0.20 * structural_score,
                4
            )

        # Step 7: Rank candidates.
        ranked_candidates.sort(
            key=lambda candidate: candidate["final_score"],
            reverse=True
        )

        return {
            "bug_report_analysis": bug_analysis,
            "total_candidates": len(ranked_candidates),
            "call_graph_summary": {
                "total_functions": graph_output["total_functions"],
                "total_calls": graph_output["total_calls"],
                "resolved_calls": graph_output["resolved_calls"],
                "unresolved_calls": graph_output["unresolved_calls"]
            },
            "ranked_candidates": ranked_candidates
        }
