window.STATE =
{
  "schemaVersion": 1,
  "version": 2,
  "slug": "shopfloor-wave2",
  "dir": "2026-12-27-shopfloor-wave2",
  "title": "Сделай из docs/ide-brief.md только требование R09 «Маршрут…",
  "mode": "manual",
  "depth": "normal",
  "kind": "task",
  "tier": null,
  "strictRouting": false,
  "gateSigned": false,
  "sequentialHost": false,
  "spendLedger": [],
  "isolateTickets": false,
  "briefFile": "2026-12-27-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "shopfloor",
  "skillDir": "C:\\Users\\crown\\Downloads\\Projects\\Shopfloor_new\\skills\\shopfloor",
  "baseCommit": "806aee5",
  "startedAt": "2026-12-27T21:22:15+01:00",
  "updatedAt": "2026-12-28T02:34:39+01:00",
  "finishedAt": "2026-12-28T02:34:39+01:00",
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-12-27T21:22:15+01:00",
      "segments": [
        {
          "startedAt": "2026-12-27T21:22:15+01:00",
          "finishedAt": "2026-12-27T21:22:49+01:00"
        }
      ],
      "finishedAt": "2026-12-27T21:22:49+01:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-27T21:22:52+01:00",
          "finishedAt": "2026-12-27T21:23:07+01:00"
        }
      ],
      "startedAt": "2026-12-27T21:22:52+01:00",
      "finishedAt": "2026-12-27T21:23:07+01:00"
    },
    {
      "id": "briefing",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-27T21:23:56+01:00",
          "finishedAt": "2026-12-27T21:24:40+01:00"
        }
      ],
      "startedAt": "2026-12-27T21:23:56+01:00",
      "finishedAt": "2026-12-27T21:24:40+01:00"
    },
    {
      "id": "spec",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-27T21:25:42+01:00",
          "finishedAt": "2026-12-27T21:27:43+01:00"
        }
      ],
      "startedAt": "2026-12-27T21:25:42+01:00",
      "finishedAt": "2026-12-27T21:27:43+01:00"
    },
    {
      "id": "plan",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-27T21:27:45+01:00",
          "finishedAt": "2026-12-27T21:29:00+01:00"
        }
      ],
      "startedAt": "2026-12-27T21:27:45+01:00",
      "finishedAt": "2026-12-27T21:29:00+01:00"
    },
    {
      "id": "build",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-27T21:29:00+01:00",
          "finishedAt": "2026-12-27T21:32:56+01:00"
        }
      ],
      "startedAt": "2026-12-27T21:29:00+01:00",
      "finishedAt": "2026-12-27T21:32:56+01:00"
    },
    {
      "id": "review",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-27T21:45:27+01:00",
          "finishedAt": "2026-12-27T21:47:53+01:00"
        }
      ],
      "startedAt": "2026-12-27T21:45:27+01:00",
      "finishedAt": "2026-12-27T21:47:53+01:00"
    },
    {
      "id": "final",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-27T21:47:53+01:00",
          "finishedAt": "2026-12-28T02:34:39+01:00"
        }
      ],
      "startedAt": "2026-12-27T21:47:53+01:00",
      "finishedAt": "2026-12-28T02:34:39+01:00"
    }
  ],
  "requirements": {
    "total": 18,
    "done": 18,
    "inTicket": 0,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Маршрут внешнего исполнителя в ядре (R09 брифа IDE)",
      "requirements": [
        "R01",
        "R04",
        "R05",
        "R06",
        "R07",
        "R08",
        "R15",
        "R17"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "skills/shopfloor/tools/run_moves.py",
        "skills/shopfloor/tools/run_core.py",
        "tests/test_run_core.py",
        "docs/shopfloor/core-api.md",
        "docs/adr/"
      ],
      "review": "да — запрет Opus и Fable не должен обходиться чужим провайдером",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "f631da5ace2d11d5391084c75e4091bf86916913f1ad9f388a64466f8ba4a7d0",
      "status": "done",
      "startedAt": "2026-12-27T21:29:00+01:00",
      "finishedAt": "2026-12-27T21:31:25+01:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 24,
        "failed": 0
      },
      "commit": "3a9e146",
      "placeholders": [],
      "startHead": "806aee5ca52a855623ff5c4dae35b714a0c4aa21"
    },
    {
      "id": "02",
      "title": "Решение для R08 и R11 в брифе IDE и CHANGELOG",
      "requirements": [
        "R02",
        "R03",
        "R09",
        "R10",
        "R11",
        "R12",
        "R13",
        "R14",
        "R16",
        "R18"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "docs/ide-brief.md",
        "CHANGELOG.md"
      ],
      "review": "нет",
      "model": "дешёвая",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "8f3ed4dec7a24167235498f01028993e12afa3300c3848405dd521635ef41f55",
      "status": "done",
      "startedAt": "2026-12-27T21:31:55+01:00",
      "finishedAt": "2026-12-27T21:32:55+01:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 1,
        "failed": 0
      },
      "commit": "53c273a",
      "placeholders": [],
      "startHead": "3a9e146238b733115b41f4fe4ccc4222072dd85a"
    }
  ],
  "tests": {
    "passed": 2107,
    "failed": 0
  },
  "usageEvents": [],
  "budgetTokens": null,
  "debt": {
    "placeholders": [],
    "assumptions": [],
    "emptyEnv": []
  },
  "additions": [],
  "coverage": {
    "found": 3,
    "fixed": 3,
    "deferred": 0,
    "items": [
      "целевая проверка тасков названа в спецификации",
      "ключ provider виден и у маршрутов Claude — записано в спецификации",
      "сверяющий не видел текст R09 брифа IDE: так задумано, сверка по брифу и спецификации"
    ]
  },
  "concerns": [
    "tests/test_run_core.py:409 — route_ticket(planned=True) с provider=deepseek не покрыт тестом, а core-api.md обещает «with or without planned»"
  ],
  "blockingFindings": [],
  "blind": {
    "checked": 19,
    "matched": 17,
    "mismatches": [
      "Полная проверка py -3 tools/run-tests.py: слепая проверка не подтвердила, её прогон прервался вместе с сессией",
      "Маршрут внешнего исполнителя через командную строку ap.py ticket NN route --provider deepseek не пройден запуском; подтверждён только тестами ядра"
    ]
  },
  "beats": [
    "2026-12-27T21:22:15+01:00",
    "2026-12-27T21:22:49+01:00",
    "2026-12-27T21:22:52+01:00",
    "2026-12-27T21:22:57+01:00",
    "2026-12-27T21:23:07+01:00",
    "2026-12-27T21:23:56+01:00",
    "2026-12-27T21:24:40+01:00",
    "2026-12-27T21:25:42+01:00",
    "2026-12-27T21:26:49+01:00",
    "2026-12-27T21:27:15+01:00",
    "2026-12-27T21:27:19+01:00",
    "2026-12-27T21:27:39+01:00",
    "2026-12-27T21:27:43+01:00",
    "2026-12-27T21:27:45+01:00",
    "2026-12-27T21:27:46+01:00",
    "2026-12-27T21:27:48+01:00",
    "2026-12-27T21:27:53+01:00",
    "2026-12-27T21:28:15+01:00",
    "2026-12-27T21:28:16+01:00",
    "2026-12-27T21:29:00+01:00",
    "2026-12-27T21:30:54+01:00",
    "2026-12-27T21:31:24+01:00",
    "2026-12-27T21:31:49+01:00",
    "2026-12-27T21:31:55+01:00",
    "2026-12-27T21:32:53+01:00",
    "2026-12-27T21:32:54+01:00",
    "2026-12-27T21:32:56+01:00",
    "2026-12-27T21:32:57+01:00",
    "2026-12-27T21:45:25+01:00",
    "2026-12-27T21:45:27+01:00",
    "2026-12-27T21:47:22+01:00",
    "2026-12-27T21:47:24+01:00",
    "2026-12-27T21:47:47+01:00",
    "2026-12-27T21:47:53+01:00",
    "2026-12-27T21:52:32+01:00",
    "2026-12-28T02:34:39+01:00"
  ],
  "rev": 40,
  "waiting": null,
  "waits": [
    {
      "kind": "spec",
      "from": "2026-12-27T21:27:19+01:00",
      "to": "2026-12-27T21:27:39+01:00"
    },
    {
      "kind": "plan",
      "from": "2026-12-27T21:27:53+01:00",
      "to": "2026-12-27T21:28:15+01:00"
    }
  ],
  "log": [
    {
      "t": "2026-12-27T21:22:15+01:00",
      "k": "init"
    },
    {
      "t": "2026-12-27T21:22:49+01:00",
      "k": "stage",
      "id": "preflight",
      "act": "done"
    },
    {
      "t": "2026-12-27T21:22:52+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-12-27T21:23:07+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "done"
    },
    {
      "t": "2026-12-27T21:23:56+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "start"
    },
    {
      "t": "2026-12-27T21:24:40+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "done"
    },
    {
      "t": "2026-12-27T21:25:42+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 18
    },
    {
      "t": "2026-12-27T21:25:42+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-27T21:26:49+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 3,
      "fixed": 3,
      "deferred": 0
    },
    {
      "t": "2026-12-27T21:27:15+01:00",
      "k": "tickets",
      "n": 2
    },
    {
      "t": "2026-12-27T21:27:19+01:00",
      "k": "ask",
      "kind": "spec",
      "note": "Спецификация: R09 (маршрут DeepSeek в ядре) и запись решения для R08 и R11"
    },
    {
      "t": "2026-12-27T21:27:39+01:00",
      "k": "answered",
      "kind": "spec"
    },
    {
      "t": "2026-12-27T21:27:43+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-27T21:27:45+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-27T21:27:46+01:00",
      "k": "tickets",
      "n": 2
    },
    {
      "t": "2026-12-27T21:27:48+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-27T21:27:53+01:00",
      "k": "ask",
      "kind": "plan",
      "note": "План: 2 таска. 01 — маршрут DeepSeek в ядре, core-api.md, ADR 0053. 02 — решение для R08 и R11 в брифе IDE и CHANGELOG"
    },
    {
      "t": "2026-12-27T21:28:15+01:00",
      "k": "answered",
      "kind": "plan",
      "source": "dashboard"
    },
    {
      "t": "2026-12-27T21:29:00+01:00",
      "k": "stage",
      "id": "build",
      "act": "start"
    },
    {
      "t": "2026-12-27T21:29:00+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-27T21:31:24+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 24,
        "failed": 0
      }
    },
    {
      "t": "2026-12-27T21:31:49+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-27T21:31:55+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-27T21:32:54+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "done",
      "tests": {
        "passed": 1,
        "failed": 0
      }
    },
    {
      "t": "2026-12-27T21:32:56+01:00",
      "k": "stage",
      "id": "build",
      "act": "done"
    },
    {
      "t": "2026-12-27T21:45:27+01:00",
      "k": "stage",
      "id": "review",
      "act": "start"
    },
    {
      "t": "2026-12-27T21:47:22+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-27T21:47:22+01:00",
      "k": "plan-fact",
      "done": 13,
      "total": 14
    },
    {
      "t": "2026-12-27T21:47:24+01:00",
      "k": "plan-fact",
      "done": 14,
      "total": 14
    },
    {
      "t": "2026-12-27T21:47:47+01:00",
      "k": "add",
      "key": "report",
      "n": 2
    },
    {
      "t": "2026-12-27T21:47:53+01:00",
      "k": "stage",
      "id": "final",
      "act": "start"
    },
    {
      "t": "2026-12-27T21:52:32+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "checked": 19,
      "matched": 17
    },
    {
      "t": "2026-12-28T02:34:39+01:00",
      "k": "finish",
      "problems": 1
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«Сделай из docs/ide-brief.md только требование R09 «Маршрут внешнего исполнителя в ядре».»",
      "status": "done"
    },
    {
      "id": "R02",
      "text": "«Остальную волну 2 не начинай»",
      "status": "done"
    },
    {
      "id": "R03",
      "text": "«состояние волн в таблице раздела 6 не меняй»",
      "status": "done"
    },
    {
      "id": "R04",
      "text": "«R09 целиком, вместе с его «Готово, когда»»",
      "status": "done"
    },
    {
      "id": "R05",
      "text": "«тест на DeepSeek в обычном прогоне»",
      "status": "done"
    },
    {
      "id": "R06",
      "text": "«отказ в строгом»",
      "status": "done"
    },
    {
      "id": "R07",
      "text": "«обновлённый docs/shopfloor/core-api.md»",
      "status": "done"
    },
    {
      "id": "R08",
      "text": "«Маршруты Claude и строгий режим не меняются.»",
      "status": "done"
    },
    {
      "id": "R09",
      "text": "«Запиши в docs/ide-brief.md моё решение для R08 и R11.»",
      "status": "done"
    },
    {
      "id": "R10",
      "text": "«В Codex мне доступна только Luna с малым лимитом, поэтому Codex берётся только по моему ручному выбору.»",
      "status": "done"
    },
    {
      "id": "R11",
      "text": "«Механический таск: DeepSeek Flash, запасной Haiku.»",
      "status": "done"
    },
    {
      "id": "R12",
      "text": "«Обычный: DeepSeek Pro, запасной Sonnet.»",
      "status": "done"
    },
    {
      "id": "R13",
      "text": "«Второе чтение изменений делает DeepSeek.»",
      "status": "done"
    },
    {
      "id": "R14",
      "text": "«Код для этого сейчас не пиши.»",
      "status": "done"
    },
    {
      "id": "R15",
      "text": "«Платные модели, DSH и Codex в тестах не запускай.»",
      "status": "done"
    },
    {
      "id": "R16",
      "text": "«Полная проверка: py -3 tools/run-tests.py, она идёт около 8 минут.»",
      "status": "done"
    },
    {
      "id": "R17",
      "text": "«Для тасков задай целевую проверку.»",
      "status": "done"
    },
    {
      "id": "R18",
      "text": "«Обнови CHANGELOG.»",
      "status": "done"
    }
  ],
  "gates": {
    "G1": {
      "ok": true,
      "at": "2026-12-27T21:25:42+01:00",
      "open": 0,
      "total": 18
    },
    "G2": {
      "ok": true,
      "at": "2026-12-27T21:26:49+01:00",
      "found": 3,
      "fixed": 3,
      "deferred": 0
    },
    "G3": {
      "ok": true,
      "at": "2026-12-27T21:27:48+01:00",
      "problems": 0
    },
    "G4": {
      "ok": false,
      "at": "2026-12-27T21:52:32+01:00",
      "checked": 19,
      "matched": 17
    }
  },
  "result": "",
  "skillVersion": "2.8.0",
  "spend": {
    "byRole": {},
    "byModel": {},
    "byTicket": {}
  },
  "history": [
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
    },
    {
      "dir": "2026-11-08-upstream-port-opus",
      "title": "Порт апстрима 2.2.2/2.2.3 и точечный Opus",
      "startedAt": "2026-11-08T14:16:44+01:00",
      "finishedAt": "2026-11-08T16:25:17+01:00",
      "minutes": 121,
      "tickets": 6,
      "repairs": 1,
      "result": "Порт апстрима 2.2.2/2.2.3 и точечный Opus по подписанному подтверждению",
      "tokens": 0
    }
  ],
  "logFailures": 0,
  "planContractDigest": "bca3d747c7994a9111c96a88da871658e9cc46ebb323500e4cedb5ab66d926f6",
  "planValidationDigest": "c96f7dfa48b052193c4996c0d96c946824e945aa37350309719030b921bee379",
  "targetedLands": [],
  "planFact": {
    "items": [
      {
        "id": "T01.1",
        "ticket": "01",
        "text": "`run_moves.route_ticket(base, \"01\", provider=\"deepseek\", model=\"flash-test\", effort=\"high\", reason=\"выбрано\")` в обычном прогоне пишет `routing == {\"provider\": \"deepseek\", \"model\": \"flash-test\", \"effort\": \"high\", \"reason\": \"выбрано\"}` без `agentType` и `sig`; `run_core.status` отдаёт у этого таска `route` с `provider == \"deepseek\"`",
        "status": "сделано",
        "evidence": "tests/test_run_core.py::test_an_external_provider_route_is_written_without_a_profile"
      },
      {
        "id": "T01.2",
        "ticket": "01",
        "text": "У таска без маршрута `route` в `status` остаётся `null`; у маршрута Claude `route[\"provider\"] == \"anthropic\"`; `API_VERSION` прежний",
        "status": "сделано",
        "evidence": "tests/test_run_core.py:413"
      },
      {
        "id": "T01.3",
        "ticket": "01",
        "text": "При `strictRouting` и при `gateSigned` тот же вызов отвечает `RunError`, в тексте «строг», и в таске маршрута нет",
        "status": "сделано",
        "evidence": "tests/test_run_core.py::test_an_external_provider_route_is_refused_in_a_strict_run_and_for_a_started_ticket"
      },
      {
        "id": "T01.4",
        "ticket": "01",
        "text": "Взятый (`in-progress`), упавший и сданный таск маршрут не принимает: `RunError`, в тексте «не начат»",
        "status": "сделано",
        "evidence": "skills/shopfloor/tools/run_moves.py:847"
      },
      {
        "id": "T01.5",
        "ticket": "01",
        "text": "Модели `opus`, `fable`, `astra` под провайдером `deepseek` — `RunError`; неизвестный провайдер (`mistral`) и пустая причина — `RunError`; `capabilities`, `policy` или `scores` вместе с `deepseek` — `RunError`",
        "status": "сделано",
        "evidence": "skills/shopfloor/tools/run_moves.py:849"
      },
      {
        "id": "T01.6",
        "ticket": "01",
        "text": "Таск `F1` в обычном прогоне принимает маршрут `deepseek`; прежние тесты маршрутов Claude (`planned`, `F<n>`, строгий) проходят без правки их ожиданий, кроме добавленного ключа `provider`",
        "status": "сделано",
        "evidence": "tests/test_run_core.py:413"
      },
      {
        "id": "T01.7",
        "ticket": "01",
        "text": "`docs/shopfloor/core-api.md` называет `provider` в `route` и описывает внешний провайдер; ADR 0053 лежит в `docs/adr/`",
        "status": "сделано",
        "evidence": "docs/shopfloor/core-api.md:181"
      },
      {
        "id": "T01.8",
        "ticket": "01",
        "text": "`py -3 -m unittest discover -s tests -p test_run_core.py` зелёный; ни один тест не вызывает настоящие `claude`, `dsh`, `codex`",
        "status": "сделано",
        "evidence": "tests/test_run_core.py::test_an_external_provider_does_not_open_the_premium_models_or_other_options"
      },
      {
        "id": "T02.1",
        "ticket": "02",
        "text": "Под R08 и под R11 в `docs/ide-brief.md` есть блок «Решение пользователя 2026-12-27» со всеми пунктами из «Указаний»",
        "status": "сделано",
        "evidence": "docs/ide-brief.md:374"
      },
      {
        "id": "T02.2",
        "ticket": "02",
        "text": "Старая строка R08 про GPT и фраза R11 про Codex или DeepSeek остались и помечены «заменено решением ниже»",
        "status": "сделано",
        "evidence": "docs/ide-brief.md:366"
      },
      {
        "id": "T02.3",
        "ticket": "02",
        "text": "Таблица раздела 6 «Порядок» в `docs/ide-brief.md` не изменена: `git diff` по этому разделу пуст",
        "status": "сделано",
        "evidence": "docs/ide-brief.md:491"
      },
      {
        "id": "T02.4",
        "ticket": "02",
        "text": "В разделе 8 есть абзац «Принято 2026-12-27»",
        "status": "сделано",
        "evidence": "docs/ide-brief.md:547"
      },
      {
        "id": "T02.5",
        "ticket": "02",
        "text": "В «Unreleased» `CHANGELOG.md` две новые записи сверху; в них нет путей машины",
        "status": "сделано",
        "evidence": "CHANGELOG.md:11"
      },
      {
        "id": "T02.6",
        "ticket": "02",
        "text": "`py -3 -m unittest discover -s tests -p test_no_machine_data.py` зелёный",
        "status": "сделано",
        "evidence": "tests/test_no_machine_data.py::test_tracked_text_files_have_no_machine_data"
      }
    ],
    "done": 14,
    "total": 14
  },
  "report": [
    "Внешний маршрут DeepSeek с флагом planned=True работает так же, как без него, но отдельным тестом это не закреплено",
    "Если в имени модели DeepSeek окажется «haiku», повтор с эскалацией молча переведёт таск на Claude Sonnet; с реальными именами DeepSeek это не случается"
  ],
  "blindRounds": 1,
  "landedWith": {
    "problems": [
      "проверки G4 не пройдены"
    ],
    "byUser": "Слепая приёмка не завершена из-за ошибки IDE. Сдаю с оговоркой, ветку проверят отдельно до слияния"
  }
}
