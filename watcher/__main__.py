import logging
from .app import serve
from .config import Config
from .storage import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
cfg = Config()
for warning in cfg.warnings(): logging.warning(warning)
serve(cfg, Store(cfg.database))
