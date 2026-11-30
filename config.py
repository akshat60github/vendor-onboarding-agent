"""Central configuration — tune onboarding behaviour without touching the logic."""

# How close the form name and document name must be to count as a match (0-100)
NAME_MATCH_THRESHOLD = 92

# Lower-trust email domains (a warning, not a block)
FREE_EMAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com",
              "rediffmail.com", "yahoo.co.in"}

# Business-impact assumption: manual touch-time per vendor, in minutes
MANUAL_MIN = 35

# Risk scoring: points per FAILED check, by severity (final score capped at 100)
RISK_POINTS = {"hard": 40, "fixable": 15, "warning": 5, "pass": 0}


def risk_band(score):
    if score >= 70:
        return "High", "red"
    if score >= 30:
        return "Medium", "orange"
    return "Low", "green"