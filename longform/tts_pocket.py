"""Kyutai Pocket TTS worker: runs in its own Python environment (VICECITY-INTEL/shared/voices/.venv-pocket), like the
Chatterbox worker, so its PyTorch never touches the main environment.

    <venv python> tts_pocket.py jobs.json

jobs.json: {"language": "french", "voice": "charles", "jobs": [{"text": ..., "out": ...wav, "tag": ...}]}
`voice` is one of Kyutai's catalog voices (no voice cloning, no account needed). Text is spoken sentence by sentence
and joined with a short pause. Prints one JSON line per finished job.
"""
import json
import re
import sys

import numpy as np
import scipy.io.wavfile
from pocket_tts import TTSModel


def sentences(text):
    return [s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s]


def main(path):
    cfg = json.load(open(path, encoding="utf-8"))
    model = TTSModel.load_model(language=cfg.get("language", "french"))
    voice = model.get_state_for_audio_prompt(cfg["voice"])
    pause = np.zeros(int(model.sample_rate * 0.28), dtype=np.float32)
    for job in cfg["jobs"]:
        parts = []
        for s in sentences(job["text"]):
            parts += [model.generate_audio(voice, s).numpy().astype(np.float32), pause]
        scipy.io.wavfile.write(job["out"], model.sample_rate, np.concatenate(parts[:-1]))
        if job.get("tag"):  # marks the wav finished, so an interrupted batch resumes after it
            with open(job["out"] + ".done", "w", encoding="utf-8") as f:
                f.write(job["tag"])
        print(json.dumps({"done": job["out"]}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
