import re

ATC_RULES = [
    {
        "rule_id": "S4H_001",
        "pattern": r"SELECT\s+\*",
        "finding": "SELECT * usage detected — explicit field list required in S/4HANA Cloud",
        "severity": "HIGH",
        "auto_fixable": False
    },
    {
        "rule_id": "S4H_002",
        "pattern": r"CALL FUNCTION.*IN BACKGROUND TASK",
        "finding": "CALL FUNCTION IN BACKGROUND TASK is deprecated — use BGMC or aRFC instead",
        "severity": "HIGH",
        "auto_fixable": False
    },
    {
        "rule_id": "S4H_003",
        "pattern": r"\bMOVE\s+\S+\s+TO\s+\S+",
        "finding": "Obsolete MOVE statement — use assignment operator (=) instead",
        "severity": "MEDIUM",
        "auto_fixable": True
    },
    {
        "rule_id": "S4H_004",
        "pattern": r"MESSAGE\s+['\"].*['\"].*TYPE\s+['\"][EI]['\"]",
        "finding": "Classic MESSAGE statement — use exception classes (CX_*) in S/4HANA",
        "severity": "MEDIUM",
        "auto_fixable": False
    },
    {
        "rule_id": "S4H_005",
        "pattern": r"\bADD\s+\S+\s+TO\s+\S+",
        "finding": "Obsolete ADD statement — use += operator instead",
        "severity": "LOW",
        "auto_fixable": True
    },
    {
        "rule_id": "S4H_006",
        "pattern": r"\bWRITE\s*:",
        "finding": "WRITE statement not supported in S/4HANA Cloud — use ALV or SALV framework",
        "severity": "HIGH",
        "auto_fixable": False
    },
    {
        "rule_id": "S4H_007",
        "pattern": r"FIELD-SYMBOLS\s*:",
        "finding": "FIELD-SYMBOLS usage requires compatibility review for S/4HANA Cloud",
        "severity": "LOW",
        "auto_fixable": False
    },
]

SEVERITY_ORDER = {"HIGH": 3, "MEDIUM": 2, "LOW": 1, "CLEAN": 0}


def run_atc_checks(source_code: str) -> dict:
    findings = []
    for rule in ATC_RULES:
        matches = re.findall(rule["pattern"], source_code, re.IGNORECASE)
        if matches:
            findings.append({
                "rule_id": rule["rule_id"],
                "finding": rule["finding"],
                "severity": rule["severity"],
                "occurrences": len(matches),
                "auto_fixable": rule["auto_fixable"]
            })

    if not findings:
        overall_severity = "CLEAN"
    else:
        max_sev = max(findings, key=lambda f: SEVERITY_ORDER.get(f["severity"], 0))
        overall_severity = max_sev["severity"]

    return {
        "findings": findings,
        "severity": overall_severity,
        "s4hana_compatible": overall_severity not in ("HIGH",),
        "findings_count": len(findings)
    }
