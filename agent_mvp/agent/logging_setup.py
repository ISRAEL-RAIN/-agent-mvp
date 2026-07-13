"""
agent/logging_setup.py

Trace 日志配置：同时输出控制台 INFO + 文件 DEBUG。
日志文件路径：logs/trace_<session_id>.log
"""

import logging
import os
import re
import sys
from typing import Optional

_LOG_DIR = os.path.realpath(
    os.path.join(os.path.dirname(__file__), "..", "logs")
)

_LOGGER_CACHE: dict[str, logging.Logger] = {}

# 日志脱敏模式：匹配常见的 API key / token / secret 格式
_SENSITIVE_PATTERNS = [
    (re.compile(r'sk-[a-zA-Z0-9]{20,}', re.IGNORECASE), 'sk-***'),
    (re.compile(r'api[_-]?key[=: ]+["\']?[a-zA-Z0-9]{16,}', re.IGNORECASE), 'api_key=***'),
    (re.compile(r'secret[=: ]+["\']?[a-zA-Z0-9]{16,}', re.IGNORECASE), 'secret=***'),
    (re.compile(r'token[=: ]+["\']?[a-zA-Z0-9]{16,}', re.IGNORECASE), 'token=***'),
]


def sanitize(message: str) -> str:
    """脱敏日志消息中的敏感信息（API key、token、secret 等）。"""
    for pattern, replacement in _SENSITIVE_PATTERNS:
        message = pattern.sub(replacement, message)
    return message


def _clean_handlers(logger: logging.Logger) -> None:
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()


def get_logger(session_id: str) -> logging.Logger:
    """
    获取 session 对应的 trace logger。

    每 session 一个 logger 实例，日志同时写入：
      - 控制台 (INFO 及以上)
      - logs/trace_<session_id>.log (DEBUG 及以上)
    """
    if session_id in _LOGGER_CACHE:
        return _LOGGER_CACHE[session_id]

    os.makedirs(_LOG_DIR, exist_ok=True)

    logger = logging.getLogger(f"agent.{session_id}")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    _clean_handlers(logger)

    # -- 控制台 handler (INFO+) --
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(console)

    # -- 文件 handler (DEBUG+) --
    log_path = os.path.join(_LOG_DIR, f"trace_{session_id}.log")
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-5s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    logger.addHandler(fh)

    _LOGGER_CACHE[session_id] = logger
    logger.debug(f"Trace log started: {log_path}")
    return logger
