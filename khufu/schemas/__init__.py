"""Hold versioned schemas for Khufu's bounded machine contracts.

The protocol and CLI use these schemas at serialization boundaries. Keep the
schema definitions independent of application execution, concrete adapters
and terminal rendering. ``tests/import_boundaries.py`` checks package imports.
"""
