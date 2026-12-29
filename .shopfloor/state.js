window.STATE =
{
  "schemaVersion": 1,
  "version": 2,
  "slug": "shopfloor-wave2",
  "dir": "2026-12-29-shopfloor-wave2--wip",
  "title": "Сделай из docs/ide-brief.md только требование R03 «Исполнит…",
  "mode": "manual",
  "depth": "normal",
  "kind": "task",
  "tier": null,
  "strictRouting": false,
  "gateSigned": false,
  "sequentialHost": false,
  "spendLedger": [],
  "isolateTickets": false,
  "briefFile": "2026-12-29-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "shopfloor",
  "skillDir": "C:\\Users\\crown\\Downloads\\Projects\\Shopfloor_new\\skills\\shopfloor",
  "baseCommit": null,
  "startedAt": "2026-12-29T17:23:03+01:00",
  "updatedAt": "2026-12-29T17:36:14+01:00",
  "finishedAt": null,
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-12-29T17:23:03+01:00",
      "segments": [
        {
          "startedAt": "2026-12-29T17:23:03+01:00",
          "finishedAt": "2026-12-29T17:26:38+01:00"
        }
      ],
      "finishedAt": "2026-12-29T17:26:38+01:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-29T17:26:36+01:00",
          "finishedAt": "2026-12-29T17:26:36+01:00"
        }
      ],
      "startedAt": "2026-12-29T17:26:36+01:00",
      "finishedAt": "2026-12-29T17:26:36+01:00"
    },
    {
      "id": "briefing",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-29T17:26:38+01:00",
          "finishedAt": "2026-12-29T17:30:22+01:00"
        }
      ],
      "startedAt": "2026-12-29T17:26:38+01:00",
      "finishedAt": "2026-12-29T17:30:22+01:00"
    },
    {
      "id": "spec",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-29T17:33:51+01:00",
          "finishedAt": "2026-12-29T17:34:33+01:00"
        }
      ],
      "startedAt": "2026-12-29T17:33:51+01:00",
      "finishedAt": "2026-12-29T17:34:33+01:00"
    },
    {
      "id": "plan",
      "status": "active",
      "segments": [
        {
          "startedAt": "2026-12-29T17:35:24+01:00",
          "finishedAt": null
        }
      ],
      "startedAt": "2026-12-29T17:35:24+01:00"
    },
    {
      "id": "build",
      "status": "pending"
    },
    {
      "id": "review",
      "status": "pending"
    },
    {
      "id": "final",
      "status": "pending"
    }
  ],
  "requirements": {
    "total": 34,
    "done": 0,
    "inTicket": 34,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Исполнитель DSH и запуски без цены (R03 брифа IDE)",
      "requirements": [
        "R05",
        "R09",
        "R10",
        "R11",
        "R13",
        "R16",
        "R17",
        "R19",
        "R20",
        "R21",
        "R22",
        "R23",
        "R24",
        "R26",
        "R27",
        "R31",
        "R33"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "ide/executors/",
        "ide/permits.py",
        "tests/ide_fakes.py",
        "tests/test_ide_executors_dsh.py",
        "tests/test_ide_executors.py",
        "tests/test_ide_permits.py"
      ],
      "review": "да — ключ DeepSeek, убийство дерева процессов и деньги разрешения: ошибка здесь стоит денег или выдаёт секрет",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "cb057ad71f70f596ea70bd9405f2883ff905215739cfcf50a417e813920f9aff",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "01",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "high",
        "effortEnforced": null,
        "profile": "strong",
        "score": 66,
        "factors": {
          "algorithm": 10,
          "coupling": 20,
          "uncertainty": 11,
          "context": 5,
          "testing": 10,
          "risk": 10
        },
        "reason": "score=66; profile=strong; high-risk=True; class=обычный; risk=высокий; why=новый модуль запуска чужой программы с ключом в окружении и разбором её потока, правка денежных проверок разрешения",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "cb057ad71f70f596ea70bd9405f2883ff905215739cfcf50a417e813920f9aff",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    },
    {
      "id": "02",
      "title": "Таск с маршрутом deepseek уходит DSH (R03 брифа IDE, движок)",
      "requirements": [
        "R06",
        "R07",
        "R08",
        "R14",
        "R15",
        "R16",
        "R18",
        "R19",
        "R21",
        "R25",
        "R31",
        "R33"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "ide/engine.py",
        "ide/strings_ru.py",
        "tests/test_ide_engine.py"
      ],
      "review": "да — движок отправляет код проекта третьей стороне; согласие и выбор исполнителя не должны обходиться",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "ff684f02cb955fca45a1a3393325a78adeae7300009085373f0199a0d7878a6d",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "02",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "xhigh",
        "effortEnforced": null,
        "profile": "critical",
        "score": 55,
        "factors": {
          "algorithm": 20,
          "coupling": 10,
          "uncertainty": 0,
          "context": 5,
          "testing": 10,
          "risk": 10
        },
        "reason": "score=55; profile=critical; high-risk=True; class=сложный; risk=высокий; why=правка цикла посадки: выбор исполнителя, согласие на отправку кода, учёт денег и восстановление после обрыва",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "ff684f02cb955fca45a1a3393325a78adeae7300009085373f0199a0d7878a6d",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    },
    {
      "id": "03",
      "title": "Две мелкие правки: файл зависимостей и ожидание фоновой команды",
      "requirements": [
        "R02",
        "R29",
        "R30",
        "R33"
      ],
      "blockedBy": [
        "02"
      ],
      "wave": 3,
      "zone": [
        "ide/engine.py",
        "ide/strings_ru.py",
        "ide/executors/claude.py",
        "tests/test_ide_engine.py",
        "tests/test_ide_executors.py"
      ],
      "review": "нет",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "bd9922c63e3dea21766550eab375aa773a348a737db438f4ad979ca39f87b151",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "03",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "medium",
        "effortEnforced": null,
        "profile": "balanced",
        "score": 51,
        "factors": {
          "algorithm": 10,
          "coupling": 20,
          "uncertainty": 11,
          "context": 5,
          "testing": 5,
          "risk": 0
        },
        "reason": "score=51; profile=balanced; high-risk=False; class=обычный; risk=обычный; why=две небольшие правки в уже существующем коде с готовыми образцами тестов, согласие и лента — без денег и секретов",
        "requiresReview": false,
        "status": "blocked",
        "fingerprint": "bd9922c63e3dea21766550eab375aa773a348a737db438f4ad979ca39f87b151",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    },
    {
      "id": "04",
      "title": "Документы: CHANGELOG, docs/ide, памятка, ADR",
      "requirements": [
        "R01",
        "R03",
        "R04",
        "R12",
        "R28",
        "R32",
        "R33",
        "R34"
      ],
      "blockedBy": [
        "03"
      ],
      "wave": 4,
      "zone": [
        "CHANGELOG.md",
        "docs/ide/",
        "docs/architecture.md",
        "docs/adr/",
        "AGENTS.md"
      ],
      "review": "нет",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "ec8b15b88eedf34181e6b89092d4fba75a65f48321a060233ffc045d1425caee",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "04",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "medium",
        "effortEnforced": null,
        "profile": "balanced",
        "score": 35,
        "factors": {
          "algorithm": 5,
          "coupling": 20,
          "uncertainty": 0,
          "context": 5,
          "testing": 5,
          "risk": 0
        },
        "reason": "score=35; profile=balanced; high-risk=False; class=обычный; risk=обычный; why=только тексты, но в пяти файлах и с точными формулировками про то, что не проверено, факты берутся из готового кода",
        "requiresReview": false,
        "status": "blocked",
        "fingerprint": "ec8b15b88eedf34181e6b89092d4fba75a65f48321a060233ffc045d1425caee",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    }
  ],
  "tests": null,
  "usageEvents": [],
  "budgetTokens": null,
  "debt": {
    "placeholders": [],
    "assumptions": [],
    "emptyEnv": []
  },
  "additions": [],
  "coverage": {
    "found": 11,
    "fixed": 11,
    "deferred": 0,
    "items": []
  },
  "concerns": [],
  "blockingFindings": [],
  "blind": null,
  "beats": [
    "2026-12-29T17:23:03+01:00",
    "2026-12-29T17:26:18+01:00",
    "2026-12-29T17:26:36+01:00",
    "2026-12-29T17:26:38+01:00",
    "2026-12-29T17:30:22+01:00",
    "2026-12-29T17:33:51+01:00",
    "2026-12-29T17:34:05+01:00",
    "2026-12-29T17:34:06+01:00",
    "2026-12-29T17:34:32+01:00",
    "2026-12-29T17:34:33+01:00",
    "2026-12-29T17:34:37+01:00",
    "2026-12-29T17:35:16+01:00",
    "2026-12-29T17:35:24+01:00",
    "2026-12-29T17:35:26+01:00",
    "2026-12-29T17:35:28+01:00",
    "2026-12-29T17:35:38+01:00",
    "2026-12-29T17:36:14+01:00"
  ],
  "rev": 19,
  "waiting": null,
  "waits": [
    {
      "kind": "spec",
      "from": "2026-12-29T17:34:37+01:00",
      "to": "2026-12-29T17:35:16+01:00"
    },
    {
      "kind": "plan",
      "from": "2026-12-29T17:35:38+01:00",
      "to": "2026-12-29T17:36:14+01:00"
    }
  ],
  "log": [
    {
      "t": "2026-12-29T17:23:03+01:00",
      "k": "init"
    },
    {
      "t": "2026-12-29T17:26:36+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "done"
    },
    {
      "t": "2026-12-29T17:26:38+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "start"
    },
    {
      "t": "2026-12-29T17:30:22+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "done"
    },
    {
      "t": "2026-12-29T17:33:51+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 34
    },
    {
      "t": "2026-12-29T17:33:51+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-29T17:34:05+01:00",
      "k": "tickets",
      "n": 4
    },
    {
      "t": "2026-12-29T17:34:06+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-29T17:34:32+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 11,
      "fixed": 11,
      "deferred": 0
    },
    {
      "t": "2026-12-29T17:34:33+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-29T17:34:37+01:00",
      "k": "ask",
      "kind": "spec",
      "note": "Спецификация R03 «Исполнитель DSH» и двух мелких правок; решения пользователя 2026-12-29 учтены"
    },
    {
      "t": "2026-12-29T17:35:16+01:00",
      "k": "answered",
      "kind": "spec"
    },
    {
      "t": "2026-12-29T17:35:24+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-29T17:35:26+01:00",
      "k": "tickets",
      "n": 4
    },
    {
      "t": "2026-12-29T17:35:28+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-29T17:35:28+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 4,
      "blocked": 4
    },
    {
      "t": "2026-12-29T17:35:38+01:00",
      "k": "ask",
      "kind": "plan",
      "note": "4 таска: исполнитель DSH, движок, две мелкие правки, документы"
    },
    {
      "t": "2026-12-29T17:36:14+01:00",
      "k": "answered",
      "kind": "plan",
      "source": "dashboard"
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«Сделай из docs/ide-brief.md только требование R03 «Исполнитель DeepSeek (DSH)»»",
      "status": "in-ticket"
    },
    {
      "id": "R02",
      "text": "«и две мелкие правки IDE»",
      "status": "in-ticket"
    },
    {
      "id": "R03",
      "text": "«R08, R10, R04 (Codex), R11 и R28 не начинай»",
      "status": "in-ticket"
    },
    {
      "id": "R04",
      "text": "«состояние волн в таблице раздела 6 не меняй»",
      "status": "in-ticket"
    },
    {
      "id": "R05",
      "text": "«R03: новый исполнитель в ide/executors рядом с claude.py.»",
      "status": "in-ticket"
    },
    {
      "id": "R06",
      "text": "«Таск с маршрутом deepseek IDE отдаёт ему, а не останавливается.»",
      "status": "in-ticket"
    },
    {
      "id": "R07",
      "text": "«Остальные чужие провайдеры по-прежнему останавливают IDE.»",
      "status": "in-ticket"
    },
    {
      "id": "R08",
      "text": "«Планирование, ревью и приёмка остаются на Claude.»",
      "status": "in-ticket"
    },
    {
      "id": "R09",
      "text": "«Запуск и разбор событий бери из проверенной пробы «а» в ide/probe.py.»",
      "status": "in-ticket"
    },
    {
      "id": "R10",
      "text": "«Рабочая версия DSH — 0.2.2-rc.1, незнакомая даёт предупреждение.»",
      "status": "in-ticket"
    },
    {
      "id": "R11",
      "text": "«Имена моделей не угадывай»",
      "status": "in-ticket"
    },
    {
      "id": "R12",
      "text": "«нет способа узнать их без платного запуска — запиши это в отчёт.»",
      "status": "in-ticket"
    },
    {
      "id": "R13",
      "text": "«DSH не спрашивает разрешений у IDE.»",
      "status": "in-ticket"
    },
    {
      "id": "R14",
      "text": "«До первого запуска экран говорит, что код уйдёт в DeepSeek»",
      "status": "in-ticket"
    },
    {
      "id": "R15",
      "text": "«что его песочница на Windows закрывает не всё»",
      "status": "in-ticket"
    },
    {
      "id": "R16",
      "text": "«и откуда взят ключ, не показывая сам ключ.»",
      "status": "in-ticket"
    },
    {
      "id": "R17",
      "text": "«Другим исполнителям и проверкам ключ не передаётся.»",
      "status": "in-ticket"
    },
    {
      "id": "R18",
      "text": "«Пределы запусков, времени и токенов … действуют и для DSH.»",
      "status": "in-ticket"
    },
    {
      "id": "R19",
      "text": "«кнопка «Остановить» действуют и для DSH.»",
      "status": "in-ticket"
    },
    {
      "id": "R20",
      "text": "«Нет расхода в ответе — «нет данных», а не ноль.»",
      "status": "in-ticket"
    },
    {
      "id": "R21",
      "text": "«Доллары DeepSeek не выдумывай.»",
      "status": "in-ticket"
    },
    {
      "id": "R22",
      "text": "«Тесты с поддельным dsh: успех»",
      "status": "in-ticket"
    },
    {
      "id": "R23",
      "text": "«код 1»",
      "status": "in-ticket"
    },
    {
      "id": "R24",
      "text": "«обрыв потока»",
      "status": "in-ticket"
    },
    {
      "id": "R25",
      "text": "«файл вне зоны»",
      "status": "in-ticket"
    },
    {
      "id": "R26",
      "text": "«остановка»",
      "status": "in-ticket"
    },
    {
      "id": "R27",
      "text": "«нет ключа.»",
      "status": "in-ticket"
    },
    {
      "id": "R28",
      "text": "«Живой таск — «не выполнено», его запущу я сам.»",
      "status": "in-ticket"
    },
    {
      "id": "R29",
      "text": "«появился новый файл зависимостей — согласие спрашивается заново с его названием»",
      "status": "in-ticket"
    },
    {
      "id": "R30",
      "text": "«IDE ждёт фоновую команду — в ленте об этом есть строка.»",
      "status": "in-ticket"
    },
    {
      "id": "R31",
      "text": "«Платные модели, DSH и Codex в тестах не запускай.»",
      "status": "in-ticket"
    },
    {
      "id": "R32",
      "text": "«Полная проверка: py -3 tools/run-tests.py, около 10 минут.»",
      "status": "in-ticket"
    },
    {
      "id": "R33",
      "text": "«Для тасков задай целевую проверку.»",
      "status": "in-ticket"
    },
    {
      "id": "R34",
      "text": "«Обнови CHANGELOG и docs/ide.»",
      "status": "in-ticket"
    }
  ],
  "gates": {
    "G1": {
      "ok": true,
      "at": "2026-12-29T17:33:51+01:00",
      "open": 0,
      "total": 34
    },
    "G3": {
      "ok": true,
      "at": "2026-12-29T17:35:28+01:00",
      "problems": 0
    },
    "G2": {
      "ok": true,
      "at": "2026-12-29T17:34:32+01:00",
      "found": 11,
      "fixed": 11,
      "deferred": 0
    }
  },
  "result": null,
  "skillVersion": "2.8.0",
  "spend": {
    "byRole": {},
    "byModel": {},
    "byTicket": {}
  },
  "history": [
    {
      "dir": "2026-12-27-shopfloor-wave2",
      "title": "Сделай из docs/ide-brief.md только требование R09 «Маршрут…",
      "startedAt": "2026-12-27T21:22:15+01:00",
      "finishedAt": "2026-12-28T02:34:39+01:00",
      "minutes": 312,
      "tickets": 2,
      "repairs": 0,
      "result": "",
      "tokens": 0
    },
    {
      "dir": "2026-12-25-ide-wave1b-screen",
      "title": "IDE, волна 1б: экран",
      "startedAt": "2026-12-25T20:03:38+01:00",
      "finishedAt": "2026-12-26T13:18:22+01:00",
      "minutes": 1019,
      "tickets": 11,
      "repairs": 11,
      "result": "Волна 1б IDE: путь от задачи до сдачи в окне на поддельной программе; приёмка оставила расхождения (замечание к плану, часть строк, набранное во время сборки, живая проверка)",
      "tokens": 0
    },
    {
      "dir": "2026-12-24-ide-wave1a-engine",
      "title": "IDE, волна 1а: двигатель",
      "startedAt": "2026-12-24T22:35:26+01:00",
      "finishedAt": "2026-12-25T09:14:32+01:00",
      "minutes": 639,
      "tickets": 8,
      "repairs": 8,
      "result": "Волна 1а IDE: python ide/run.py --project ПУТЬ ведёт таски плана из чата до коммита; на проверке, с настоящей моделью не запускалась; приёмка с расхождениями",
      "tokens": 0
    },
    {
      "dir": "2026-12-24-ide-wave0-probe",
      "title": "IDE, волна 0: проба до кода",
      "startedAt": "2026-12-24T17:22:47+01:00",
      "finishedAt": "2026-12-24T18:37:02+01:00",
      "minutes": 74,
      "tickets": 2,
      "repairs": 2,
      "result": "Проба допущений IDE готова (ide/probe.py); платный запуск за пользователем",
      "tokens": 0
    },
    {
      "dir": "2026-11-21-quality-and-spend",
      "title": "Качество и расход: land, приёмка, doc-check",
      "startedAt": "2026-11-21T02:22:26+01:00",
      "finishedAt": "2026-11-28T14:52:26+01:00",
      "minutes": 10830,
      "tickets": 6,
      "repairs": 0,
      "result": "красный land называет упавшие тесты; целевая проверка на land, полная на stage review и finish; ap.py doc-check; проверка «план: N из M» в браузере",
      "tokens": 0
    },
    {
      "dir": "2026-11-21-tails-and-r28",
      "title": "Хвосты и R28: решения и пресеты",
      "startedAt": "2026-11-21T00:35:02+01:00",
      "finishedAt": "2026-11-21T01:42:08+01:00",
      "minutes": 67,
      "tickets": 8,
      "repairs": 0,
      "result": "Хвосты закрыты и R28 решён ADR 0030-0033 (shots.py за флагом); 17 из 21 требований сделаны, 4 отложены",
      "tokens": 0
    },
    {
      "dir": "2026-11-20-bugs-and-buttons",
      "title": "Баги ревью и кнопки подтверждения (R33–R35)",
      "startedAt": "2026-11-20T18:55:34+01:00",
      "finishedAt": "2026-11-20T19:53:57+01:00",
      "minutes": 58,
      "tickets": 4,
      "repairs": 0,
      "result": "кнопки подтверждения на дашборде (POST /.ap-act, ap.py await, вид accept, шесть дизайнов) и три слабых места ревью закрыты",
      "tokens": 0
    },
    {
      "dir": "2026-11-20-close-weak-spots",
      "title": "Слабые места: schedule/review, commit_paths каталог, busy-claim gate_sign",
      "startedAt": "2026-11-20T17:50:32+01:00",
      "finishedAt": "2026-11-20T18:03:05+01:00",
      "minutes": 13,
      "tickets": 1,
      "repairs": 0,
      "result": "schedule пускает таск с зависимостью в review; commit_paths берёт старый путь переименования и при каталоге зоны; ensure_key не падает над целым ключом при занятой заявке",
      "tokens": 0
    },
    {
      "dir": "2026-11-20-close-review-race-bugs",
      "title": "Баги: review/start, commit_paths, гонка test_gate_sign",
      "startedAt": "2026-11-20T10:26:17+01:00",
      "finishedAt": "2026-11-20T10:55:52+01:00",
      "minutes": 30,
      "tickets": 2,
      "repairs": 0,
      "result": "Закрыты три бага: start зависимого при review, commit_paths с переименованием, гонка gate_sign",
      "tokens": 0
    },
    {
      "dir": "2026-11-20-close-known-bugs",
      "title": "Закрыть известные баги: plan-fact, land_check, blocker confirm, redproof",
      "startedAt": "2026-11-20T08:59:40+01:00",
      "finishedAt": "2026-11-20T09:11:51+01:00",
      "minutes": 12,
      "tickets": 1,
      "repairs": 0,
      "result": "Закрыты известные баги plan-fact, land_check, blocker confirm, redproof; R28 и R33–R35 не тронуты",
      "tokens": 0
    },
    {
      "dir": "2026-11-20-close-progress-bugs",
      "title": "Закрыть баги из PROGRESS.md: plan-fact, land_check, blocker confirm, вердикты второго прохода, CI на run-tests",
      "startedAt": "2026-11-20T03:15:58+01:00",
      "finishedAt": "2026-11-20T03:42:56+01:00",
      "minutes": 27,
      "tickets": 2,
      "repairs": 0,
      "result": "Закрыты баги plan-fact record, land_check, blocker confirm/redproof; вердикт второго прохода хранится в блокере; CI на tools/run-tests.py",
      "tokens": 0
    },
    {
      "dir": "2026-11-19-purpleflow-ideas-waves1-4",
      "title": "Идеи из purpleflow: приёмка, ревью, влитие, скорость, уроки (волны 1–4, R22–R27)",
      "startedAt": "2026-11-19T21:04:43+01:00",
      "finishedAt": "2026-11-19T23:45:39+01:00",
      "minutes": 160,
      "tickets": 7,
      "repairs": 0,
      "result": "Волны 1–4: план→факт, чек-лист и второй проход ревью, виды работы, проверка перед влитием, сторож молчания, уроки и профиль",
      "tokens": 0
    },
    {
      "dir": "2026-11-19-dashboard-designs-wave1",
      "title": "Дашборд: шесть дизайнов на одной странице (волна 1, R29–R32)",
      "startedAt": "2026-11-19T16:39:57+01:00",
      "finishedAt": "2026-11-19T19:04:55+01:00",
      "minutes": 88,
      "tickets": 7,
      "repairs": 1,
      "result": "Дашборд: шесть дизайнов (Аврора, Отчёт, Пульт, Терминал, Чертёж, Бенто) на одной странице-«Ленте», выбор в шапке, живые данные; кнопки R33–R35 отложены",
      "tokens": 0
    },
    {
      "dir": "2026-11-17-orchestrator-spend-waves-4-6",
      "title": "Autopilot: волны 4–6 (R11–R21)",
      "startedAt": "2026-11-17T03:03:11+01:00",
      "finishedAt": "2026-11-17T17:42:42+01:00",
      "minutes": 880,
      "tickets": 10,
      "repairs": 0,
      "result": "Волны 4–6 брифа: свод класс×модель×усилие, шкала роутера, -latest, сервер без PowerShell, кэш истории, аттестации и профили на finish, параллельные тесты, ошибки дашборда, быстрый старт README",
      "tokens": 0
    },
    {
      "dir": "2026-11-16-cheaper-faster",
      "title": "Autopilot: дешевле, быстрее, удобнее",
      "startedAt": "2026-11-16T17:13:04+01:00",
      "finishedAt": "2026-11-16T19:33:40+01:00",
      "minutes": 139,
      "tickets": 4,
      "repairs": 0,
      "result": "Волны 1–3: лёгкие профили, подсказка о контексте, chore, ticket land, bootstrap, doctor, второй круг приёмки по расхождениям, текст обычного пути короче; 1027 тестов зелёные",
      "tokens": 0
    },
    {
      "dir": "2026-11-16-subagent-spend-nonstrict",
      "title": "Расход субагентов виден в обычном режиме",
      "startedAt": "2026-11-16T02:27:36+01:00",
      "finishedAt": "2026-11-16T03:05:46+01:00",
      "minutes": 37,
      "tickets": 1,
      "repairs": 0,
      "result": "Расход субагентов виден в обычном режиме: ap.py spend-subagents и finish пишут его из журналов Claude Code, report-run и дашборд показывают; 959 тестов зелёные, слепая приёмка 10 из 11, круг 2 закрыл последний пункт",
      "tokens": 0
    },
    {
      "dir": "2026-11-16-spend-optimization",
      "title": "Оптимизация расхода: учёт и короткий вывод проверок",
      "startedAt": "2026-11-16T00:32:00+01:00",
      "finishedAt": "2026-11-16T01:16:41+01:00",
      "minutes": 44,
      "tickets": 3,
      "repairs": 0,
      "result": "Оптимизация расхода: spend видит кэш и главную сессию (оркестратора), report-run и дашборд показывают их, исполнитель запускает проверки с коротким выводом; 942 теста зелёные, слепая приёмка 5 из 7 (замер общего кэша исполнителей не получен)",
      "tokens": 0
    },
    {
      "dir": "2026-11-15-dashboard-token-fixes",
      "title": "Доделки после аудита: токен дашборда, ключ подписи, спека",
      "startedAt": "2026-11-15T20:36:48+01:00",
      "finishedAt": "2026-11-15T23:03:26+01:00",
      "minutes": 143,
      "tickets": 4,
      "repairs": 0,
      "result": "Доделки после аудита: страница без токена не несёт данных, адрес с токеном печатает только ap.py url, ключ подписи создаётся атомарно, «Сейчас» и «Требования» компактны, маршрут таска задаёт оценка планировщика вместо регулярных выражений; 922 теста зелёные, слепая приёмка 5 из 6 (гонка со старым пустым ключом осталась)",
      "tokens": 0
    },
    {
      "dir": "2026-11-15-audit-dashboard-haiku",
      "title": "Правки аудита 2026-11-15: дашборд, маршрутизация, Haiku",
      "startedAt": "2026-11-15T03:30:28+01:00",
      "finishedAt": "2026-11-15T17:23:21+01:00",
      "minutes": 325,
      "tickets": 7,
      "repairs": 1,
      "result": "Правки аудита: страница «Сейчас», доски, расход и история, сервер дашборда с токеном, класс таска и Haiku-профили с эскалацией на Sonnet, DPAPI-ключ и узкая граница Bash; 865 тестов зелёные, слепая приёмка 29 из 29",
      "tokens": 0
    },
    {
      "dir": "2026-11-08-opus-auto",
      "title": "Opus и гейты без вмешательства пользователя",
      "startedAt": "2026-11-08T16:28:02+01:00",
      "finishedAt": "2026-11-08T19:13:16+01:00",
      "minutes": 164,
      "tickets": 4,
      "repairs": 0,
      "result": "Opus-ремонт и ревью ветки, подписи Opus привязаны к прогону, автообновление инструментов, fix-таски не сбрасывают гейты",
      "tokens": 0
    }
  ],
  "logFailures": 0,
  "planContractDigest": "d5d27a4ccf1f64ab5dd63fe36400d6523b23ffbc9e415ada1291dc05af8d457f",
  "planValidationDigest": "843476136fa14f86edb94551e88261d612f9d52d9b03ce865f2e208a55ac0968"
}
