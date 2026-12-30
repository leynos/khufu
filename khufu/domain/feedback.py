"""Share bounded feedback record identities with local file storage."""

import re

MAX_RECORD = 32768
_ID = re.compile(r"feedback_[0-9a-f]{32}")


def valid_id(value: str) -> bool:
    """Check a complete generated identifier.

    Returns
    -------
    bool
        False for a prefix or any filename containing a slash.
    """
    return _ID.fullmatch(value) is not None
