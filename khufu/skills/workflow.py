"""Locate workflow instructions beside the installed Python package."""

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
