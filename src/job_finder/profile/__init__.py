"""job_finder/profile — The master profile: its model, file, tables and import.

- :mod:`.model`: what a profile is; pure, validated values.
- :mod:`.ids`: ID formats, and numbering new roles and items.
- :mod:`.yaml_file`: the YAML file the user edits.
- :mod:`.tables` and :mod:`.repository`: the profile in Postgres.
- :mod:`.changes`: what an import would change; pure.
- :mod:`.importer`: the import and export flows that tie these together.
- :mod:`.graph`: walking skill relations in Postgres, for matching.

See docs/profile_model.md for the model and docs/profile_guide.md for the
authoring workflow.
"""
