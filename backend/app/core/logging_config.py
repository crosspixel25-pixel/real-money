import logging, os
from logging.handlers import RotatingFileHandler

def configure_logging(log_dir: str = "logs", level=logging.INFO):
    os.makedirs(log_dir, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    root = logging.getLogger()
    root.setLevel(level)
    fh = RotatingFileHandler(os.path.join(log_dir, "bomeki.log"), maxBytes=5_000_000, backupCount=5)
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(); sh.setFormatter(fmt)
    root.handlers = [fh, sh]
    return root
