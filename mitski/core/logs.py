import logging
import sys

ROOT = "mitski"
FORMAT = "%(asctime)s %(levelname)-7s %(name)-18s %(message)s"
TRACE = 5
LEVELS = ("TRACE", "DEBUG", "INFO", "WARNING")
logging.addLevelName(TRACE, "TRACE")


def level_of(name):
    name = str(name or "INFO").upper()
    return TRACE if name == "TRACE" else getattr(logging, name, logging.INFO)


def trace(logger, title, **parts):
    if not logger.isEnabledFor(TRACE):
        return
    body = "\n".join(
        f"  [{key}]\n" + "\n".join("    " + line for line in str(text).splitlines()) for key, text in parts.items()
    )
    logger.log(TRACE, "---- %s ----\n%s", title, body)


class _Short(logging.Formatter):
    def format(self, record):
        if record.name == ROOT:
            record.name = "core"
        elif record.name.startswith(ROOT + "."):
            record.name = record.name.removeprefix(ROOT + ".")
        return super().format(record)


def setup(level="INFO"):
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_Short(FORMAT, "%H:%M:%S"))
    root = logging.getLogger(ROOT)
    root.handlers[:] = [handler]
    root.setLevel(level_of(level))
    root.propagate = False
    library = logging.getLogger("discord")
    library.handlers[:] = [handler]
    library.setLevel(logging.INFO)
    library.propagate = False
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    return root


def get(name):
    return logging.getLogger(f"{ROOT}.{name}")
