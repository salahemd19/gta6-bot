"""VICECITY INTEL - Long-Form Studio.

An isolated package. It never writes to the Short-Form queue (queue/manifest.json), its status machine
(cloud/states.py), its publishing slots (config/publishing.json) or its databases. It reads a few Short-Form
resources read-only (footage metadata, music library, analytics token helpers) and keeps all of its own state in
config/longform.json, db/longform/ and queue/longform_manifest.json.

    python -m longform.studio --help
"""
