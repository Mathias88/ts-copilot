import re
from typing import Optional


_SELECT_ONLY = re.compile(r"^\s*SELECT\b", re.IGNORECASE)
_MALICIOUS_PATTERNS = [
    re.compile(r"--\s*$", re.MULTILINE),
    re.compile(r"/\*.*?\*/", re.DOTALL),
    re.compile(r"OR\s+1\s*=\s*1", re.IGNORECASE),
    re.compile(r"UNION\s+(ALL\s+)?SELECT", re.IGNORECASE),
    re.compile(r";\s*DROP\b", re.IGNORECASE),
    re.compile(r";\s*INSERT\b", re.IGNORECASE),
    re.compile(r";\s*UPDATE\b", re.IGNORECASE),
    re.compile(r";\s*DELETE\b", re.IGNORECASE),
    re.compile(r";\s*ALTER\b", re.IGNORECASE),
    re.compile(r";\s*CREATE\b", re.IGNORECASE),
    re.compile(r";\s*TRUNCATE\b", re.IGNORECASE),
    re.compile(r"EXEC\b", re.IGNORECASE),
    re.compile(r"xp_cmdshell", re.IGNORECASE),
    re.compile(r"INTO\s+OUTFILE", re.IGNORECASE),
    re.compile(r"LOAD\s+FILE", re.IGNORECASE),
    re.compile(r"INFORMATION_SCHEMA", re.IGNORECASE),
]


def validate_sql(sql: str) -> bool:
    if not isinstance(sql, str) or not sql.strip():
        return False

    if not _SELECT_ONLY.match(sql):
        return False

    for pattern in _MALICIOUS_PATTERNS:
        if pattern.search(sql):
            return False

    return True
