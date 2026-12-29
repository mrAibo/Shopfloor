"""Разрешения на запуск моделей (spec §1, ADR 0038): без взятого отсюда запуска исполнитель программу не зовёт.

Файл `permits.json` в папке IDE: по одному разрешению на вид, в нём прогон, пределы и список взятых запусков. Пока
запуск не закрыт, за ним числится весь его денежный предел: оборванный сбоем так и остаётся потраченным. Так же
у начатого и закрытого без суммы; не начатый не стоит ничего. Пишется заменой целиком, под замком. `grant` зовётся
только после ответа человека (консоль, окно): сам модуль этого не проверяет.
"""
import contextlib
import json
import math
import sys
import time
import uuid
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"))

import run_core  # noqa: E402
import state_io  # noqa: E402

KINDS = {"plan": "на планирование", "build": "на сборку"}
FILE = "permits.json"
SHARE = 0.8                 # доля остатка суммы, уходящая в `--max-budget-usd`: предел программы мягкий
_OPEN = {}                  # номер → взятый этим процессом и ещё не начатый запуск: после перезапуска не годится ни один


class PermitError(Exception):
    pass


class Usage(NamedTuple):
    tokens: int = None      # None — нет данных
    usd: float = None
    seconds: float = 0.0    # работа модели, без ожидания человека


class Launch(NamedTuple):
    ident: str
    kind: str
    usd: float              # предел для `--max-budget-usd`; None — вход по подписке, предела в долларах нет
    seconds: float          # остаток времени разрешения
    opus: bool = False      # человек разрешил кнопкой Opus планировщику

    @property
    def used(self):
        return _OPEN.get(self.ident) != self                 # и подправленный пределом или видом — не взятый

    def use(self):
        """Ровно один раз и только взятый `take`: зовётся перед стартом программы."""
        if self.used or _OPEN.pop(self.ident, None) is None:
            raise PermitError("этот запуск уже использован или не брался из разрешения")


def _number(value):
    return value if type(value) in (int, float) and 0 <= value < math.inf else None


