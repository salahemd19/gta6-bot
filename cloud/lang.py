"""The content language (config/language.json, "language"; the environment variable VCI_LANG overrides it for tests).

Review verdicts keep two sets of fields: action_fr / hooks_fr (French) and action_en / hooks_en (English). Production reads
the ones of the current language, so a clip reviewed in another language is not producible until it is reviewed again.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config" / "language.json").read_text(encoding="utf-8"))


def code():
    return os.environ.get("VCI_LANG") or CFG["language"]


def s(key, **kw):
    return CFG["strings"][code()][key].format(**kw)


def action(review):
    return str((review or {}).get(f"action_{code()}") or "")


def hooks(review):
    return list((review or {}).get(f"hooks_{code()}") or [])


def tpl(template, key):
    """Template text in the current language (cta_en, badge_en ...), falling back to the base field."""
    return template.get(f"{key}_{code()}") or template.get(key, "")
