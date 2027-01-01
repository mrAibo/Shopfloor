window.STATE =
{
  "schemaVersion": 1,
  "version": 2,
  "slug": "shopfloor-wave2",
  "dir": "2026-12-30-shopfloor-wave2",
  "title": "Сделай из docs/ide-brief.md только требование R32 «IDE из ч…",
  "mode": "manual",
  "depth": "normal",
  "kind": "task",
  "tier": "T2",
  "strictRouting": false,
  "gateSigned": false,
  "sequentialHost": false,
  "spendLedger": [],
  "isolateTickets": false,
  "briefFile": "2026-12-30-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "shopfloor",
  "skillDir": "C:\\Users\\crown\\Downloads\\Projects\\Shopfloor_new\\skills\\shopfloor",
  "baseCommit": "f9e2f37",
  "startedAt": "2026-12-30T02:38:48+01:00",
  "updatedAt": "2026-12-31T21:13:35+01:00",
  "finishedAt": "2026-12-31T21:13:35+01:00",
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-12-30T02:38:48+01:00",
      "segments": [
        {
          "startedAt": "2026-12-30T02:38:48+01:00",
          "finishedAt": "2026-12-30T02:40:47+01:00"
        }
      ],
      "finishedAt": "2026-12-30T02:40:47+01:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-30T02:40:47+01:00",
          "finishedAt": "2026-12-30T02:42:27+01:00"
        }
      ],
      "startedAt": "2026-12-30T02:40:47+01:00",
      "finishedAt": "2026-12-30T02:42:27+01:00"
    },
    {
      "id": "briefing",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-30T02:42:42+01:00",
          "finishedAt": "2026-12-30T02:47:30+01:00"
        }
      ],
      "startedAt": "2026-12-30T02:42:42+01:00",
      "finishedAt": "2026-12-30T02:47:30+01:00"
    },
    {
      "id": "spec",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-30T02:47:32+01:00",
          "finishedAt": "2026-12-30T02:48:27+01:00"
        }
      ],
      "startedAt": "2026-12-30T02:47:32+01:00",
      "finishedAt": "2026-12-31T13:36:28+01:00"
    },
    {
      "id": "plan",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-30T02:49:22+01:00",
          "finishedAt": "2026-12-30T02:52:07+01:00"
        }
      ],
      "startedAt": "2026-12-30T02:49:22+01:00",
      "finishedAt": "2026-12-30T02:52:07+01:00"
    },
    {
      "id": "build",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-30T02:52:07+01:00",
          "finishedAt": "2026-12-31T14:29:34+01:00"
        }
      ],
      "startedAt": "2026-12-30T02:52:07+01:00",
      "finishedAt": "2026-12-31T14:29:34+01:00"
    },
    {
      "id": "review",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-31T15:40:20+01:00",
          "finishedAt": "2026-12-31T15:45:21+01:00"
        }
      ],
      "startedAt": "2026-12-31T15:40:20+01:00",
      "finishedAt": "2026-12-31T15:45:21+01:00"
    },
    {
      "id": "final",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-31T15:45:21+01:00",
          "finishedAt": "2026-12-31T21:13:35+01:00"
        }
      ],
      "startedAt": "2026-12-31T15:45:21+01:00",
      "finishedAt": "2026-12-31T21:13:35+01:00"
    }
  ],
  "requirements": {
    "total": 40,
    "done": 40,
    "inTicket": 0,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "«Studio» вместо «IDE» в текстах окна и консоли",
      "requirements": [
        "R13",
        "R14"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "ide/",
        "tests/"
      ],
      "review": "нет",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "2bd03204b34c8b169e3d83708838bfb938563318badc88647ff9eb8d5a6235cd",
      "status": "done",
      "startedAt": "2026-12-31T04:46:40+01:00",
      "finishedAt": "2026-12-31T05:17:38+01:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 4,
        "failed": 0
      },
      "commit": "02ed4d2",
      "placeholders": [],
      "startHead": "f9e2f37de776800a2f037a49a0adef8c5c33059a"
    },
    {
      "id": "02",
      "title": "Вход агента на сервере окна: права, карточки, переключатель, ожидание, второй взгляд",
      "requirements": [
        "R05",
        "R06",
        "R07",
        "R08",
        "R09",
        "R10",
        "R11",
        "R12",
        "R23",
        "R24",
        "R25",
        "R26",
        "R27",
        "R28",
        "R29",
        "R30",
        "R31",
        "R33",
        "R34",
        "R35",
        "R36"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "ide/web.py",
        "ide/serve.py",
        "ide/plan.py",
        "ide/review.py",
        "ide/manifest_guard.py",
        "ide/agent_door.py",
        "ide/strings_ru.py",
        "ide/page/",
        "docs/ide/protocol.md",
        "tests/test_ide_agent.py",
        "tests/test_ide_web.py",
        "tests/test_ide_plan.py",
        "tests/test_ide_review.py"
      ],
      "review": "да — права агента: ошибка пустит программу к решению, которое принадлежит человеку (деньги, утверждение, чужие слова)",
      "model": "сложная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "db0f398f29bd250364be3b232e93714bcd4a6e515d135de87a6d4b70f7a72ca6",
      "status": "done",
      "startedAt": "2026-12-31T13:42:58+01:00",
      "finishedAt": "2026-12-31T14:11:39+01:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 184,
        "failed": 0
      },
      "commit": "33153e7",
      "placeholders": [],
      "startHead": "02ed4d25b28b25403fc8d7ef67116fb977ed2ce4"
    },
    {
      "id": "03",
      "title": "Команда агента `ide/agent.py`, навык Claude Code и сквозной тест",
      "requirements": [
        "R03",
        "R04",
        "R11",
        "R21",
        "R22",
        "R37",
        "R38",
        "R39",
        "R40"
      ],
      "blockedBy": [
        "02"
      ],
      "wave": 3,
      "zone": [
        "ide/agent.py",
        "ide/serve.py",
        "ide/claude/",
        "ide/strings_ru.py",
        "tests/test_ide_agent_cli.py",
        "tests/ide_fakes.py"
      ],
      "review": "нет",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "940af9e15ea968a289c99cdf78ecbcd0a143ffaa655b02c6d9e01e2273a33d4a",
      "status": "done",
      "startedAt": "2026-12-31T14:13:23+01:00",
      "finishedAt": "2026-12-31T14:28:11+01:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 96,
        "failed": 0
      },
      "commit": "3633742",
      "placeholders": [],
      "startHead": "33153e78ed99d5d962949d0d3a67267f9021c093"
    },
    {
      "id": "04",
      "title": "Инструкция в трёх README, docs/ide, CHANGELOG, карта и ADR",
      "requirements": [
        "R01",
        "R02",
        "R15",
        "R16",
        "R17",
        "R18",
        "R19",
        "R20",
        "R32"
      ],
      "blockedBy": [
        "03"
      ],
      "wave": 4,
      "zone": [
        "README.md",
        "README.ru.md",
        "README.de.md",
        "CHANGELOG.md",
        "docs/ide/agent.md",
        "docs/architecture.md",
        "AGENTS.md",
        "docs/adr/"
      ],
      "review": "нет",
      "model": "обычная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "d7623aba98516a2f25d3907831de71c5a2d6038a0750a878aef9a320a579f727",
      "status": "done",
      "startedAt": "2026-12-31T14:28:11+01:00",
      "finishedAt": "2026-12-31T14:29:34+01:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 18,
        "failed": 0
      },
      "commit": "4b7253e",
      "placeholders": [],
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
        "reason": "score=35; profile=balanced; high-risk=False; class=обычный; risk=обычный; why=тексты на трёх языках по уже готовому коду, главный риск — назвать готовым то, чего нет",
        "requiresReview": false,
        "status": "blocked",
        "fingerprint": "d7623aba98516a2f25d3907831de71c5a2d6038a0750a878aef9a320a579f727",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "3633742132ef09e544c0edd9b3ec1f95a9ab88fd"
    }
  ],
  "tests": {
    "passed": 2296,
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
    "found": 5,
    "fixed": 5,
    "deferred": 0,
    "items": []
  },
  "concerns": [
    "ide/plan.py:486 — пометка «задачу передал агент» пишется после _open_planner: обрыв между ними оставит прогон без пометки, и «отложена» по словам агента до утверждения плана пройдёт без карточки; ставить пометку до _open_planner (прогон после _prepare уже есть)",
    "ide/agent_door.py:208 — «второй взгляд» доверяет полю asked от агента: любые два слова открывают чтение и строку ленты «по просьбе пользователя»; сервер просьбу не проверяет (решение спецификации, но подпись «по просьбе пользователя» может быть неверной)"
  ],
  "blockingFindings": [],
  "blind": {
    "checked": 7,
    "matched": 7,
    "mismatches": []
  },
  "beats": [
    "2026-12-30T02:38:48+01:00",
    "2026-12-30T02:39:11+01:00",
    "2026-12-30T02:40:47+01:00",
    "2026-12-30T02:42:27+01:00",
    "2026-12-30T02:42:42+01:00",
    "2026-12-30T02:42:44+01:00",
    "2026-12-30T02:47:30+01:00",
    "2026-12-30T02:47:32+01:00",
    "2026-12-30T02:48:25+01:00",
    "2026-12-30T02:48:27+01:00",
    "2026-12-30T02:48:29+01:00",
    "2026-12-30T02:48:58+01:00",
    "2026-12-30T02:49:22+01:00",
    "2026-12-30T02:49:23+01:00",
    "2026-12-30T02:51:07+01:00",
    "2026-12-30T02:51:09+01:00",
    "2026-12-30T02:51:12+01:00",
    "2026-12-30T02:51:16+01:00",
    "2026-12-30T02:51:40+01:00",
    "2026-12-30T02:51:41+01:00",
    "2026-12-30T02:52:07+01:00",
    "2026-12-30T03:23:37+01:00",
    "2026-12-30T08:32:15+01:00",
    "2026-12-31T03:46:20+01:00",
    "2026-12-31T03:46:35+01:00",
    "2026-12-31T04:46:40+01:00",
    "2026-12-31T05:17:36+01:00",
    "2026-12-31T05:17:37+01:00",
    "2026-12-31T05:17:39+01:00",
    "2026-12-31T13:36:27+01:00",
    "2026-12-31T13:36:28+01:00",
    "2026-12-31T13:42:58+01:00",
    "2026-12-31T14:06:13+01:00",
    "2026-12-31T14:11:38+01:00",
    "2026-12-31T14:13:17+01:00",
    "2026-12-31T14:13:23+01:00",
    "2026-12-31T14:24:42+01:00",
    "2026-12-31T14:28:10+01:00",
    "2026-12-31T14:28:11+01:00",
    "2026-12-31T14:29:32+01:00",
    "2026-12-31T14:29:33+01:00",
    "2026-12-31T14:29:34+01:00",
    "2026-12-31T14:29:36+01:00",
    "2026-12-31T14:50:09+01:00",
    "2026-12-31T15:25:00+01:00",
    "2026-12-31T15:40:20+01:00",
    "2026-12-31T15:44:43+01:00",
    "2026-12-31T15:45:13+01:00",
    "2026-12-31T15:45:15+01:00",
    "2026-12-31T15:45:21+01:00",
    "2026-12-31T16:41:44+01:00",
    "2026-12-31T16:42:28+01:00",
    "2026-12-31T21:13:35+01:00"
  ],
  "rev": 62,
  "waiting": null,
  "waits": [
    {
      "kind": "briefing",
      "from": "2026-12-30T02:42:44+01:00",
      "to": "2026-12-30T02:47:30+01:00"
    },
    {
      "kind": "spec",
      "from": "2026-12-30T02:48:29+01:00",
      "to": "2026-12-30T02:48:58+01:00"
    },
    {
      "kind": "plan",
      "from": "2026-12-30T02:51:16+01:00",
      "to": "2026-12-30T02:51:40+01:00"
    },
    {
      "kind": "accept",
      "from": "2026-12-31T16:42:28+01:00",
      "to": "2026-12-31T21:13:35+01:00"
    }
  ],
  "log": [
    {
      "t": "2026-12-30T02:38:48+01:00",
      "k": "init"
    },
    {
      "t": "2026-12-30T02:40:47+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-12-30T02:42:27+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "done"
    },
    {
      "t": "2026-12-30T02:42:42+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "start"
    },
    {
      "t": "2026-12-30T02:42:44+01:00",
      "k": "ask",
      "kind": "briefing",
      "note": "три вопроса: что агент нажимает после плана, какие вопросы обычные, где лежит навык для Claude Code"
    },
    {
      "t": "2026-12-30T02:47:30+01:00",
      "k": "answered",
      "kind": "briefing"
    },
    {
      "t": "2026-12-30T02:47:30+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "done"
    },
    {
      "t": "2026-12-30T02:47:32+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 40
    },
    {
      "t": "2026-12-30T02:47:32+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-30T02:48:25+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 5,
      "fixed": 5,
      "deferred": 0
    },
    {
      "t": "2026-12-30T02:48:27+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-30T02:48:29+01:00",
      "k": "ask",
      "kind": "spec",
      "note": "спецификация R32 «Studio из чата»: .shopfloor/2026-12-30-shopfloor-wave2--wip/spec.md"
    },
    {
      "t": "2026-12-30T02:48:58+01:00",
      "k": "answered",
      "kind": "spec"
    },
    {
      "t": "2026-12-30T02:49:22+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-30T02:49:23+01:00",
      "k": "tier",
      "v": "T2"
    },
    {
      "t": "2026-12-30T02:51:07+01:00",
      "k": "tickets",
      "n": 4
    },
    {
      "t": "2026-12-30T02:51:09+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-30T02:51:12+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 4,
      "blocked": 4
    },
    {
      "t": "2026-12-30T02:51:16+01:00",
      "k": "ask",
      "kind": "plan",
      "note": "план R32: 4 таска в 4 волны — слова Studio, вход агента на сервере, команда agent.py с навыком и сквозным тестом, документы"
    },
    {
      "t": "2026-12-30T02:51:40+01:00",
      "k": "answered",
      "kind": "plan",
      "source": "dashboard"
    },
    {
      "t": "2026-12-30T02:52:07+01:00",
      "k": "stage",
      "id": "build",
      "act": "start"
    },
    {
      "t": "2026-12-30T02:52:07+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-30T08:32:15+01:00",
      "k": "ticket-reset",
      "id": "01",
      "reason": "ticket-edited"
    },
    {
      "t": "2026-12-30T08:32:15+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-30T08:32:15+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-30T08:32:15+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-30T08:32:15+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-31T03:46:20+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 40
    },
    {
      "t": "2026-12-31T03:46:20+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-31T03:46:35+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 5,
      "fixed": 5,
      "deferred": 0
    },
    {
      "t": "2026-12-31T04:46:40+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-31T05:17:37+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 4,
        "failed": 0
      }
    },
    {
      "t": "2026-12-31T05:17:39+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-31T13:36:27+01:00",
      "k": "ticket-reset",
      "id": "02",
      "reason": "ticket-edited"
    },
    {
      "t": "2026-12-31T13:36:27+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-31T13:36:27+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-31T13:36:27+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-31T13:36:27+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-31T13:36:27+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 40
    },
    {
      "t": "2026-12-31T13:36:27+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-31T13:36:28+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 5,
      "fixed": 5,
      "deferred": 0
    },
    {
      "t": "2026-12-31T13:42:58+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-31T14:11:38+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "done",
      "tests": {
        "passed": 184,
        "failed": 0
      }
    },
    {
      "t": "2026-12-31T14:13:17+01:00",
      "k": "add",
      "key": "concerns",
      "n": 2
    },
    {
      "t": "2026-12-31T14:13:23+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-31T14:28:10+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "done",
      "tests": {
        "passed": 96,
        "failed": 0
      }
    },
    {
      "t": "2026-12-31T14:28:11+01:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-31T14:29:33+01:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "done",
      "tests": {
        "passed": 18,
        "failed": 0
      }
    },
    {
      "t": "2026-12-31T14:29:34+01:00",
      "k": "stage",
      "id": "build",
      "act": "done"
    },
    {
      "t": "2026-12-31T15:40:20+01:00",
      "k": "stage",
      "id": "review",
      "act": "start"
    },
    {
      "t": "2026-12-31T15:44:43+01:00",
      "k": "plan-fact",
      "done": 34,
      "total": 34
    },
    {
      "t": "2026-12-31T15:45:13+01:00",
      "k": "add",
      "key": "report",
      "n": 2
    },
    {
      "t": "2026-12-31T15:45:15+01:00",
      "k": "add",
      "key": "report",
      "n": 2
    },
    {
      "t": "2026-12-31T15:45:21+01:00",
      "k": "stage",
      "id": "final",
      "act": "start"
    },
    {
      "t": "2026-12-31T16:41:44+01:00",
      "k": "gate",
      "g": "G4",
      "ok": true,
      "checked": 7,
      "matched": 7
    },
    {
      "t": "2026-12-31T16:42:28+01:00",
      "k": "ask",
      "kind": "accept",
      "note": "принять сдачу"
    },
    {
      "t": "2026-12-31T21:13:35+01:00",
      "k": "answered",
      "kind": "accept",
      "source": "dashboard"
    },
    {
      "t": "2026-12-31T21:13:35+01:00",
      "k": "finish",
      "result": "Shopfloor Studio теперь можно вести из чата с агентом (Claude Code, Codex, OpenCode), а в окне и консоли вместо «IDE» написано «Studio».",
      "problems": 0
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«Сделай из docs/ide-brief.md только требование R32 «IDE из чата», целиком, как там написано.»",
      "status": "done"
    },
    {
      "id": "R02",
      "text": "«R08, R10, R04 (Codex), R11, R28, R30 и R31 не начинай, состояние волн в таблице раздела 6 не меняй.»",
      "status": "done"
    },
    {
      "id": "R03",
      "text": "«Агент управляет Studio простыми командами в терминале: начать, показать состояние, подождать события, ответить на карточку, остановить.»",
      "status": "done"
    },
    {
      "id": "R04",
      "text": "«Окно и запуск из консоли работают как раньше.»",
      "status": "done"
    },
    {
      "id": "R05",
      "text": "«У агента свой вход с меньшими правами.»",
      "status": "done"
    },
    {
      "id": "R06",
      "text": "«Запреты списка «Только человек в окне» проверяет сервер, а не только команда.»",
      "status": "done"
    },
    {
      "id": "R07",
      "text": "«Адрес окна с токеном агенту не печатается.»",
      "status": "done"
    },
    {
      "id": "R08",
      "text": "«Для каждого запрета нужен тест на отказ, и отказ называет, что нажать в окне.»",
      "status": "done"
    },
    {
      "id": "R09",
      "text": "«На обычные вопросы агент отвечает, только если пользователь включил это в окне; по умолчанию выключено.»",
      "status": "done"
    },
    {
      "id": "R10",
      "text": "«В ленте видно, что ответил агент.»",
      "status": "done"
    },
    {
      "id": "R11",
      "text": "«Ожидание — одна команда: молчит до карточки, конца, остановки или своего предела времени.»",
      "status": "done"
    },
    {
      "id": "R12",
      "text": "««Второй взгляд» — только по просьбе пользователя, решений он не принимает.»",
      "status": "done"
    },
    {
      "id": "R13",
      "text": "«В текстах окна и консоли слово «IDE» замени на «Studio» или «Shopfloor Studio».»",
      "status": "done"
    },
    {
      "id": "R14",
      "text": "«Папку ide, имена команд, файлов и веток не переименовывай.»",
      "status": "done"
    },
    {
      "id": "R15",
      "text": "«Инструкция во всех трёх README (README.md, README.ru.md, README.de.md): как включить, что написать агенту, что остаётся за человеком.»",
      "status": "done"
    },
    {
      "id": "R16",
      "text": "«Подробности — в docs/ide, строка — в CHANGELOG.»",
      "status": "done"
    },
    {
      "id": "R17",
      "text": "«Несделанное готовым не называй.»",
      "status": "done"
    },
    {
      "id": "R18",
      "text": "«Платные модели, DSH и Codex в тестах не запускай.»",
      "status": "done"
    },
    {
      "id": "R19",
      "text": "«Полная проверка: py -3 tools/run-tests.py, около 10 минут.»",
      "status": "done"
    },
    {
      "id": "R20",
      "text": "«Для тасков задай целевую проверку.»",
      "status": "done"
    },
    {
      "id": "R21",
      "text": "«Пользователь пишет агенту «собери в IDE вот это», агент запускает IDE, передаёт задачу и сообщает, когда нужен человек.»",
      "status": "done"
    },
    {
      "id": "R22",
      "text": "«Их вызовет любая программа с доступом к терминалу: Claude Code, Codex, OpenCode. Управления мышью и снимков экрана для этого не нужно.»",
      "status": "done"
    },
    {
      "id": "R23",
      "text": "«Он может запустить IDE, передать задачу, прочитать ход и отчёт, остановить сборку.»",
      "status": "done"
    },
    {
      "id": "R24",
      "text": "«разрешить платный запуск и пределы»",
      "status": "done"
    },
    {
      "id": "R25",
      "text": "«утвердить план»",
      "status": "done"
    },
    {
      "id": "R26",
      "text": "«принять сдачу»",
      "status": "done"
    },
    {
      "id": "R27",
      "text": "«выбрать Opus, Fable или Astra»",
      "status": "done"
    },
    {
      "id": "R28",
      "text": "«согласиться на доплату»",
      "status": "done"
    },
    {
      "id": "R29",
      "text": "«снять или отложить требование»",
      "status": "done"
    },
    {
      "id": "R30",
      "text": "«вернуть упавший таск»",
      "status": "done"
    },
    {
      "id": "R31",
      "text": "«сдать с оговорками»",
      "status": "done"
    },
    {
      "id": "R32",
      "text": "«Это защита от ошибки, а не от умысла: программа с правами пользователя может больше.»",
      "status": "done"
    },
    {
      "id": "R33",
      "text": "«Прогон ведёт IDE, чат сам в state.js не пишет: правило R22 прежнее.»",
      "status": "done"
    },
    {
      "id": "R34",
      "text": "«по его просьбе агент после сборки читает отчёт и изменения и сам запускает проект.»",
      "status": "done"
    },
    {
      "id": "R35",
      "text": "«Замечания он показывает пользователю до сдачи, решений не принимает и приёмку IDE не заменяет.»",
      "status": "done"
    },
    {
      "id": "R36",
      "text": "«Экран пишет, та же это модель, что писала код, или другая»",
      "status": "done"
    },
    {
      "id": "R37",
      "text": "«Для Claude Code — короткая команда-навык поверх этих же команд. Остальным программам хватает справки в docs/ide/.»",
      "status": "done"
    },
    {
      "id": "R38",
      "text": "«тест проводит маленький проект с поддельным Claude от задачи до сдачи, где агент работает командами, а человек нажимает свои кнопки»",
      "status": "done"
    },
    {
      "id": "R39",
      "text": "«ожидание возвращается на карточке, конце и остановке»",
      "status": "done"
    },
    {
      "id": "R40",
      "text": "«Второй способ управлять той же IDE; отдельная программа и её окно остаются.»",
      "status": "done"
    }
  ],
  "gates": {
    "G1": {
      "ok": true,
      "at": "2026-12-31T13:36:27+01:00",
      "open": 0,
      "total": 40
    },
    "G2": {
      "ok": true,
      "at": "2026-12-31T13:36:28+01:00",
      "found": 5,
      "fixed": 5,
      "deferred": 0
    },
    "G3": {
      "ok": true,
      "at": "2026-12-31T13:36:27+01:00",
      "problems": 0
    },
    "G4": {
      "ok": true,
      "at": "2026-12-31T16:41:44+01:00",
      "checked": 7,
      "matched": 7
    }
  },
  "result": "Shopfloor Studio теперь можно вести из чата с агентом (Claude Code, Codex, OpenCode), а в окне и консоли вместо «IDE» написано «Studio».",
  "skillVersion": "2.8.0",
  "spend": {
    "byRole": {},
    "byModel": {},
    "byTicket": {}
  },
  "history": [
    {
      "dir": "2026-12-29-shopfloor-wave2",
      "title": "Сделай из docs/ide-brief.md только требование R03 «Исполнит…",
      "startedAt": "2026-12-29T17:23:03+01:00",
      "finishedAt": "2026-12-29T22:58:24+01:00",
      "minutes": 333,
      "tickets": 5,
      "repairs": 0,
      "result": "IDE теперь умеет отдавать таск исполнителю DeepSeek (DSH), а не останавливаться; живой таск на настоящем DSH ещё не выполнен.",
      "tokens": 0
    },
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
    }
  ],
  "logFailures": 0,
  "planContractDigest": "b57c9381c1434fc694d05745f1b141e6e8ad1670b5273e0d0b85582d5c19b82a",
  "planValidationDigest": "d9fef7a54dd9e2ca8c9a00a9063179045843a7d0cb3f06d3f0770ef4a98fc293",
  "targetedLands": [],
  "planFact": {
    "items": [
      {
        "id": "T01.1",
        "ticket": "01",
        "text": "`py -3 -m unittest discover -s tests -p test_studio_words.py` зелёный; на стартовом коммите он красный (в `strings_ru.py` десятки значений со словом «IDE»)",
        "status": "сделано",
        "evidence": "tests/test_studio_words.py:51"
      },
      {
        "id": "T01.2",
        "ticket": "01",
        "text": "В значениях констант `ide/strings_ru.py` и в `ide/page/strings.ru.js` слова «IDE» нет; вместо него «Studio» или «Shopfloor Studio»",
        "status": "сделано",
        "evidence": "tests/test_studio_words.py:56"
      },
      {
        "id": "T01.3",
        "ticket": "01",
        "text": "`py -3 ide/serve.py --help`, `py -3 ide/run.py --help` и сообщение `serve.py` о несуществующей папке проекта не содержат слова «IDE» (кроме путей `ide/…`)",
        "status": "сделано",
        "evidence": "tests/test_studio_words.py:60"
      },
      {
        "id": "T01.4",
        "ticket": "01",
        "text": "Папка `ide/`, имена файлов `ide/*.py`, имена команд (`serve.py`, `run.py`, `probe.py`), опции и ключи не изменились; `git diff --name-status` не показывает переименований файлов или папок",
        "status": "сделано",
        "evidence": "ide/serve.py:41"
      },
      {
        "id": "T01.5",
        "ticket": "01",
        "text": "Задания моделям не изменены: `plan.REDO`, `words.DROP`, `words.AGAIN` и правила сессий дословно прежние",
        "status": "сделано",
        "evidence": "ide/plan.py:78"
      },
      {
        "id": "T01.6",
        "ticket": "01",
        "text": "`py -3 -m unittest discover -s tests -p \"test_ide*.py\"` зелёный (тесты, сверявшие старые тексты, обновлены, а не ослаблены); ни один тест не запускает настоящие `claude`, `dsh`, `codex`",
        "status": "сделано",
        "evidence": "tests/test_ide_engine.py:384"
      },
      {
        "id": "T02.1",
        "ticket": "02",
        "text": "На каждый запрет — отдельный тест через токен агента по HTTP (`POST /api/agent/do` и ответ на карточку): `build` с `limits` и без; `reserve`; карточка разрешения/пределов; карточка утверждения спецификации и плана; карточка «Принять сдачу»; `plan` с моделью `opus`, `fable`, `astra` и `route`; карточка доплаты; слова `drop`; карточка сверки строки манифеста; `return` и слова `reset`; слова `finish`. Каждый — 403 `human-only`, `todo` содержит подпись настоящей кнопки окна, состояние прогона и карточка не изменились",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:465"
      },
      {
        "id": "T02.2",
        "ticket": "02",
        "text": "Неизвестное агентское действие, `restore`, `repo`, `check`, `open`, `agent-answers` и `continue` — тоже 403 `human-only`; `plan` не в фазе «задача» (идёт планирование или сборка, или прогон не сдан) — 403 с подсказкой «Продолжить» или «Начать сборку»",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:555"
      },
      {
        "id": "T02.3",
        "ticket": "02",
        "text": "Токен страницы на `/api/agent/*` и токен агента на `/api/state`, `/api/action`, `/api/answer`, `/api/words`, `/api/events` — 403; без токена, с чужим Host или Origin — 403; токена страницы нет ни в одном ответе агентского входа",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:398"
      },
      {
        "id": "T02.4",
        "ticket": "02",
        "text": "Переключатель выключен (по умолчанию): `answer` на обычную карточку — 403 `agent-answers-off` с подсказкой включить в окне; включён кнопкой страницы — ответ принят (200), карточка закрыта, в событии `answered` `by: \"agent\"`, в ленте строка «Ответил агент»; выключение возвращает отказ; новое окно снова выключено",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:599"
      },
      {
        "id": "T02.5",
        "ticket": "02",
        "text": "Включённый переключатель не открывает необычные карточки: `answer` на `ask`, `approve`, `form`, `text` и на `choose` из `_talk` с видом ожидания `action`/`stop`, на карточку застрявшего таска — 403 `human-only`; уже отвеченная или снятая — 409 `closed`; пустой ответ — 409 `closed`",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:638"
      },
      {
        "id": "T02.6",
        "ticket": "02",
        "text": "Ответ агента на вопрос планировщика не засчитан как слова пользователя: после него `manifest_guard` не принимает по нему `dropped` (тест на строку, снятую «словами» агента, получает карточку сверки), а ход модели получает «Ответ агента пользователя»",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:317"
      },
      {
        "id": "T02.7",
        "ticket": "02",
        "text": "`wait` возвращается: на новой открытой карточке; на конце движка (`finished`, с `code` и `reason`); на остановке (`stopped`); по сроку (`timeout`), и до события ничего не отдаёт; без работы и карточек — сразу `idle`; второй `wait` не повторяет рассказанную карточку; срок вне 1–3600 — 400",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:738"
      },
      {
        "id": "T02.8",
        "ticket": "02",
        "text": "`second-look`: без `asked` или с одним словом — 400/403; нет посаженных тасков — 409; иначе отчёт, таски с коммитами, «как запустить», `writers`, `same_model` (`same`/`other`/`unknown`), строка в ленте с «модель агента … та же / другая / не названа»; `state.js`, карточки и приёмка не меняются (сравнение отпечатка файла до и после)",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:986"
      },
      {
        "id": "T02.9",
        "ticket": "02",
        "text": "`close` останавливает сервер; `agent.json` создаётся с токеном агента, не содержит токена страницы, удаляется при выходе; `serve.py --url` по-прежнему печатает токен страницы, а без `--url` ни консоль, ни файл токена страницы не содержат",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:1160"
      },
      {
        "id": "T02.10",
        "ticket": "02",
        "text": "Окно без агента работает как раньше: прежние тесты из целевой проверки зелёные, `docs/ide/protocol.md` сверяется тестом, тесты `PageFiles` (подписи только из `strings.ru.js`, страница не строит HTML из текста и ничего не грузит снаружи) зелёные; в «Открытых местах» отчёта записано, что страница в браузере глазами не проверялась, если исполнитель её не открывал",
        "status": "сделано",
        "evidence": "tests/test_ide_web.py:651"
      },
      {
        "id": "T02.11",
        "ticket": "02",
        "text": "Выполнены пункты 1–5 раздела «Что доделать в этой попытке»",
        "status": "сделано",
        "evidence": "ide/plan.py:480"
      },
      {
        "id": "T02.12",
        "ticket": "02",
        "text": "Зелёная целевая проверка: `test_ide_[aw]*.py`, а из `test_ide_plan.py` и `test_ide_review.py` — только названные в строке проверки. Все `test_ide*.py` и полный прогон исполнитель не запускает: полный делает Studio перед ревью. Настоящие `claude`, `dsh`, `codex` не запускались",
        "status": "сделано",
        "evidence": "tests/test_ide_agent.py:44"
      },
      {
        "id": "T03.1",
        "ticket": "03",
        "text": "`agent.py start --task \"…\"` против окна без работающей Studio поднимает её отдельным процессом (в тесте — `--no-open`), ждёт `agent.json`, передаёт задачу; повторный `start` вторую Studio не запускает",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:304"
      },
      {
        "id": "T03.2",
        "ticket": "03",
        "text": "Вывод всех команд `agent.py` за весь сквозной тест не содержит токена страницы и подстроки `?t=`; `agent.json` с токеном агента лежит вне проекта",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:59"
      },
      {
        "id": "T03.3",
        "ticket": "03",
        "text": "Сквозной тест проходит маленький проект с поддельным Claude от `agent.py start --task` до сдачи: агент только командами, человек нажимает утверждение, пределы и приёмку; `wait` возвращается на карточке, на конце и на остановке (три проверки)",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:417"
      },
      {
        "id": "T03.4",
        "ticket": "03",
        "text": "Каждая команда-ловушка с именем запрета возвращает код 2 и подпись настоящей кнопки; `answer` на необычную карточку — код 2; на обычную при выключенном переключателе — код 2 с подсказкой включить в окне, при включённом — код 0 и в ленте «Ответил агент»",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:136"
      },
      {
        "id": "T03.5",
        "ticket": "03",
        "text": "Устаревший `agent.json` при мёртвой Studio: `state` и `wait` печатают «Studio не запущена: `start`» и выходят кодом 3, не зависая; обрыв сервера во время `wait` — код 3",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:246"
      },
      {
        "id": "T03.6",
        "ticket": "03",
        "text": "`second-look` без `--asked` — отказ (код 2 или 1 с пояснением), с ним — материал и строка «та же / другая модель» в ленте, прогон не меняется",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:215"
      },
      {
        "id": "T03.7",
        "ticket": "03",
        "text": "`ide/claude/shopfloor-studio/SKILL.md` есть; тест сверяет, что каждая команда `agent.py …` из него разбирается парсером `agent.py`; в навыке нет токена и пути машины",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:80"
      },
      {
        "id": "T03.8",
        "ticket": "03",
        "text": "`py -3 ide/serve.py --project ПУТЬ` (без `--no-browser`) и `py -3 ide/run.py --project ПУТЬ` работают как раньше: зелёная целевая проверка. Все `test_ide*.py`, `test_ide_engine.py` и полный прогон исполнитель не запускает: полный делает Studio перед ревью",
        "status": "сделано",
        "evidence": "ide/serve.py:340"
      },
      {
        "id": "T03.9",
        "ticket": "03",
        "text": "`py -3 -m unittest discover -s tests -p \"test_ide_agent*.py\"` зелёный; настоящие `claude`, `dsh`, `codex` и браузер не запускались",
        "status": "сделано",
        "evidence": "tests/test_ide_agent_cli.py:47"
      },
      {
        "id": "T04.1",
        "ticket": "04",
        "text": "В `README.md`, `README.ru.md`, `README.de.md` есть раздел об управлении Studio из чата, где названы: как включить, что написать агенту, что остаётся за человеком; строка «Planned, not working yet: driving Studio from a chat» и её переводы убраны",
        "status": "сделано",
        "evidence": "README.md:270"
      },
      {
        "id": "T04.2",
        "ticket": "04",
        "text": "В каждом README перечислены все восемь запретов (платный запуск и пределы, утверждение плана, приёмка, Opus/Fable/Astra, доплата, снятие или откладывание требования, возврат упавшего таска, сдача с оговорками) и сказано, что «Начать сборку» нажимает человек; ничего из нереализованного (Opus/Fable/Astra как кнопка, живой запуск) не названо готовым",
        "status": "сделано",
        "evidence": "README.md:286"
      },
      {
        "id": "T04.3",
        "ticket": "04",
        "text": "`docs/ide/agent.md` существует и описывает команды `start`, `state`, `wait`, `answer`, `stop`, `ticket`, `window`, `second-look`, права, переключатель и `agent.json`; все команды `agent.py`, названные в нём, есть в `ide/agent.py`",
        "status": "сделано",
        "evidence": "docs/ide/agent.md:15"
      },
      {
        "id": "T04.4",
        "ticket": "04",
        "text": "В `CHANGELOG.md` под «Unreleased» есть строка про Studio из чата со словами «Not done» о живом запуске; `py -3 .shopfloor/ap.py doc-check` не находит расхождений по этой строке",
        "status": "сделано",
        "evidence": "CHANGELOG.md:11"
      },
      {
        "id": "T04.5",
        "ticket": "04",
        "text": "`docs/architecture.md` и `AGENTS.md` называют `ide/agent.py` и `ide/agent_door.py`; есть `docs/adr/0055-studio-from-chat.md`",
        "status": "сделано",
        "evidence": "docs/architecture.md:50"
      },
      {
        "id": "T04.6",
        "ticket": "04",
        "text": "Таблица состояния волн раздела 6 `docs/ide-brief.md` не изменена (`git diff -- docs/ide-brief.md` пуст)",
        "status": "сделано",
        "evidence": "docs/ide-brief.md:1"
      },
      {
        "id": "T04.7",
        "ticket": "04",
        "text": "`py -3 -m unittest discover -s tests -p \"test_documentation_locales.py\"`, `test_no_machine_data.py` и `test_text_split.py` зелёные; платные модели не запускались",
        "status": "сделано",
        "evidence": "docs/ide/agent.md:1"
      }
    ],
    "done": 34,
    "total": 34
  },
  "report": [
    "Если закрыть Studio ровно в момент, когда агент передал задачу, после перезапуска Studio забудет, что задачу дал агент, а не человек; вред мал: план всё равно утверждает человек, отложенные требования ему показаны.",
    "«Второй взгляд» верит агенту на слово, что пользователь об этом просил: в ленте будет «по просьбе пользователя», даже если это не так (так решено в спецификации; защита от ошибки, не от умысла).",
    "Инструкция к Studio из чата (навык и README) не говорит, из какой папки запускать команды агента: они сработают из папки Shopfloor, а из папки проекта — нет.",
    "Запуск окна с ключами --no-browser и --url вместе не печатает адрес: окно работает, но попасть в него нечем."
  ],
  "blindRounds": 1
}
