"""Guardian consent text, versioned (AUTH-06). Bump CONSENT_VERSION whenever the text changes;
guardians must then accept again before starting a student session.

This is an authored placeholder for a synthetic-data test build, not legal text. See
docs/research/dpdp.md for the obligations a real consent flow must meet.
"""

CONSENT_VERSION = "2026-11-27.v1"

CONSENT_TEXT = (
    "BoloGuru is a test build. Child profiles must be synthetic: do not enter a real child's "
    "name or details. I agree that BoloGuru may store the synthetic profile, schedule and "
    "learning progress I create, only to run and test tutoring sessions. I can delete a "
    "profile and all of its data at any time."
)
