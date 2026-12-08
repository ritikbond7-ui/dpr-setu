"""Check modules — one module per check family.

Plug-in pattern for a new check family:

1. Create ``dprsetu/checks/<name>.py`` with a module docstring stating what
   it checks and the honesty limits of its extraction, a module-level
   ``CHECK = "<check-id>"`` constant, and one entry point::

       def run(corpus: Corpus) -> CheckOutcome: ...

   ``run`` reads only the :class:`~dprsetu.ingest.Corpus`, appends
   :class:`~dprsetu.model.Finding` objects (each must carry at least one
   :class:`~dprsetu.model.Evidence`) to its ``CheckOutcome``, counts what it
   examined in ``outcome.examined``, and — when the data it needs is absent —
   returns ``exercised=False`` with the reason in ``outcome.note`` instead of
   guessing. Shared parsing helpers belong in a ``<name>_data.py`` sibling
   (see ``estimate_data.py`` / ``xcheck_data.py``).
2. Add the module to the ``CHECKS`` list in ``run.py`` (and to
   ``CLAUSE_REFS`` there only if a verified clause exists for the family —
   otherwise findings keep ``clause_ref = None``; never invent a citation).
3. Add a test module under ``tests/`` following the existing pattern.

No registration, discovery or config file is needed beyond step 2.
"""
