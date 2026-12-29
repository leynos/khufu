"""Resolve the packaged workflow instructions for the skill-path command.

The wheel installs SKILL.md beside this module in khufu/skills. Return its
absolute path to khufu.console so a separate reader can open the instructions
after the process exits, independently of the caller's working directory.
"""

import stat
from pathlib import Path


def skill_path() -> Path:
    """Locate a durable file that another process can open after CLI exit.

    Other filesystem errors propagate so the console can report a fault.

    Returns
    -------
    Path
        Absolute path to the packaged workflow skill.

    Examples
    --------
    >>> skill_path().name
    'SKILL.md'
    """
    return require_skill(Path(__file__).resolve().with_name("SKILL.md"))


def require_skill(path: Path) -> Path:
    """Check a concrete workflow file without masking access errors.

    Returns
    -------
    Path
        The supplied path when it identifies a regular file.

    Raises
    ------
    FileNotFoundError
        The installation lacks the workflow file.
    """
    if not stat.S_ISREG(path.stat().st_mode):
        msg = "Workflow skill is missing"
        raise FileNotFoundError(msg)
    return path
