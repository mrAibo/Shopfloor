"""Исполнители по именам (spec §5.1)."""
from executors.base import (ALWAYS, NO, YES, Executor, ExecutorError, Outcome, Probe, Reply, Task, Usage, parse_reply)
from executors.claude import Claude
from executors.dsh import Dsh

REGISTRY = {Claude.name: Claude, Dsh.name: Dsh}
PROVIDERS = {"anthropic": Claude.name, "deepseek": Dsh.name}       # провайдер маршрута таска → исполнитель


def get(name, find=None):
    """Исполнитель по имени; незнакомое имя — ExecutorError со списком известных."""
    if name not in REGISTRY:
        raise ExecutorError("неизвестный исполнитель «%s»; известные: %s" % (name, ", ".join(sorted(REGISTRY))))
    return REGISTRY[name](find)


def for_provider(provider, find=None):
    """Исполнитель по провайдеру маршрута таска; нет провайдера — Claude, чужой — ExecutorError со списком известных."""
    if provider is not None and not (isinstance(provider, str) and provider in PROVIDERS):
        raise ExecutorError("исполнителя для провайдера «%s» в Studio нет; известные провайдеры: %s"
                            % (provider, ", ".join(sorted(PROVIDERS))))
    return get(PROVIDERS.get(provider, Claude.name), find)
