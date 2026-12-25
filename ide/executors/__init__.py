"""Исполнители по именам (spec §5.1)."""
from executors.base import (ALWAYS, NO, YES, Executor, ExecutorError, Outcome, Probe, Reply, Task, Usage, parse_reply)
from executors.claude import Claude

REGISTRY = {Claude.name: Claude}


def get(name, find=None):
    """Исполнитель по имени; незнакомое имя — ExecutorError со списком известных."""
    if name not in REGISTRY:
        raise ExecutorError("неизвестный исполнитель «%s»; известные: %s" % (name, ", ".join(sorted(REGISTRY))))
    return REGISTRY[name](find)
