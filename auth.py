"""
auth.py
-------
A lightweight email gate, not real authentication.

This checks that the text typed in looks like a valid email address, and
uses it as a key for saving and loading history. It never verifies the
person actually owns that email. There is no password, no confirmation
link, no code sent anywhere. Anyone who knows or guesses an email could
type it in and see that email's saved history.

This is good enough to let one person's own history follow them across
visits on this deployment, which is what was asked for. It is not a
security boundary, and ARCHITECTURE.md says so plainly rather than
implying otherwise.
"""

import re

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


def is_valid_email(email: str) -> bool:
    if not email:
        return False
    email = email.strip()
    if len(email) > 254:
        return False
    return bool(_EMAIL_RE.match(email))


def normalize_email(email: str) -> str:
    return email.strip().lower()
