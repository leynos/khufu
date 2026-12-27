"""Resolve the packaged workflow instructions for the skill-path command.

The wheel installs SKILL.md beside this module in khufu/skills. Return its
absolute path to khufu.console so a separate reader can open the instructions
after the process exits, independently of the caller's working directory.
"""

from pathlib import Path


def skill_path() -> Path:
    """Locate a durable file that another process can open after CLI exit.

    Returns
    -------
    Path
        Absolute path to the packaged workflow skill.

    Raises
    ------
    FileNotFoundError
        The installation lacks the workflow file.

    Examples
    --------
    >>> skill_path().name
    'SKILL.md'
    """
    path = Path(__file__).resolve().with_name("SKILL.md")
    if not path.is_file():
        msg = "Workflow skill is missing"
        raise FileNotFoundError(msg)
    return path
