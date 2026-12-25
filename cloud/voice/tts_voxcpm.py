"""VoxCPM2 worker (OpenBMB, Apache-2.0): runs in its own Python environment (cloud/narrated.py calls it; copy of the Long-Form worker).

    <venv python> tts_voxcpm.py jobs.json

jobs.json: {"model_dir", "voice_ref", "cfg", "steps", "jobs": [{"text", "seed", "out"}]}
`voice_ref` is a clip VoxCPM2 itself made from a written description (nobody's real voice); it sets the
timbre of every line. It is not used as a prompt to continue from: that leaked stray syllables into the openings.
One wav per job; narrated.py picks the best take. One JSON line per finished job.
"""
import json
import os
import sys

import torch

if not hasattr(torch.jit, "script"):  # removed from recent PyTorch; voxcpm only uses it as an optimiser
    torch.jit.script = lambda f=None, *a, **k: f
import soundfile as sf  # noqa: E402
from voxcpm import VoxCPM  # noqa: E402


def main(path):
    cfg = json.load(open(path, encoding="utf-8"))
    torch.set_num_threads(cfg.get("threads") or os.cpu_count())
    model = VoxCPM.from_pretrained(cfg["model_dir"], load_denoiser=False)
    for job in cfg["jobs"]:
        torch.manual_seed(job["seed"])
        wav = model.generate(text=job["text"], reference_wav_path=cfg["voice_ref"], cfg_value=cfg["cfg"],
                             inference_timesteps=cfg["steps"])
        sf.write(job["out"] + ".tmp.wav", wav, model.tts_model.sample_rate)
        os.replace(job["out"] + ".tmp.wav", job["out"])  # a take is complete or absent
        print(json.dumps({"done": job["out"]}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
