import re
STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were",
    "to", "of", "in", "on", "at", "for", "with",
    "and", "or", "but", "when", "while", "after",
    "before", "it", "this", "that", "my", "our",
    "i", "we", "user", "application", "app",
    "tries", "sometimes", "also", "throws",
    "issue", "occurs", "line", "incorrect",
    "function", "functions", "call", "calls",
    "including", "from", "their", "incorrectly",
    "nested", "child"
}

SYMPTOM_CATEGORIES = {
    "authentication" : {"login" , "logout" , "password" , "authentication" , "authorization", "credential", "token", "session"},
    "database" : {"database", "sql", "query", "record", "table","postgresql", "mysql", "sqlite"},
    "network": {"api", "request", "response", "server", "timeout","connection", "endpoint", "http"},
    "file_handling" : {"file", "path", "read", "write", "upload","download", "directory"},
    "performance" : {"slow", "latency", "hang", "freeze","performance", "delay", "timeout"},
    "runtime_failure" : {"crash", "crashes", "crashed", "exception","error", "failure", "failed", "fails"}
}

def normalize_report(report: str) -> str:
    if not isinstance(report, str):
        raise TypeError("Bug report must be a string")
    report = report.strip().lower()
    report = re.sub(r"\s+", ' ',report)
    return report 

def tokenize_report(report: str)->list[str]:
    tokens = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", report)
    return tokens

def extract_keywords(tokens: list[str])->list[str]:
    keywords = [
        token for token in tokens if token not in STOPWORDS and len(token)>2
    ]
    return list(dict.fromkeys(keywords))

def extract_exception_types(report: str) -> list[str]:
    exceptions = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)\b", report, flags = re.IGNORECASE)
    return list(dict.fromkeys(exceptions))

def extract_file_paths(report: str) -> list[str]:
    patterns = [
        r'File ["\']([^"\']+\.py)["\']',
        r'\b(?:[\w.-]+[\\/])*[\w.-]+\.py\b'
    ]
    paths = []
    for pattern in patterns:
        matches = re.findall(pattern , report , flags = re.IGNORECASE)
        paths.extend(matches)
    return list(dict.fromkeys(paths))


def extract_line_numbers(report: str) -> list[int]:
    matches = re.findall(r"\bline\s+(\d+)\b", report, flags = re.IGNORECASE)
    return list(dict.fromkeys(map(int, matches)))

def classify_symptoms(tokens: list[str]) -> list[str]:
    token_set = set(tokens)
    categories = []
    for category, keywords in SYMPTOM_CATEGORIES.items():
        if token_set.intersection(keywords):
            categories.append(category)
    return categories

def analyze_bug_report(report: str) -> dict:
    normalized_report = normalize_report(report)
    tokens = tokenize_report(normalized_report)
    keywords = extract_keywords(tokens)
    exceptions = extract_exception_types(report)
    file_paths = extract_file_paths(report)
    line_numbers = extract_line_numbers(report)
    categories = classify_symptoms(tokens)

    return{
        "original_report" : report,
        "normalized_report" : normalized_report,
        "tokens" : tokens,
        "keywords" : keywords,
        "symptom_categories" : categories,
        "exception_types" : exceptions,
        "file_paths" : file_paths,
        "line_numbers" : line_numbers
    }