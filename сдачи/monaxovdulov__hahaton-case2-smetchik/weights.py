"""Model manifest. No network access during inference."""
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "models"
# HF repo, immutable revision, local prefix, ONNX and YAML sha256.
MODELS = {
    "eslav": (
        "PaddlePaddle/eslav_PP-OCRv5_mobile_rec_onnx",
        "9a32171fc5718746875e1a261818884517975013", "eslav_",
        "b3018ef2b09a0250b6e0c8e871c927098363e5fd4df890cc68e8358eb0aaf1bd",
        "025039bac23eb4a308efcefa4d58eab3af440767815c6ba6938468bf6353ee5a",
    ),
    "cyr": (
        "PaddlePaddle/cyrillic_PP-OCRv5_mobile_rec_onnx",
        "2cef88145434beb8afa9dd82d77d799eb1ad7b29", "",
        "5371ee1ddaa7983cc62d0818d99e982b6804638c85e4f960d59a574094e172e5",
        "5c76cc91fa98410178a09f498db10050d0ec1634a660053d3005ab7be581f501",
    ),
    "tiny": (
        "metrika-labs/PP-OCRv6_tiny_rec_cyrillic_onnx",
        "4c81739cc05ca5e0c03e5718d97030b2c450759e", "PP-OCRv6_",
        "d771f6c56dcab919552b7e2e86aa502a8aec465d186cb72a47022afd8a829559",
        "eba45b9eb2de5ebd81524208742aa2dd680e70db4d4bb491d94416affad3e444",
    ),
    "small": (
        "metrika-labs/PP-OCRv6_small_rec_cyrillic_onnx",
        "38d4ce346f2308f392bda631ace4046ad977fb67", "small_",
        "2a65cb1e61be839195045783d6d85413374232cbaa7c9713a0c163c0ebf76e53",
        "37370895cba74f07da393c4f099a4f8967bb478b068cf541769ab083aae2b822",
    ),
}


def files(key):
    repo, rev, prefix, *checksums = MODELS[key]
    for filename, digest in zip(("inference.onnx", "inference.yml"), checksums):
        yield ROOT / (prefix + filename), digest, f"https://huggingface.co/{repo}/resolve/{rev}/{filename}"


def verified_paths(key):
    for path, digest, _ in files(key):
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Missing or invalid {path}. Run uv run fetch.py {key}")
        yield path
