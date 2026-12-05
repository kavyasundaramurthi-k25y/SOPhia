import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    if getattr(root, "_sophia_configured", False):
        root.setLevel(level)
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    root.handlers = [handler]
    root.setLevel(level)
    for noisy in ("httpx", "urllib3", "huggingface_hub", "wordllama.wordllama"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    root._sophia_configured = True  # type: ignore[attr-defined]
