import os
import re

def apply_transformations(source_code: str) -> tuple[str, list]:
    """Apply automated ABAP modernization transformations. Returns (migrated_code, change_log)."""
    code = source_code
    changes = []

    # Rule 1: MOVE X TO Y. → Y = X.
    pattern = re.compile(r'\bMOVE\s+(\S+)\s+TO\s+(\S+)\.', re.IGNORECASE)
    matches = pattern.findall(code)
    if matches:
        code = pattern.sub(lambda m: f"{m.group(2)} = {m.group(1)}.", code)
        changes.append(f"[S4H_003] Converted {len(matches)} MOVE statement(s) to assignment operator (=)")

    # Rule 2: ADD X TO Y. → Y = Y + X.
    pattern2 = re.compile(r'\bADD\s+(\S+)\s+TO\s+(\S+)\.', re.IGNORECASE)
    matches2 = pattern2.findall(code)
    if matches2:
        code = pattern2.sub(lambda m: f"{m.group(2)} = {m.group(2)} + {m.group(1)}.", code)
        changes.append(f"[S4H_005] Converted {len(matches2)} ADD statement(s) to += style")

    # Rule 3: Flag SELECT * with TODO comment
    pattern3 = re.compile(r'(SELECT\s+\*)', re.IGNORECASE)
    if pattern3.search(code):
        count = len(pattern3.findall(code))
        code = pattern3.sub(r'* TODO(S4H_001): Replace SELECT * with explicit field list\n    \1', code)
        changes.append(f"[S4H_001] Flagged {count} SELECT * occurrence(s) for manual field-list replacement")

    # Rule 4: Flag CALL FUNCTION IN BACKGROUND TASK with TODO
    pattern4 = re.compile(r'(CALL FUNCTION.*IN BACKGROUND TASK)', re.IGNORECASE)
    if pattern4.search(code):
        count = len(pattern4.findall(code))
        code = pattern4.sub(r'* TODO(S4H_002): Replace with BGMC or aRFC\n    \1', code)
        changes.append(f"[S4H_002] Flagged {count} CALL FUNCTION IN BACKGROUND TASK for manual replacement")

    # Rule 5: Flag WRITE statements
    pattern5 = re.compile(r'(WRITE\s*:)', re.IGNORECASE)
    if pattern5.search(code):
        count = len(pattern5.findall(code))
        code = pattern5.sub(r'* TODO(S4H_006): Replace WRITE with ALV/SALV framework\n    \1', code)
        changes.append(f"[S4H_006] Flagged {count} WRITE statement(s) for UI framework replacement")

    return code, changes