class Permits:
    def __init__(self, home, run, clock=time.time, money=True):
        """`money` — считать доллары: вход по ключу API или не определён. По подписке их предела нет."""
        self.home, self.run, self.clock, self.money = Path(home), str(run), clock, money

    @contextlib.contextmanager
    def _data(self, repair=False):
        """Содержимое файла под замком; изменённое записывается заменой целиком. `repair` — испорченный файл
        начать заново (так делает только `grant`, то есть человек)."""
        path = self.home / FILE
        try:
            self.home.mkdir(parents=True, exist_ok=True)
            with run_core.locked(str(self.home)):
                try:
                    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
                    if not isinstance(data, dict):
                        raise ValueError("не объект")
                except ValueError:
                    if not repair:
                        raise
                    data = {}
                before = json.dumps(data)
                yield data
                if json.dumps(data) != before:
                    temp = self.home / (FILE + ".tmp")
                    temp.write_text(json.dumps(data, indent=1), encoding="utf-8")
                    state_io.replace_with_retry(temp, path)
        except run_core.RunError as exc:
            raise PermitError("файл разрешений занят: %s" % exc) from exc
        except OSError as exc:
            raise PermitError("файл разрешений не прочитан или не записан (%s)" % type(exc).__name__) from exc
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise PermitError("файл разрешений испорчен (%s): дай новое разрешение" % path) from exc

    def _permit(self, data, kind):
        if kind not in KINDS:
            raise PermitError("неизвестный вид разрешения")
        permit = data.get(kind)
        if not permit:
            other = [k for k in KINDS if k != kind and data.get(k) and data[k]["run"] == self.run]
            if other:
                raise PermitError("есть только разрешение %s: запуски %s оно не даёт"
                                  % (KINDS[other[0]], KINDS[kind]))
            raise PermitError("нет разрешения %s" % KINDS[kind])
        if permit["run"] != self.run:
            raise PermitError("разрешение %s выдано другому прогону" % KINDS[kind])
        return permit

    def _left(self, permit):
        launches = permit["launches"].values()
        usd = None                                           # по подписке
        if self.money:                                       # выданное без суммы (была подписка) ключу не даёт ничего
            usd = 0 if permit["usd"] is None else permit["usd"] - sum(x["usd"] or 0 for x in launches)
        return {"runs": permit["runs"] - sum(not x.get("free") for x in launches),
                "seconds": permit["minutes"] * 60 - sum(x["seconds"] for x in launches),
                "tokens": permit["tokens"] - sum(x["tokens"] or 0 for x in launches),
                "usd": usd,
                "expires": permit["expires"] - self.clock(),
                "no_data": sum(x["tokens"] is None for x in launches)}

    def grant(self, kind, runs, minutes, tokens, usd=None, hours=None, opus=False):
        """Новое разрешение вида `kind` на этот прогон; прежнее того же вида заменяется вместе со счётчиками.
        `opus` — все его запуски могут идти на Opus: так разрешается только планирование."""
        if kind not in KINDS:
            raise PermitError("неизвестный вид разрешения")
        if opus and kind != "plan":
            raise PermitError("разрешение %s Opus не даёт" % KINDS[kind])
        usd = usd if self.money else None
        for name, value, whole in (("запусков", runs, True), ("минут", minutes, False), ("токенов", tokens, True),
                                   *([("долларов", usd, False)] if self.money else []), ("часов", hours, False)):
            if type(value) not in ((int,) if whole else (int, float)) or not 0 < value < math.inf:
                raise PermitError("%s: нужно %s больше нуля" % (name, "целое число" if whole else "число"))
        with self._data(repair=True) as data:
            data[kind] = {"run": self.run, "runs": runs, "minutes": minutes, "tokens": tokens, "usd": usd,
                          "opus": bool(opus), "expires": self.clock() + hours * 3600, "launches": {}}

    def take(self, kind, priced=True):
        """Один запуск из разрешения: сначала записан на диск как потраченный, потом выдан. `priced=False` — у
        исполнителя нет цены (DSH): доллары не удерживаются и их остаток запуск не останавливает."""
        counted = self.money and priced
        with self._data() as data:
            permit = self._permit(data, kind)
            left = self._left(permit)
            if counted and permit["usd"] is None:
                raise PermitError("в разрешении нет предела в долларах, а для ключа API он обязателен")
            budget = math.floor(left["usd"] * SHARE * 100 + 1e-6) / 100 if counted else None
            for over, words in ((left["expires"] <= 0, "срок разрешения %s вышел"),
                                (left["runs"] <= 0, "кончились запуски разрешения %s"),
                                (left["seconds"] < 1, "кончились минуты разрешения %s"),
                                (left["tokens"] <= 0, "кончились токены разрешения %s"),
                                (counted and budget < 0.01, "кончилась сумма разрешения %s")):
                if over:
                    raise PermitError(words % KINDS[kind])
            ident = uuid.uuid4().hex
            permit["launches"][ident] = {"usd": budget if priced else 0, "tokens": None, "seconds": 0, "closed": False}
        launch = _OPEN[ident] = Launch(ident, kind, budget, min(left["seconds"], left["expires"]),
                                       permit.get("opus") is True)
        return launch                                         # только после записи: не записано — запуска нет

    def close(self, launch, usage, free=False, priced=True):
        """Записать расход вместо удержанного предела. Второй раз и после нового разрешения — ничего.
        `free` — запуск не засчитывается в число запусков (кончился лимит подписки), расход остаётся.
        `priced=False` — у исполнителя нет цены: за запуском доллары не числятся, что бы он ни сообщил.
        → сколько долларов числится за запуском; None — ничего или по подписке без суммы."""
        started = _OPEN.pop(launch.ident, None) is None      # убрал `use`; после перезапуска IDE — тоже «начат»
        usage = usage or Usage()
        with self._data() as data:
            record = ((data.get(launch.kind) or {}).get("launches") or {}).get(launch.ident)
            if record and not record["closed"]:
                usd = _number(usage.usd) if priced else 0
                if usd is None:                              # сумма неизвестна (сбой, время, стоп) — держим предел
                    usd = record["usd"] if started or record["usd"] is None else 0
                record.update(closed=True, tokens=_number(usage.tokens), usd=usd, free=bool(free),
                              seconds=_number(usage.seconds) or 0)
                return usd if self.money and priced else None  # по подписке сумма — справка, не удержание
        return None

    def held(self):
        """Деньги за запусками этого прогона, которые никто не закрыл: IDE сняли посреди хода."""
        with self._data() as data:
            return sum(x["usd"] or 0 for permit in data.values() if permit["run"] == self.run
                       for x in permit["launches"].values() if not x["closed"])

    def size(self, kind):
        """Сколько долларов было выдано разрешением."""
        with self._data() as data:
            return self._permit(data, kind)["usd"]

    def left(self, kind):
        """Остаток: runs, minutes, tokens, usd, hours до конца срока; no_data — запусков без данных о токенах."""
        with self._data() as data:
            left = self._left(self._permit(data, kind))
        return {"runs": max(left["runs"], 0), "minutes": max(left["seconds"] / 60, 0),
                "tokens": max(left["tokens"], 0), "usd": None if left["usd"] is None else max(left["usd"], 0),
                "hours": max(left["expires"] / 3600, 0),
                "no_data": left["no_data"]}
