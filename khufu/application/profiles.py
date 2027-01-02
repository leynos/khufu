"""Apply profile policy inside a storage transaction.

Adapters supply the khufu.ports.profiles.ProfileStore used by Profiles.
The service applies each edit and its policy checks inside one storage
transaction so a concurrent writer cannot invalidate the decision.
"""

import dataclasses as dc
import typing as typ

from khufu.domain import profiles as model

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.ports.profiles import ProfileStore


@dc.dataclass(frozen=True, slots=True)
class Profiles:
    """Manage a host's named profiles through a single store."""

    store: ProfileStore

    def names(self) -> tuple[str, ...]:
        """List only public identifiers for discovery and pagination.

        Propagate UnsafeStorageError for invalid storage and OSError for
        other filesystem failures.

        Returns
        -------
        tuple[str, ...]
            Sorted names, for example ("episodic", "ghillie").
        """
        return tuple(sorted(self.store.read()))

    def get(
        self, name: str | None = None, **layers: cabc.Mapping[str, object]
    ) -> model.Effective:
        """Explain the effective profile, e.g. get("local", flags={"cpu": 2}).

        Propagate InvalidProfileError for invalid names or settings and
        MissingProfileError for an absent selection. Reading a selected
        profile may also propagate UnsafeStorageError or OSError.

        Returns
        -------
        model.Effective
            Settings and their source layers.
        """
        selected: model.Settings = {}
        if name is not None:
            key = model.profile_name(name)
            selected = _existing(self.store.read(), key)
        return model.resolve(profile=selected, **layers)

    def create(self, name: str, values: cabc.Mapping[str, object]) -> None:
        """Create a unique record, for example create("local", {"cpu": 2})."""
        key = model.profile_name(name)
        checked = model.settings(values)

        def insert(records: model.Records) -> None:
            """Check uniqueness against the latest committed version.

            Raises
            ------
            ConflictError
                The name is already present.
            """
            if key in records:
                raise model.ConflictError
            records[key] = checked

        self.store.change(insert)

    def update(self, name: str, values: cabc.Mapping[str, object]) -> None:
        """Patch supplied settings, for example update("local", {"cpu": 4}).

        Raises
        ------
        InvalidProfileError
            The change contains no settings.
        """
        key = model.profile_name(name)
        checked = model.settings(values)
        if not checked:
            raise model.InvalidProfileError

        def patch(records: model.Records) -> None:
            """Preserve concurrent edits to unrelated keys."""
            _existing(records, key).update(checked)

        self.store.change(patch, create=False)

    def delete(self, name: str) -> None:
        """Delete a single existing profile, for example delete("local")."""
        key = model.profile_name(name)

        def remove(records: model.Records) -> None:
            """Require an existing name before deleting it."""
            _existing(records, key)
            del records[key]

        self.store.change(remove, create=False)


def _existing(records: model.Records, name: str) -> model.Settings:
    """Find a stored record without including its name in diagnostics.

    Returns
    -------
    model.Settings
        The current settings.

    Raises
    ------
    MissingProfileError
        No record exists for the selected name.
    """
    if name not in records:
        raise model.MissingProfileError
    return records[name]
