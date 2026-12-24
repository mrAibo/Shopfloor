window.STATE =
{
  "schemaVersion": 1,
  "version": 2,
  "slug": "ide-wave1a-engine",
  "dir": "2026-12-24-ide-wave1a-engine--wip",
  "title": "IDE, волна 1а: двигатель",
  "mode": "semi",
  "depth": "normal",
  "kind": "task",
  "tier": "T2",
  "strictRouting": false,
  "gateSigned": false,
  "sequentialHost": false,
  "spendLedger": [],
  "isolateTickets": false,
  "briefFile": "2026-12-24-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "shopfloor",
  "skillDir": "C:/Users/crown/Downloads/Projects/Shopfloor_new/skills/shopfloor",
  "baseCommit": "95fb8a6",
  "startedAt": "2026-12-24T22:35:26+01:00",
  "updatedAt": "2026-12-24T22:47:51+01:00",
  "finishedAt": null,
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-12-24T22:35:26+01:00",
      "segments": [
        {
          "startedAt": "2026-12-24T22:35:26+01:00",
          "finishedAt": "2026-12-24T22:35:28+01:00"
        }
      ],
      "finishedAt": "2026-12-24T22:35:28+01:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-24T22:35:28+01:00",
          "finishedAt": "2026-12-24T22:37:48+01:00"
        }
      ],
      "startedAt": "2026-12-24T22:35:28+01:00",
      "finishedAt": "2026-12-24T22:37:48+01:00"
    },
    {
      "id": "briefing",
      "status": "skipped",
      "segments": [
        {
          "startedAt": "2026-12-24T22:37:47+01:00",
          "finishedAt": "2026-12-24T22:37:47+01:00"
        }
      ],
      "startedAt": "2026-12-24T22:37:47+01:00",
      "finishedAt": "2026-12-24T22:37:47+01:00",
      "note": "вопросов не потребовалось: решения раздела 8 брифа приняты"
    },
    {
      "id": "spec",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-24T22:37:48+01:00",
          "finishedAt": "2026-12-24T22:39:20+01:00"
        },
        {
          "startedAt": "2026-12-24T22:46:06+01:00",
          "finishedAt": "2026-12-24T22:39:20+01:00"
        },
        {
          "startedAt": "2026-12-24T22:47:40+01:00",
          "finishedAt": "2026-12-24T22:39:20+01:00"
        }
      ],
      "startedAt": "2026-12-24T22:37:48+01:00",
      "finishedAt": "2026-12-24T22:47:40+01:00"
    },
    {
      "id": "plan",
      "status": "active",
      "segments": [
        {
          "startedAt": "2026-12-24T22:39:20+01:00",
          "finishedAt": null
        }
      ],
      "startedAt": "2026-12-24T22:39:20+01:00"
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
    "total": 61,
    "done": 0,
    "inTicket": 61,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Защита посадки в ядре",
      "requirements": [
        "R01",
        "R02",
        "R08",
        "R10",
        "R13",
        "R14",
        "R17",
        "R18",
        "R19",
        "R20",
        "R22",
        "R23",
        "R24",
        "R44"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "skills/shopfloor/tools/",
        "skills/shopfloor/phases/",
        "docs/shopfloor/",
        "docs/adr/",
        "tests/test_land_guard.py",
        "tests/test_process_containment.py",
        "tests/test_run_core.py",
        "tests/test_land_failures.py",
        "tests/test_land_targeted.py",
        "tests/test_text_split.py",
        "tests/test_ap.py"
      ],
      "review": "да — фундамент",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "aa4126b9cccdb59821203b5055aacd6a1d62e294e52a1c0f8fc64cfd46791f06",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "01",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "xhigh",
        "effortEnforced": null,
        "profile": "critical",
        "score": 65,
        "factors": {
          "algorithm": 20,
          "coupling": 20,
          "uncertainty": 0,
          "context": 5,
          "testing": 10,
          "risk": 10
        },
        "reason": "score=65; profile=critical; high-risk=True; class=сложный; risk=высокий; why=код безопасности в посадке: порядок сверок, Job Object на Windows, состав коммита, старые тесты должны остаться зелёными",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "aa4126b9cccdb59821203b5055aacd6a1d62e294e52a1c0f8fc64cfd46791f06",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    },
    {
      "id": "02",
      "title": "Права агента",
      "requirements": [
        "R26",
        "R27",
        "R28",
        "R29",
        "R30",
        "R31",
        "R32",
        "R33",
        "R34",
        "R35",
        "R36",
        "R60"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "ide/rights.py",
        "ide/shell.py",
        "ide/hook.py",
        "ide/probe.py",
        "tests/test_ide_rights.py",
        "tests/test_ide_probe.py"
      ],
      "review": "да — права: решает, что модель делает без спроса",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "7848d5f51e05b11f9cd05202dec0fd3a1c8858c94a38b11b826b7c1ec7dade6a",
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
        "score": 65,
        "factors": {
          "algorithm": 20,
          "coupling": 20,
          "uncertainty": 0,
          "context": 5,
          "testing": 10,
          "risk": 10
        },
        "reason": "score=65; profile=critical; high-risk=True; class=сложный; risk=высокий; why=граница безопасности: разбор команд оболочки, обходы, два слоя правил",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "7848d5f51e05b11f9cd05202dec0fd3a1c8858c94a38b11b826b7c1ec7dade6a",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    },
    {
      "id": "03",
      "title": "Разрешения и исполнитель Claude",
      "requirements": [
        "R03",
        "R04",
        "R05",
        "R06",
        "R07",
        "R11",
        "R30",
        "R37",
        "R38",
        "R39",
        "R40",
        "R41",
        "R54",
        "R57",
        "R58"
      ],
      "blockedBy": [
        "01",
        "02"
      ],
      "wave": 3,
      "zone": [
        "ide/claude_stream.py",
        "ide/permits.py",
        "ide/home.py",
        "ide/executors/",
        "ide/probe.py",
        "tests/test_ide_permits.py",
        "tests/test_ide_executors.py",
        "tests/test_ide_probe.py",
        "tests/ide_fakes.py"
      ],
      "review": "да — деньги: запуск платных моделей",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "a1104362173fef9759dd07862e4963cab391278d1d5be7df8ce75aba7380f539",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "03",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "xhigh",
        "effortEnforced": null,
        "profile": "critical",
        "score": 65,
        "factors": {
          "algorithm": 20,
          "coupling": 20,
          "uncertainty": 0,
          "context": 5,
          "testing": 10,
          "risk": 10
        },
        "reason": "score=65; profile=critical; high-risk=True; class=сложный; risk=высокий; why=двусторонний поток с чужой программой, учёт платных запусков, ключи провайдеров",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "a1104362173fef9759dd07862e4963cab391278d1d5be7df8ce75aba7380f539",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    },
    {
      "id": "04",
      "title": "Журнал, снимки и отложенное",
      "requirements": [
        "R09",
        "R12",
        "R15",
        "R16",
        "R25",
        "R49",
        "R52",
        "R57"
      ],
      "blockedBy": [
        "03"
      ],
      "wave": 4,
      "zone": [
        "ide/journal.py",
        "ide/watch.py",
        "ide/aside.py",
        "ide/home.py",
        "tests/test_ide_watch.py"
      ],
      "review": "да — сверка перед git и чистка дерева: ошибка пропускает подмену или теряет файлы пользователя",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "f2a51a591d78da9487f18e99fffabd9940fdfe65ff5e9e29f1833ec469a8d891",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "04",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "xhigh",
        "effortEnforced": null,
        "profile": "critical",
        "score": 65,
        "factors": {
          "algorithm": 20,
          "coupling": 20,
          "uncertainty": 0,
          "context": 5,
          "testing": 10,
          "risk": 10
        },
        "reason": "score=65; profile=critical; high-risk=True; class=сложный; risk=высокий; why=сверка до первой команды git и удаление файлов только после проверенной копии, обе ошибки не видны сразу",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "f2a51a591d78da9487f18e99fffabd9940fdfe65ff5e9e29f1833ec469a8d891",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      }
    },
    {
      "id": "05",
      "title": "Цикл прогона и команда",
      "requirements": [
        "R09",
        "R15",
        "R16",
        "R21",
        "R25",
        "R42",
        "R43",
        "R45",
        "R46",
        "R47",
        "R48",
        "R49",
        "R50",
        "R51",
        "R52",
        "R53",
        "R55",
        "R56",
        "R58",
        "R59",
        "R61"
      ],
      "blockedBy": [
        "04"
      ],
      "wave": 5,
      "zone": [
        "ide/engine.py",
        "ide/console.py",
        "ide/run.py",
        "ide/home.py",
        "docs/ide/",
        "docs/ide-brief.md",
        "CHANGELOG.md",
        "AGENTS.md",
        ".github/workflows/",
        "tests/test_ide_engine.py",
        "tests/ide_fakes.py"
      ],
      "review": "нет",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "0d9f8357909bcede9b096ff1ea210f6854880201db6774b22cd5d38fd50cdf87",
      "status": "pending",
      "retries": 0,
      "repairs": 0,
      "plannedRouting": {
        "ticket": "05",
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "xhigh",
        "effortEnforced": null,
        "profile": "critical",
        "score": 65,
        "factors": {
          "algorithm": 20,
          "coupling": 20,
          "uncertainty": 0,
          "context": 5,
          "testing": 10,
          "risk": 10
        },
        "reason": "score=65; profile=critical; high-risk=True; class=сложный; risk=высокий; why=восстановление после сбоя на каждом шаге, сверка до git, без потери чужих правок",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "0d9f8357909bcede9b096ff1ea210f6854880201db6774b22cd5d38fd50cdf87",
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
    "found": 9,
    "fixed": 6,
    "deferred": 3,
    "items": [
      "Б-R17: выбор «оставить/отложить» при смене модели — волна 2, в «Вне рамок»",
      "Б-R23: песочницы DSH и Codex — волна 2, в «Вне рамок»",
      "Дополнение 5: порядок работы (G1, G2, tickets, check-plan, plan-models, коммит плана) — не свойство продукта, выполняется оркестратором"
    ]
  },
  "concerns": [],
  "blockingFindings": [],
  "blind": null,
  "beats": [
    "2026-12-24T22:35:26+01:00",
    "2026-12-24T22:35:28+01:00",
    "2026-12-24T22:37:47+01:00",
    "2026-12-24T22:37:48+01:00",
    "2026-12-24T22:39:20+01:00",
    "2026-12-24T22:39:21+01:00",
    "2026-12-24T22:40:28+01:00",
    "2026-12-24T22:40:29+01:00",
    "2026-12-24T22:40:30+01:00",
    "2026-12-24T22:46:06+01:00",
    "2026-12-24T22:46:45+01:00",
    "2026-12-24T22:47:27+01:00",
    "2026-12-24T22:47:28+01:00",
    "2026-12-24T22:47:31+01:00",
    "2026-12-24T22:47:40+01:00",
    "2026-12-24T22:47:41+01:00",
    "2026-12-24T22:47:42+01:00",
    "2026-12-24T22:47:47+01:00",
    "2026-12-24T22:47:51+01:00"
  ],
  "rev": 30,
  "waiting": null,
  "waits": [],
  "log": [
    {
      "t": "2026-12-24T22:35:26+01:00",
      "k": "init"
    },
    {
      "t": "2026-12-24T22:35:28+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-12-24T22:37:47+01:00",
      "k": "tier",
      "v": "T2"
    },
    {
      "t": "2026-12-24T22:37:47+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "skip",
      "note": "вопросов не потребовалось: решения раздела 8 брифа приняты"
    },
    {
      "t": "2026-12-24T22:37:48+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "open": 59,
      "total": 59
    },
    {
      "t": "2026-12-24T22:37:48+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-24T22:39:20+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-24T22:39:20+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 59
    },
    {
      "t": "2026-12-24T22:39:20+01:00",
      "k": "tickets",
      "n": 4
    },
    {
      "t": "2026-12-24T22:39:20+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-24T22:39:21+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 4,
      "blocked": 4
    },
    {
      "t": "2026-12-24T22:40:28+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 23,
      "fixed": 23,
      "deferred": 0
    },
    {
      "t": "2026-12-24T22:40:29+01:00",
      "k": "tickets",
      "n": 4
    },
    {
      "t": "2026-12-24T22:40:29+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-24T22:40:29+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-24T22:40:29+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-24T22:40:29+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-24T22:46:06+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 59
    },
    {
      "t": "2026-12-24T22:46:06+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-24T22:46:45+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 61
    },
    {
      "t": "2026-12-24T22:46:45+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-24T22:47:27+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "found": 9,
      "fixed": 6,
      "deferred": 2
    },
    {
      "t": "2026-12-24T22:47:27+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-24T22:47:28+01:00",
      "k": "tickets",
      "n": 5
    },
    {
      "t": "2026-12-24T22:47:28+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-24T22:47:28+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-24T22:47:28+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-24T22:47:28+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-24T22:47:31+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 5,
      "blocked": 5
    },
    {
      "t": "2026-12-24T22:47:40+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 61
    },
    {
      "t": "2026-12-24T22:47:40+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-24T22:47:40+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-24T22:47:41+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "found": 9,
      "fixed": 6,
      "deferred": 2
    },
    {
      "t": "2026-12-24T22:47:41+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-24T22:47:41+01:00",
      "k": "tickets",
      "n": 5
    },
    {
      "t": "2026-12-24T22:47:42+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-24T22:47:42+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 5,
      "blocked": 5
    },
    {
      "t": "2026-12-24T22:47:47+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 9,
      "fixed": 6,
      "deferred": 3
    },
    {
      "t": "2026-12-24T22:47:51+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 9,
      "fixed": 6,
      "deferred": 3
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«Сначала влей main в ide… в CHANGELOG оставь все записи, число тестов пересчитай через test_count.py --write»",
      "status": "in-ticket"
    },
    {
      "id": "R02",
      "text": "(Б-R07) «Первым таском идёт ADR: почему IDE допускает запуск, который spend_guard запрещает в строгом режиме»",
      "status": "in-ticket"
    },
    {
      "id": "R03",
      "text": "(Б-R07) «Без разрешения пользователя IDE не запускает ни одной модели. Разрешений два: на планирование, до плана, и на сборку… В каждом число запусков, время, предел токенов и срок»",
      "status": "in-ticket"
    },
    {
      "id": "R04",
      "text": "(Б-R07) «Предел токенов проверяется между запусками. Один запуск может его превысить… Экран говорит это словами»; «Субагентов внутри одной сессии число запусков не видит. Экран говорит это»",
      "status": "in-ticket"
    },
    {
      "id": "R05",
      "text": "(Б-R07) «--max-budget-usd — мягкий предел… IDE передаёт предел с запасом, ниже разрешённой суммы, а экран не называет его потолком»",
      "status": "in-ticket"
    },
    {
      "id": "R06",
      "text": "(Б-R07) «Нет данных о токенах — показывается «нет данных», действуют число запусков и время»",
      "status": "in-ticket"
    },
    {
      "id": "R07",
      "text": "(Б-R07) «чужое, истёкшее и исчерпанное разрешения отклоняются; разрешение на план не запускает таски; изменить лимит может только действие пользователя»",
      "status": "in-ticket"
    },
    {
      "id": "R08",
      "text": "(Б-R05) «из окружения проверки убираются ANTHROPIC_, OPENAI_, DEEPSEEK_, SHOPFLOOR_HOME и имена на _API_KEY, _TOKEN, _SECRET. Нужное проекту имя разрешается строкой в interfaces.md»",
      "status": "in-ticket"
    },
    {
      "id": "R09",
      "text": "(Б-R05) «IDE показывает имена и команды проверки перед сборкой, и действуют они только после согласия пользователя. Согласие относится к этим строкам, а не ко всему файлу»",
      "status": "in-ticket"
    },
    {
      "id": "R10",
      "text": "(Б-R05) «Правка действует и в навыке: красная проверка называет имена убранных переменных»",
      "status": "in-ticket"
    },
    {
      "id": "R11",
      "text": "(Б-R05) «Каждый исполнитель получает ключ только своего провайдера»",
      "status": "in-ticket"
    },
    {
      "id": "R12",
      "text": "(Б-R05) «До и после исполнителя сверяются действующие настройки git…, папка, из которой git берёт хуки, .claude/ и всё в .shopfloor/, что пишет не ядро… state.js, изменённый не ядром, — то же самое. Изменились — таск остановлен до запуска…",
      "status": "in-ticket"
    },
    {
      "id": "R13",
      "text": "(Б-R05) «Ядро и IDE хранят только отпечатки, а при показе изменений значения с адресами, заголовками и паролями скрываются»",
      "status": "in-ticket"
    },
    {
      "id": "R14",
      "text": "(Б-R05) «папку называет git rev-parse --git-path hooks. Если она внутри проекта, как у Husky, под сверку идут и скрипты, которые она вызывает (.husky/)»",
      "status": "in-ticket"
    },
    {
      "id": "R15",
      "text": "(Б-R05) «Тогда IDE показывает изменения, и пользователь принимает их или отклоняет. Без ответа таск стоит. Правки в .shopfloor/ так принять нельзя»",
      "status": "in-ticket"
    },
    {
      "id": "R16",
      "text": "(Б-R05) «Новых коммитов после исполнителя и после проверки быть не должно… Появились — остановка с вопросом. Следит за этим IDE»",
      "status": "in-ticket"
    },
    {
      "id": "R17",
      "text": "(Б-R05) «та же сверка повторяется сразу после проверки, до любой команды git, которая читает файлы проекта… До сверки разрешены только git config --list и git rev-parse»",
      "status": "in-ticket"
    },
    {
      "id": "R18",
      "text": "(Б-R05) «После коммита сверка идёт третий раз, и ядро сравнивает коммит с тем, что проверено… Изменилось только содержимое файлов таска… — проверка повторяется на том, что вошло в коммит. Появились другие файлы — таск не считается сделанны…",
      "status": "in-ticket"
    },
    {
      "id": "R19",
      "text": "(Б-R05) «сверка настроек git, хуков и содержимого коммита добавляется в ядро и действует и в навыке. За остальными файлами следит IDE: ядро получает от неё условие и проверяет его в тот же момент. state.js сравнивает само ядро… и только по…",
      "status": "in-ticket"
    },
    {
      "id": "R20",
      "text": "(Б-R05) «Процессы, оставшиеся после проверки, завершаются до сверки, и при успехе тоже»",
      "status": "in-ticket"
    },
    {
      "id": "R21",
      "text": "(Б-R05) «Граница: … Экран и документация говорят об этом прямо»",
      "status": "in-ticket"
    },
    {
      "id": "R22",
      "text": "(Б-R05) «тест-приманка не видит ключей; разрешённое имя доходит; хук, подложенный исполнителем или тестом во время проверки, не срабатывает; программа, вписанная тестом в .git/config или в личный ~/.gitconfig, не запускается»",
      "status": "in-ticket"
    },
    {
      "id": "R23",
      "text": "(Б-R05) «хук проекта, во время которого код таска подменил файлы, не даёт сделанного таска; коммит с форматтером проходит после повторной проверки»",
      "status": "in-ticket"
    },
    {
      "id": "R24",
      "text": "(Б-R05) «в журнале и на странице нет значений токенов из настроек git; фоновый процесс теста не доживает до коммита; state.js, изменённый тестом, останавливает посадку; изменения Husky дают вопрос»",
      "status": "in-ticket"
    },
    {
      "id": "R25",
      "text": "(Б-R05) «исполнитель, заменивший команду проверки, таск не сажает; запись IDE о построенном согласия не отменяет; существующие тесты зелёные»",
      "status": "in-ticket"
    },
    {
      "id": "R26",
      "text": "(Б-R23) «Права зависят от роли… исполнителю — нет: он не ведёт таски и не пишет в .shopfloor/. Из ap.py ему доступна только check-bypass»",
      "status": "in-ticket"
    },
    {
      "id": "R27",
      "text": "(Б-R23) «Без вопроса: чтение и правки внутри проекта, команды ap.py из списка роли, команды проверки, с которыми пользователь согласился»",
      "status": "in-ticket"
    },
    {
      "id": "R28",
      "text": "(Б-R23) «С вопросом, простыми словами и с точной командой: git commit исполнителя, удаление, действия вне проекта, установка пакетов, сеть, git push»",
      "status": "in-ticket"
    },
    {
      "id": "R29",
      "text": "(Б-R23) «Всегда отказ: прямая запись в state.js, инструменты .shopfloor/.py, хуки и настройки git, в том числе личные, и .claude/; чтение и запись ключей»",
      "status": "in-ticket"
    },
    {
      "id": "R30",
      "text": "(Б-R23) «Claude запускается в ручном режиме, без acceptEdits, и без личных настроек пользователя»",
      "status": "in-ticket"
    },
    {
      "id": "R31",
      "text": "(Б-R23) «Навык для планирования и ревью IDE передаёт сама, из своей копии»",
      "status": "in-ticket"
    },
    {
      "id": "R32",
      "text": "(Б-R23) «Группа «всегда отказ» задана запретами deny или хуком PreToolUse… Разрешающие правила из настроек самого проекта IDE показывает до запуска»",
      "status": "in-ticket"
    },
    {
      "id": "R33",
      "text": "(Б-R23) «Все команды ap.py и controller.py идут правилом ask, то есть через IDE… IDE сама отвечает «да» только командам из списка роли; незнакомая команда — вопрос»",
      "status": "in-ticket"
    },
    {
      "id": "R34",
      "text": "(Б-R23) «Пока сборка ждёт ответа пользователя, без вопроса проходят только чтение и await… answered, --by-user, opus approve и set mode= с любым значением, кроме manual, проходят, только если это решил сам пользователь»",
      "status": "in-ticket"
    },
    {
      "id": "R35",
      "text": "(Б-R23) «Непонятная или составная команда — вопрос, а не разрешение. Правила лежат в одном файле. Спросить негде, нет ни экрана, ни консоли, — исполнитель получает отказ вместо вопроса»",
      "status": "in-ticket"
    },
    {
      "id": "R36",
      "text": "(Б-R23) «тесты на каждую группу и на составную команду с опасной частью; разрешающее правило в личных настройках запрета не снимает; исполнитель не может отметить таск сделанным; при открытом ожидании плана stage build, ticket 01 start и s…",
      "status": "in-ticket"
    },
    {
      "id": "R37",
      "text": "(Б-R02) «Модуль ide/executors/: у каждого исполнителя probe(), command(ticket), run(...), usage(...), outcome(...). Реестр вместо списка openai|anthropic»",
      "status": "in-ticket"
    },
    {
      "id": "R38",
      "text": "(Б-R02) «process_containment получает подачу текста на вход, вывод по ходу работы и остановку по кнопке. По таймауту и «Стоп» завершаются и потомки»",
      "status": "in-ticket"
    },
    {
      "id": "R39",
      "text": "(Б-R02) «один набор тестов проходит на всех адаптерах с поддельными программами; неизвестный исполнитель даёт понятный отказ, а не трассировку»",
      "status": "in-ticket"
    },
    {
      "id": "R40",
      "text": "(Б-R04) «Claude (эта волна): claude -p с заданной моделью и усилием… Обмен с Claude Code лежит в одном модуле; незнакомая версия даёт предупреждение»",
      "status": "in-ticket"
    },
    {
      "id": "R41",
      "text": "(Б-R04) «codex_dispatch.py, gui_bridge.py и spend_guard.py не меняются»; «тесты разбора вывода; команда без разрешения R07 не запускается»",
      "status": "in-ticket"
    },
    {
      "id": "R42",
      "text": "(Б-R06) «Порядок: status → move_ticket start → исполнитель → сверка R05 → разбор его ответа → land_ticket → запись о построенном в interfaces.md. До волны 4 таски идут по одному, по зависимостям»",
      "status": "in-ticket"
    },
    {
      "id": "R43",
      "text": "(Б-R06) «Исполнитель любой модели получает одно и то же: prompts/executor.md, файл таска, названные в нём разделы спецификации, interfaces.md, зону и команду проверки… всё это IDE кладёт в задание сама»",
      "status": "in-ticket"
    },
    {
      "id": "R44",
      "text": "(Б-R06) «она добавляется в ядро… Запись хранится по номеру таска: повторный запуск заменяет её… Делается она только для посаженного таска… Строки «Полная проверка», «Целевая проверка» и разрешённые имена из ответа модели туда не переносятс…",
      "status": "in-ticket"
    },
    {
      "id": "R45",
      "text": "(Б-R06) «если IDE упала между посадкой и записью, после старта запись восстанавливается из её журнала»",
      "status": "in-ticket"
    },
    {
      "id": "R46",
      "text": "(Б-R06) «Ответ исполнителя: «готово» ведёт к посадке; «готово, но есть замечания» — к посадке, замечания видит пользователь; «заблокирован» и «не хватает данных» останавливают таск с вопросом пользователю. Ответ не разобран — один дозапрос…",
      "status": "in-ticket"
    },
    {
      "id": "R47",
      "text": "(Б-R06) «В 1а IDE называет такие таски в итоге, их ревью делает чат» (таски с «Ревью: да»)",
      "status": "in-ticket"
    },
    {
      "id": "R48",
      "text": "(Б-R06) «Красная проверка возвращается исполнителю с хвостом вывода, не больше двух раз… Коды refused, committed, busy и needs-check обрабатываются так, как описано в core-api.md; после committed посадка не повторяется»",
      "status": "in-ticket"
    },
    {
      "id": "R49",
      "text": "(Б-R06) «IDE записывает начало и конец каждого запуска. После перезапуска она показывает незавершённый таск и предлагает «продолжить» или «начать заново». Платный запуск сам не повторяется»",
      "status": "in-ticket"
    },
    {
      "id": "R50",
      "text": "(Б-R06) «поддельная сборка из пяти тасков доходит до коммита последнего (1а)…; второй таск видит, что построил первый; после дозапроса запись о таске одна, об упавшем таске записи нет; строка проверки из ответа модели в файл не попадает; «…",
      "status": "in-ticket"
    },
    {
      "id": "R51",
      "text": "(Б-R17) «Таск начинается на чистом дереве. .shopfloor/ в счёт не идёт… Чужие незакоммиченные правки — отказ с их списком, IDE их не трогает»",
      "status": "in-ticket"
    },
    {
      "id": "R52",
      "text": "(Б-R17) «При смене модели и «начать заново» пользователь видит, какие файлы изменил исполнитель, и выбирает: оставить или отложить. Отложенное сохраняется в папку IDE и восстанавливается; без копии ничего не удаляется»",
      "status": "in-ticket"
    },
    {
      "id": "R53",
      "text": "(Б-R20) «В 1а из этого есть одно: вернуть упавший таск, слова вводятся в консоли»; «пустой текст отклоняется»",
      "status": "in-ticket"
    },
    {
      "id": "R54",
      "text": "(Б-R21) «Своего входа у неё нет, ключей она не спрашивает и не хранит… Вход проверяется до первого запуска уже в 1а, сообщение идёт в консоль… без входа IDE называет команду, которой войти»",
      "status": "in-ticket"
    },
    {
      "id": "R55",
      "text": "(Б-R22) «Прогон, начатый в чате, IDE подхватывает с готового плана, и наоборот. Вместе они один прогон не ведут: если запись чужая и свежая, IDE только показывает состояние»; «план из чата доходит в IDE до коммитов, и чат принимает его на…",
      "status": "in-ticket"
    },
    {
      "id": "R56",
      "text": "«У 1а нет окна: прогон запускается одной командой, вопросы и разрешения идут в консоль»",
      "status": "in-ticket"
    },
    {
      "id": "R57",
      "text": "«Код лежит в ide/ этого репозитория, тесты в tests/test_ide_.py. Навык от ide/ не зависит. Только стандартная библиотека Python… IDE меняет его только через ядро… У себя, вне проекта, она хранит журнал запусков, разрешения и таблицу моделе…",
      "status": "in-ticket"
    },
    {
      "id": "R58",
      "text": "«Список закрытых папок есть и пуст: рабочие проекты в него вносит пользователь. Перед первым запуском каждого провайдера в проекте экран говорит, кому уйдёт код»",
      "status": "in-ticket"
    },
    {
      "id": "R59",
      "text": "«Закончив, поставить «на проверке», назвать, что и как проверить пользователю, и остановиться»; «Платные модели агент не запускает»; «PR сливает только пользователь»",
      "status": "in-ticket"
    },
    {
      "id": "R60",
      "text": "«В правах: поиск по проекту (инструмент Grep, grep -r, rg, git grep, маски вроде cat ) не должен показывать содержимое .env и ключей. Добавь тест.»",
      "status": "in-ticket"
    },
    {
      "id": "R61",
      "text": "«В 1а IDE отказывается работать с проектом, в котором лежит она сама. Добавь тест.»",
      "status": "in-ticket"
    }
  ],
  "gates": {
    "G1": {
      "ok": true,
      "at": "2026-12-24T22:47:40+01:00",
      "open": 0,
      "total": 61
    },
    "G3": {
      "ok": true,
      "at": "2026-12-24T22:47:42+01:00",
      "problems": 0
    },
    "G2": {
      "ok": true,
      "at": "2026-12-24T22:47:51+01:00",
      "found": 9,
      "fixed": 6,
      "deferred": 3
    },
    "G4": {
      "ok": false,
      "at": "2026-12-24T22:47:28+01:00",
      "reason": "plan-changed"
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
      "dir": "2026-12-24-ide-wave0-probe",
      "title": "IDE, волна 0: проба до кода",
      "startedAt": "2026-12-24T17:22:47+01:00",
      "finishedAt": "2026-12-24T18:37:02+01:00",
      "minutes": 74,
      "tickets": 2,
      "repairs": 2,
      "result": "Проба допущений IDE готова (ide/probe.py); платный запуск за пользователем",
      "tokens": 372621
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
    }
  ],
  "logFailures": 0,
  "planContractDigest": "c7ccc1e3303b3f68088923f82bec255971e379a6e5e785ce6ece7cce4c3bd700",
  "planValidationDigest": "6e4b46d831ec8998d567443da8fb6b84adaf8731b783ee09c3c2c3dcb0b3e845"
}
