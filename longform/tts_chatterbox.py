"""Chatterbox worker: runs in its own Python environment (VICECITY-INTEL/shared/voices/.venv-chatterbox), so PyTorch
and its dependencies never touch the main environment the Shorts pipeline uses.

    <venv python> tts_chatterbox.py jobs.json

jobs.json: {"model_dir": ..., "exaggeration": 0.45, "cfg_weight": 0.5, "voice_ref": null | "ref.wav",
            "jobs": [{"text": ..., "out": ...wav}]}
The model is loaded once for all jobs. Long text is spoken sentence by sentence (Chatterbox drifts on long inputs) and
joined with a short natural pause. Prints one JSON line per finished job.
"""
import json
import re
import sys

import torch
import torchaudio
from chatterbox.tts import ChatterboxTTS


def sentences(text, limit=280):
    out = []
    for s in re.split(r"(?<=[.?!])\s+", text.strip()):
        while len(s) > limit:  # a very long sentence: cut at the last comma or colon before the limit
            cut = max(s.rfind(",", 0, limit), s.rfind(":", 0, limit))
            cut = cut if cut > 40 else limit
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            out.append(s)
    return out


def main(path):
    cfg = json.load(open(path, encoding="utf-8"))
    torch.set_num_threads(max(1, torch.get_num_threads()))
    lang = cfg.get("language", "en")
    if lang == "en":
        model = ChatterboxTTS.from_local(cfg["model_dir"], "cpu")
    else:
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        if lang != "zh":  # the Chinese word splitter downloads a model at start-up; no other language uses it
            from chatterbox.models.tokenizers import tokenizer as tok
            tok.ChineseCangjieConverter._init_segmenter = lambda self: setattr(self, "segmenter", None)
        model = ChatterboxMultilingualTTS.from_local(cfg["model_dir"], "cpu")
    pause = torch.zeros(1, int(model.sr * 0.28))
    for job in cfg["jobs"]:
        parts = []
        for k, s in enumerate(sentences(job["text"])):
            torch.manual_seed(1234 + k)  # the same text always gives the same read
            kw = dict(audio_prompt_path=cfg.get("voice_ref"), exaggeration=cfg.get("exaggeration", 0.45),
                      cfg_weight=cfg.get("cfg_weight", 0.5))
            wav = model.generate(s, **kw) if lang == "en" else model.generate(s, language_id=lang, **kw)
            parts += [wav, pause]
        torchaudio.save(job["out"], torch.cat(parts[:-1], dim=1), model.sr)
        if job.get("tag"):  # marks the wav finished, so an interrupted batch resumes after it
            with open(job["out"] + ".done", "w", encoding="utf-8") as f:
                f.write(job["tag"])
        print(json.dumps({"done": job["out"]}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
