"""Configuration loader. Secrets come only from the ini file, never from code."""
import configparser
import os

DEFAULT_PATH = "/etc/issabel-hubspot-ivr/config.ini"


def load_config(path=None):
    path = path or os.environ.get("IVR_CONFIG", DEFAULT_PATH)
    cfg = configparser.ConfigParser()
    if not cfg.read(path, encoding="utf-8"):
        raise FileNotFoundError("config file not found: %s" % path)
    return cfg
