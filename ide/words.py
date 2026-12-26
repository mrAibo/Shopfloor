"""Слова пользователя из отдельного окна страницы: снять требование, вернуть упавший таск, сдать с оговорками.

Единственный вход — `POST /api/words` с токеном страницы (`apply`): текст набран человеком, IDE его не подставляет и не
дополняет. Вернуть и сдать — команды ядра с этими словами в `by_user`. Снятую строку правит сама сессия (планировщик или
ревью) по навыку; пока снятие не кончено, сверка манифеста без вопроса принимает `dropped` только у этой строки и только с
этими словами целиком в основании, остальное — карточка «вернуть / подтвердить» (`manifest_guard.dropping`).
"""
import re
import sys
from pathlib import Path

IDE = Path(__file__).resolve().parent
for _folder in (str(IDE), str(IDE.parent / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import aside  # noqa: E402
import engine  # noqa: E402
import manifest_guard  # noqa: E402
import permits  # noqa: E402
import plan  # noqa: E402
import review  # noqa: E402
import run_core  # noqa: E402
import strings_ru as ui  # noqa: E402

KINDS = {"drop": r"[RG]\d+[a-z]?", "reset": r"[A-Za-z0-9]{1,10}", "finish": ""}      # о чём слова → вид номера
DROP = """Пользователь снимает требование %(id)s. Его слова, дословно, между «<<<» и «>>>»:
<<<
%(words)s
>>>
Сделай по разделу «When the задача changes later» в `phases/2-briefing.md` навыка, кроме первого шага:
- файл брифа не трогай: эти слова туда допишет IDE;
- в manifest.md у строки %(id)s — статус `dropped` и «Основание» ровно такое: пользователь: «%(cell)s». Номер, цитату и
  другие строки не меняй;
- неначатый таск, который держался только на этом требовании, убери из плана: его файл и ссылки на него в «Зависит от»
  других неначатых. Начатые и посаженные таски и spec.md не трогай. Изменённый план IDE покажет пользователю снова;
- `ap.py tickets`, `ap.py check-plan`, потом сверь бриф со спецификацией без этой строки и запиши `ap.py coverage found=N
  fixed=N deferred=N`."""
AGAIN = """Прошлое ожидание закрыто. Кончился прошлый ход вопросом к пользователю или утверждением — после правки задай его снова
(отчёт о сдаче сначала обнови). Работа была сдана — просто кончи ход."""


def apply(app, kind, ident, text):
    """Кнопка окна слов → {"ok", "error"?}; дальше — события движка. Пустой текст — отказ. `ident` — номер требования или
    таска, для `finish` — пусто."""
    if (not all(isinstance(x, str) for x in (kind, ident, text)) or kind not in KINDS
            or not re.fullmatch(KINDS[kind], ident)):
        return {"ok": False, "error": "bad-request"}
    typed = len(re.findall(r"\w+", text))
    if not typed:
        return {"ok": False, "error": "empty"}
    if kind == "drop" and typed < 2:                          # одно слово сверка манифеста цитатой не считает
        return {"ok": False, "error": "few-words"}
    with app.lock:
        return app.launch({"words": (kind, ident, text)})


class Said(plan.Planning):
    """Движок окна вместе с делами, которые начинаются словами пользователя."""

    def _do(self, words=None, **action):
        if words is None:
            return super()._do(**action)
        if self.landed:                                       # прошлую сдачу только что доделали
            return None
        kind, ident, text = words
        self.say(ui.YOUR_WORDS + text)
        try:
            return {"drop": self._drop, "reset": self._reset, "finish": self._land_as_is}[kind](ident, text)
        except plan.Replan:                                   # замечание к плану: начатое по кнопке бросается вслух
            self.say(ui.PRESS_AGAIN)
            raise

    def _reset(self, ident, text):
        self._words = lambda question: text                   # вместо карточки «почему возвращаешь»
        self._return(ident)

    def _land_as_is(self, ident, text):
        state = self._admit()
        if plan.current(self.project, state):
            raise engine.Stop(ui.NOTHING_TO_LAND)
        review.land_as_is(self, text)
        left = [path for _, path in aside.changed(self.project)]
        if left:
            self.say(ui.LEFT_AS_IS + ", ".join(left[:20]))

    def _drop(self, ident, text):
        state = run_core.read(self.base)
        self.book = plan.current(self.project, state)
        if not self.book:
            self._approve_first(self._admit(unsigned=True))
        status = next((r["status"] for r in manifest_guard.rows(self.base) if r["id"] == ident), None)
        if status in (None, "dropped"):
            raise engine.Stop(ui.REQUIREMENT % (ident, ui.ALREADY_DROPPED if status else ui.NOT_IN_MANIFEST))
        words = " ".join(run_core.redact_secrets(text)[0].split())
        prompt = DROP % {"id": ident, "words": words, "cell": words.replace("|", "\\|")}
        if self.book:
            self._add(ident, words, prompt)
            return self._plan()
        self.permits = permits.Permits(self.home, self.run_id, self.clock)
        self._count_left()
        self.book = plan.current(self.project, state, "review")
        if self.book:
            self._add(ident, words, prompt)
        review.drop(self, ident, words, prompt)

    def _add(self, ident, typed, words):
        """Следующий ход открытой сессии — с заданием `words` снять `ident`. Незаданное задание остаётся в нём, открытый
        вопрос агент задаст заново: ответа на него ещё не было. Прежняя запись — в `before`: до начала хода
        снятие можно отменить."""
        book = self.book
        before = book.get("before") if book.get("dropping") else {
            key: book.get(key) for key in ("step", "prompt", "ended", "asked", "accepted")}
        if book["step"] == "ready":
            prompt = book["prompt"] + "\n\n" + words
        elif book["step"] == "replied" and book["ended"] == "done":
            prompt = words + "\n\n" + AGAIN
        else:
            asked = book.get("asked") or {"questions": [], "answers": []}
            prompt = "\n\n".join([plan.GO_ON + book["prompt"].removeprefix(plan.GO_ON), *(
                "Ответ пользователя на вопрос «%s»: %s" % (q.get("question", ""), a)
                for q, a in zip(asked["questions"], asked["answers"]) if a is not None), words])
        self._write_book(step="ready", prompt=prompt, ended=None, asked=None, accepted=None, before=before,
                         dropping=list(dict.fromkeys([*(book.get("dropping") or []), ident])))
        manifest_guard.dropping(self.project, ident, typed)
