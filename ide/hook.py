#!/usr/bin/env python3
"""Хук `PreToolUse` сессии Claude Code: то же решение, что `rights.decide`, поверх правил проекта.

    python ide/hook.py ОБСТАНОВКА.json      запрос — JSON на stdin

Обстановка — файл вне проекта с полями `rights.Scene`. «Можно» — пустой вывод (решают обычные правила сессии);
любой сбой — «спросить».
"""
import json
import os
import sys


def answer(verdict, reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": verdict,
                                             "permissionDecisionReason": reason}}))    # только ASCII: консоль cp1251


def main(argv):
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import rights
        event = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        with open(argv[0], encoding="utf-8-sig") as stream:
            scene = rights.Scene(**{k: tuple(v) if isinstance(v, list) else v for k, v in json.load(stream).items()})
        if os.path.normcase(os.path.realpath(argv[0])).startswith(
                os.path.join(os.path.normcase(os.path.realpath(scene.root)), "")):
            return answer("ask", "файл обстановки лежит в проекте: агент мог его изменить")
        decision = rights.decide(scene._replace(cwd=event.get("cwd") or scene.cwd), event["tool_name"],
                                 event["tool_input"])
        # вопрос о разрешении решается уже от корня и молча пропустил бы то, что из этой папки требует человека
        if decision.verdict == "ask" and rights.decide(scene, event["tool_name"], event["tool_input"]).verdict == "allow":
            return answer("deny", 'из этой папки так нельзя: вернись в корень проекта (cd "%s") и повтори'
                          % scene.root.replace("\\", "/"))
        if decision.verdict != "allow":
            answer(decision.verdict, decision.reason)
    except BaseException:                                  # упавший хук Claude Code пропускает — поэтому всё ловим
        answer("ask", "хук прав не смог разобрать запрос")


if __name__ == "__main__":
    main(sys.argv[1:])
    sys.exit(0)
