"""Pinned voice model files (speech recognition and synthesis).

Both models run on the CPU inside ``runtimes/venv-voice`` so the GPU stays free for the
reasoning model. Files are fetched by ``scripts/setup_runtimes.py --voice`` from exact
Hugging Face revisions and verified (SHA-256 for LFS files, the git blob hash for small
text files) before they are used. Nothing here is downloaded silently by the app.

    whisper-small   Systran/faster-whisper-small (CTranslate2 conversion of OpenAI Whisper
                    small, MIT), multilingual, int8 on CPU             ~ 484 MB
    kokoro-82m      onnx-community/Kokoro-82M-v1.0-ONNX (hexgrad Kokoro-82M, Apache-2.0),
                    fp32 ONNX + 21 voice style files                  ~ 336 MB
"""
from __future__ import annotations

from pathlib import Path

from ..core.paths import runtimes_dir

WHISPER = {
    "name": "whisper-small",
    "repo": "Systran/faster-whisper-small",
    "revision": "536b0662742c02347bc0e980a01041f333bce120",
    "files": {
        "model.bin": ("sha256", "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
        "config.json": ("gitblob", "e5047537059bd8f182d9ca64c470201585015187"),
        "tokenizer.json": ("gitblob", "7818adb6de9fa3064d3ff81226fdd675be1f6344"),
        "vocabulary.txt": ("gitblob", "c9074644d9d1205686f16d411564729461324b75"),
    },
}

_VOICES = {
    "am_michael": "1d1f21dd8da39c30705cd4c75d039d265e9bc4a2a93ed09bc9e1b1225eb95ba1",
    "am_fenrir": "c27989f741f7ee34d273a39d8a595cc0837d35f5ced9a29b7cc162614616df43",
    "am_onyx": "da5d135b424164916d75a68ffb4c2abce3d7d5ccc82dd1ee6cf447ce286145e6",
    "am_puck": "fcf73c989033e9233e0b98713eca600c8c74dcc1614b37009d5450ff4a2274a0",
    "am_echo": "3968b92c3c4cd1c4416dbded36c13eaa388a90d5788d02a13e4d781f5f8cf3c3",
    "am_eric": "e8b5be17edd1e3636901ce7598baafe2dc8dd8ff707a0c23bf9e461add7e2832",
    "am_liam": "52403be32fd047c6a44517cb0bcd6b134f2a18baa73e70ef41651e0eab921ade",
    "am_adam": "162b035ed91cfc48b6046982184c645f72edcdd1b82843347f605d7bf7b15716",
    "bm_george": "c4b235a4c1f2cd3b939fed08b899ce9385638b763f7b73a59616c4fc9bd6c9bc",
    "bm_lewis": "b8f671cef828c30e66fdf0b0756a76bba58f6bb3398cbbf27058642acbcedb97",
    "bm_daniel": "6b3194bbceffb746733cbc22c8f593dd44e401a71d53895a2dca891bc595a1e8",
    "bm_fable": "f889083196807b4adb15e9204252165f503b8d33d3982e681c52443c49d798f1",
    "af_heart": "d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b",
    "af_bella": "f69d836209b78eb8c66e75e3cda491e26ea838a3674257e9d4e5703cbaf55c8b",
    "af_nicole": "cd2191ab31b914ed7b318416b0e4440fdf392ddad9106a060819aa600a64f59a",
    "af_sky": "4435255c9744f3f31659e0d714ab7689bf65d9e77ec1cce060f083912614f0b9",
    "bf_emma": "669fe0647f9dd04fcab92f1439a40eeb4c8b4ab1f82e4996fe3d918ce4a63b73",
    "bf_isabella": "3754352c4aaa46d17f27654ab7518d65b62ad6163a0f55a5f4330c2da2c4e94f",
    "pm_alex": "0175c753f59c54e7fd5a995bedef0c5ff2fb67e0043dd3dcb2ae74ec2acbeb2a",
    "pm_santa": "8b012db3185778afe2e45a62cbad69db73021774fe68dda634bcc748a982eede",
    "pf_dora": "3da7b5b2d91847ebf5646f57631af6ececae3c29a89cd300f06edf9aa6cfe9ee",
}

KOKORO = {
    "name": "kokoro-82m",
    "repo": "onnx-community/Kokoro-82M-v1.0-ONNX",
    "revision": "1939ad2a8e416c0acfeecc08a694d14ef25f2231",
    "files": {
        "onnx/model.onnx": ("sha256", "8fbea51ea711f2af382e88c833d9e288c6dc82ce5e98421ea61c058ce21a34cb"),
        **{f"voices/{name}.bin": ("sha256", digest) for name, digest in _VOICES.items()},
    },
}

# voice id -> (label, espeak language). The first letter of a Kokoro voice is its accent:
# a = American English, b = British English, p = Brazilian Portuguese; second letter = f/m.
VOICES = {
    "am_michael": ("Michael (US, male)", "en-us"), "am_fenrir": ("Fenrir (US, male)", "en-us"),
    "am_onyx": ("Onyx (US, male)", "en-us"), "am_puck": ("Puck (US, male)", "en-us"),
    "am_echo": ("Echo (US, male)", "en-us"), "am_eric": ("Eric (US, male)", "en-us"),
    "am_liam": ("Liam (US, male)", "en-us"), "am_adam": ("Adam (US, male)", "en-us"),
    "bm_george": ("George (UK, male)", "en-gb"), "bm_lewis": ("Lewis (UK, male)", "en-gb"),
    "bm_daniel": ("Daniel (UK, male)", "en-gb"), "bm_fable": ("Fable (UK, male)", "en-gb"),
    "af_heart": ("Heart (US, female)", "en-us"), "af_bella": ("Bella (US, female)", "en-us"),
    "af_nicole": ("Nicole (US, female)", "en-us"), "af_sky": ("Sky (US, female)", "en-us"),
    "bf_emma": ("Emma (UK, female)", "en-gb"), "bf_isabella": ("Isabella (UK, female)", "en-gb"),
    "pm_alex": ("Alex (Brazil, male)", "pt-br"), "pm_santa": ("Santa (Brazil, male)", "pt-br"),
    "pf_dora": ("Dora (Brazil, female)", "pt-br"),
}
DEFAULT_VOICE = "am_michael"
PORTUGUESE_VOICE = "pm_alex"

MODELS = (WHISPER, KOKORO)


def models_dir() -> Path:
    return runtimes_dir() / "voice-models"


def model_dir(model: dict) -> Path:
    return models_dir() / model["name"]


def missing_files(model: dict) -> list[str]:
    """Files of ``model`` that are not on disk (presence only; digests are checked at install)."""
    root = model_dir(model)
    return [name for name in model["files"] if not (root / name).is_file()]


def installed(model: dict) -> bool:
    return not missing_files(model)
