window.STATE =
{
  "schemaVersion": 1,
  "version": 2,
  "slug": "ide-wave0-probe",
  "dir": "2026-12-24-ide-wave0-probe--wip",
  "title": "IDE, волна 0: проба до кода",
  "mode": "semi",
  "depth": "normal",
  "kind": "task",
  "tier": "T0",
  "strictRouting": false,
  "gateSigned": false,
  "sequentialHost": false,
  "spendLedger": [],
  "isolateTickets": false,
  "briefFile": "2026-12-24-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "shopfloor",
  "skillDir": "C:/Users/crown/.agents/skills/shopfloor",
  "baseCommit": null,
  "startedAt": "2026-12-24T17:22:47+01:00",
  "updatedAt": "2026-12-24T17:27:20+01:00",
  "finishedAt": null,
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-12-24T17:22:47+01:00",
      "segments": [
        {
          "startedAt": "2026-12-24T17:22:47+01:00",
          "finishedAt": "2026-12-24T17:26:25+01:00"
        }
      ],
      "finishedAt": "2026-12-24T17:26:25+01:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-24T17:26:25+01:00",
          "finishedAt": "2026-12-24T17:26:25+01:00"
        }
      ],
      "startedAt": "2026-12-24T17:26:25+01:00",
      "finishedAt": "2026-12-24T17:26:25+01:00"
    },
    {
      "id": "briefing",
      "status": "skipped",
      "segments": [
        {
          "startedAt": "2026-12-24T17:26:25+01:00",
          "finishedAt": "2026-12-24T17:26:25+01:00"
        }
      ],
      "startedAt": "2026-12-24T17:26:25+01:00",
      "finishedAt": "2026-12-24T17:26:25+01:00",
      "note": "вопросов не потребовалось"
    },
    {
      "id": "spec",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-24T17:26:25+01:00",
          "finishedAt": "2026-12-24T17:27:19+01:00"
        }
      ],
      "startedAt": "2026-12-24T17:26:25+01:00",
      "finishedAt": "2026-12-24T17:27:19+01:00"
    },
    {
      "id": "plan",
      "status": "active",
      "segments": [
        {
          "startedAt": "2026-12-24T17:27:19+01:00",
          "finishedAt": null
        }
      ],
      "startedAt": "2026-12-24T17:27:19+01:00"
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
    "total": 18,
    "done": 0,
    "inTicket": 18,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Проба допущений `ide/probe.py`",
      "requirements": [
        "R01",
        "R02",
        "R03",
        "R04",
        "R05",
        "R06",
        "R07",
        "R08",
        "R09",
        "R10",
        "R11",
        "R12",
        "R13",
        "R14",
        "R15",
        "R16",
        "R17",
        "R18"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "ide/",
        "tests/test_ide_probe.py",
        "docs/ide/",
        "docs/ide-brief.md",
        ".github/workflows/"
      ],
      "review": "нет",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "6fea3c865089684eb49b2aa9be01f502c6e253f989c10013387aa0b15ca614e3",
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
        "score": 55,
        "factors": {
          "algorithm": 20,
          "coupling": 20,
          "uncertainty": 0,
          "context": 5,
          "testing": 10,
          "risk": 0
        },
        "reason": "score=55; profile=strong; high-risk=False; class=сложный; risk=обычный; why=двусторонний поток с чужой программой, потоки чтения, завершение потомков, семь разных опытов",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "6fea3c865089684eb49b2aa9be01f502c6e253f989c10013387aa0b15ca614e3",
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
    "2026-12-24T17:22:47+01:00",
    "2026-12-24T17:26:24+01:00",
    "2026-12-24T17:26:25+01:00",
    "2026-12-24T17:27:18+01:00",
    "2026-12-24T17:27:19+01:00",
    "2026-12-24T17:27:20+01:00"
  ],
  "rev": 12,
  "waiting": null,
  "waits": [],
  "log": [
    {
      "t": "2026-12-24T17:22:47+01:00",
      "k": "init"
    },
    {
      "t": "2026-12-24T17:26:25+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-12-24T17:26:25+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "skip",
      "note": "вопросов не потребовалось"
    },
    {
      "t": "2026-12-24T17:26:25+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 18
    },
    {
      "t": "2026-12-24T17:26:25+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-24T17:27:18+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 11,
      "fixed": 11,
      "deferred": 0
    },
    {
      "t": "2026-12-24T17:27:19+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-24T17:27:19+01:00",
      "k": "tier",
      "v": "T0"
    },
    {
      "t": "2026-12-24T17:27:19+01:00",
      "k": "tickets",
      "n": 1
    },
    {
      "t": "2026-12-24T17:27:20+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-24T17:27:20+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 1,
      "blocked": 1
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«Скрипт ide/probe.py на одноразовом репозитории в системной временной папке»",
      "status": "in-ticket"
    },
    {
      "id": "R02",
      "text": "«а) dsh headless правит файл, завершается с кодом 0 и отдаёт расход»",
      "status": "in-ticket"
    },
    {
      "id": "R03",
      "text": "«б) claude -p с навыком в режиме manual доходит до утверждённого плана и останавливается до первого таска; вопросы закрываются ответом программы»",
      "status": "in-ticket"
    },
    {
      "id": "R04",
      "text": "«в) codex exec --json правит файл и отдаёт расход»",
      "status": "in-ticket"
    },
    {
      "id": "R05",
      "text": "«г) опыт из раздела 2 повторяется на Windows 11»",
      "status": "in-ticket"
    },
    {
      "id": "R06",
      "text": "«д) новая сессия принимает собранную, но не проверенную сборку и доводит её до ревью и приёмки»",
      "status": "in-ticket"
    },
    {
      "id": "R07",
      "text": "«е) claude -p без личных настроек пользователя видит навык из копии IDE (список навыков есть в событии init), а правило ask перебивает разрешение, записанное в самом навыке»",
      "status": "in-ticket"
    },
    {
      "id": "R08",
      "text": "«ж) claude --max-budget-usd учитывает расход субагентов»",
      "status": "in-ticket"
    },
    {
      "id": "R09",
      "text": "«Там же замер на Windows 11: время run_core.status»",
      "status": "in-ticket"
    },
    {
      "id": "R10",
      "text": "«Платные запуски начинает только пользователь, командой ide/probe.py --execute»",
      "status": "in-ticket"
    },
    {
      "id": "R11",
      "text": "«Перед ними скрипт печатает, что и сколько раз будет запущено»",
      "status": "in-ticket"
    },
    {
      "id": "R12",
      "text": "«результат записан в docs/ide/probe.md словами «проверено», «не вышло» или «не запускалось»»",
      "status": "in-ticket"
    },
    {
      "id": "R13",
      "text": "«без --execute ни одна модель не вызвана»",
      "status": "in-ticket"
    },
    {
      "id": "R14",
      "text": "«DSH и Codex нужны только к волне 2. До неё их отсутствие — «не запускалось», а не ошибка»",
      "status": "in-ticket"
    },
    {
      "id": "R15",
      "text": "«Только стандартная библиотека Python. Код лежит в ide/ этого репозитория, тесты в tests/test_ide_.py. Навык от ide/ не зависит»",
      "status": "in-ticket"
    },
    {
      "id": "R16",
      "text": "«Закончив, поставить «на проверке», назвать, что и как проверить пользователю, и остановиться»",
      "status": "in-ticket"
    },
    {
      "id": "R17",
      "text": "«Предыдущую строку в состоянии «на проверке» отметить «принята» только при словах пользователя о том, что он её проверил»",
      "status": "in-ticket"
    },
    {
      "id": "R18",
      "text": "«Волны идут в ветке ide. Перед волной 0 она создаётся от свежего main»",
      "status": "in-ticket"
    }
  ],
  "gates": {
    "G1": {
      "ok": true,
      "at": "2026-12-24T17:26:25+01:00",
      "open": 0,
      "total": 18
    },
    "G2": {
      "ok": true,
      "at": "2026-12-24T17:27:18+01:00",
      "found": 11,
      "fixed": 11,
      "deferred": 0
    },
    "G3": {
      "ok": true,
      "at": "2026-12-24T17:27:20+01:00",
      "problems": 0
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
    },
    {
      "dir": "2026-11-06-r22d-run-log-hardening",
      "title": "Журнал надёжнее (R22d)",
      "startedAt": "2026-11-06T01:32:19+01:00",
      "finishedAt": "2026-11-06T02:18:42+01:00",
      "minutes": 46,
      "tickets": 2,
      "repairs": 0,
      "result": "Журнал прогона надёжнее: предупреждение без run_log.py, тест списка копирования, свод переживает испорченные строки, роль субагента в журнале",
      "tokens": 0
    },
    {
      "dir": "2026-11-06-claude-code-wave2-run-log",
      "title": "Волна 2: журнал прогона и дыры хука (R22, R22a–R22c)",
      "startedAt": "2026-11-06T00:27:56+01:00",
      "finishedAt": "2026-11-06T01:27:14+01:00",
      "minutes": 57,
      "tickets": 3,
      "repairs": 0,
      "result": "Журнал прогона и report-run, закрыты дыры хука git, accept-edit проверяет worktree",
      "tokens": 0
    },
    {
      "dir": "2026-11-05-claude-code-wave1",
      "title": "Правки по итогам сборки и Claude Code: волна 1 (R01–R06)",
      "startedAt": "2026-11-05T18:34:27+01:00",
      "finishedAt": "2026-11-05T21:34:44+01:00",
      "minutes": 76,
      "tickets": 2,
      "repairs": 2,
      "result": "Волна 1: отпечатки тасков, accept-edit, запрет git stash у исполнителей, проверка путей и версии Claude Code",
      "tokens": 0
    }
  ],
  "logFailures": 0,
  "planContractDigest": "20527f6c161261bb8db3a0a4a5c79f56efabfa168cde09eae012218fafb08c66",
  "planValidationDigest": "88de3e9bad88ab01c3375cf800197f5ff0e3a3481346031387540071c7b41d0e"
}
