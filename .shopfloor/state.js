window.STATE =
{
  "schemaVersion": 1,
  "version": 2,
  "slug": "ide-wave1b-screen",
  "dir": "2026-12-25-ide-wave1b-screen--wip",
  "title": "IDE, волна 1б: экран",
  "mode": "semi",
  "depth": "normal",
  "kind": "task",
  "tier": "T2",
  "strictRouting": false,
  "gateSigned": false,
  "sequentialHost": false,
  "spendLedger": [],
  "isolateTickets": false,
  "briefFile": "2026-12-25-brief.md",
  "memoryFile": "AGENTS.md",
  "memoryOwner": "shopfloor",
  "skillDir": "C:/Users/crown/Downloads/Projects/Shopfloor_new/skills/shopfloor",
  "baseCommit": "7cc0d6b",
  "startedAt": "2026-12-25T20:03:38+01:00",
  "updatedAt": "2026-12-26T09:22:33+01:00",
  "finishedAt": null,
  "stages": [
    {
      "id": "preflight",
      "status": "done",
      "startedAt": "2026-12-25T20:03:38+01:00",
      "segments": [
        {
          "startedAt": "2026-12-25T20:03:38+01:00",
          "finishedAt": "2026-12-25T20:03:58+01:00"
        }
      ],
      "finishedAt": "2026-12-25T20:03:58+01:00"
    },
    {
      "id": "manifest",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-25T20:03:58+01:00",
          "finishedAt": "2026-12-25T20:06:13+01:00"
        }
      ],
      "startedAt": "2026-12-25T20:03:58+01:00",
      "finishedAt": "2026-12-25T20:06:13+01:00"
    },
    {
      "id": "briefing",
      "status": "skipped",
      "segments": [
        {
          "startedAt": "2026-12-25T20:04:48+01:00",
          "finishedAt": "2026-12-25T20:04:48+01:00"
        }
      ],
      "startedAt": "2026-12-25T20:04:48+01:00",
      "finishedAt": "2026-12-25T20:04:48+01:00",
      "note": "развилок для вопроса нет: бриф закрыт; решения по деньгам помечены в плане на проверку"
    },
    {
      "id": "spec",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-25T20:06:13+01:00",
          "finishedAt": "2026-12-25T20:08:28+01:00"
        }
      ],
      "startedAt": "2026-12-25T20:06:13+01:00",
      "finishedAt": "2026-12-25T20:35:54+01:00"
    },
    {
      "id": "plan",
      "status": "done",
      "segments": [
        {
          "startedAt": "2026-12-25T20:08:28+01:00",
          "finishedAt": "2026-12-25T20:36:10+01:00"
        }
      ],
      "startedAt": "2026-12-25T20:08:28+01:00",
      "finishedAt": "2026-12-25T20:36:10+01:00"
    },
    {
      "id": "build",
      "status": "active",
      "segments": [
        {
          "startedAt": "2026-12-25T20:36:10+01:00",
          "finishedAt": null
        }
      ],
      "startedAt": "2026-12-25T20:36:10+01:00"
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
    "total": 49,
    "done": 49,
    "inTicket": 0,
    "inSpec": 0,
    "placeholder": 0,
    "deferred": 0,
    "dropped": 0
  },
  "tickets": [
    {
      "id": "01",
      "title": "Защита субагентов: remote и фактическая модель",
      "requirements": [
        "R01",
        "R02",
        "R03",
        "R04",
        "R05",
        "R42",
        "R49"
      ],
      "blockedBy": [],
      "wave": 1,
      "zone": [
        "ide/rights.py",
        "ide/claude_stream.py",
        "ide/executors/",
        "ide/probe.py",
        "docs/adr/",
        "tests/test_ide_rights.py",
        "tests/test_ide_executors.py",
        "tests/test_ide_probe.py"
      ],
      "review": "да — деньги",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "dad8cdc0cceeec79ca6fb3281c2a961f51a38e46a534437b2b40bc93ed329ff9",
      "status": "done",
      "startedAt": "2026-12-25T20:36:26+01:00",
      "finishedAt": "2026-12-25T21:29:22+01:00",
      "retries": 0,
      "repairs": 1,
      "repairFindings": [
        "пункт «и»: при остановке проверкой в подробностях нет причины, полей отклонённого ответа и ранней модели"
      ],
      "tests": {
        "passed": 1800,
        "failed": 0
      },
      "commit": "fc75813",
      "placeholders": [
        "R03"
      ],
      "plannedRouting": {
        "ticket": "01",
        "provider": "anthropic",
        "model": "opus",
        "effort": "high",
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
        "reason": "score=65; profile=critical; high-risk=True; premium tier; class=сложный; risk=высокий; why=от проверки зависит, на чьи деньги и какой моделью идёт работа, разбор потока чужой программы, отказ должен быть в сторону остановки",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "dad8cdc0cceeec79ca6fb3281c2a961f51a38e46a534437b2b40bc93ed329ff9",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "5ba4f65d45bb4859271836d33ceccb5da96ac26e"
    },
    {
      "id": "02",
      "title": "Сервер и экран: готовый план идёт из окна",
      "requirements": [
        "R06",
        "R10",
        "R11",
        "R12",
        "R13",
        "R15",
        "R16",
        "R17",
        "R19",
        "R38",
        "R39",
        "R40",
        "R47"
      ],
      "blockedBy": [
        "01"
      ],
      "wave": 2,
      "zone": [
        "ide/serve.py",
        "ide/web.py",
        "ide/page/",
        "ide/engine.py",
        "ide/console.py",
        "docs/ide/protocol.md",
        "tests/test_ide_web.py",
        "tests/test_ide_engine.py"
      ],
      "review": "да — токен и секреты на странице",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "21b2b49a84c53768acfbf19e45c9c340e450d4d7a2ab3a89d82fa7323c36ab90",
      "status": "done",
      "startedAt": "2026-12-25T21:35:45+01:00",
      "finishedAt": "2026-12-25T23:04:20+01:00",
      "retries": 0,
      "repairs": 2,
      "repairFindings": [
        "«Остановить» во время коммита оставляет замки git; кусок секрета после обрезки; «Остановить» стирает черновик (R17)",
        "приватный ключ в многострочном выводе обходит маскировку: проверка с кодом 0, но красная; обрезка stderr до 20 строк"
      ],
      "tests": {
        "passed": 1844,
        "failed": 0
      },
      "commit": "31972ee",
      "placeholders": [],
      "plannedRouting": {
        "ticket": "02",
        "provider": "anthropic",
        "model": "opus",
        "effort": "high",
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
        "reason": "score=65; profile=critical; high-risk=True; premium tier; class=сложный; risk=высокий; why=локальный сервер, через который человек даёт согласие на запуск кода и трату денег, потоки, SSE, догон после обрыва",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "21b2b49a84c53768acfbf19e45c9c340e450d4d7a2ab3a89d82fa7323c36ab90",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "df49f023afb3498e71d5012079eb033317422c74"
    },
    {
      "id": "03",
      "title": "Ограды сессии: права роли, снимок, сверка манифеста, утверждение плана",
      "requirements": [
        "R22",
        "R23",
        "R31",
        "R43",
        "R46"
      ],
      "blockedBy": [
        "02"
      ],
      "wave": 3,
      "zone": [
        "ide/plan.py",
        "ide/manifest_guard.py",
        "ide/rights.py",
        "ide/hook.py",
        "ide/watch.py",
        "ide/executors/",
        "tests/test_ide_guard.py",
        "tests/test_ide_rights.py",
        "tests/test_ide_executors.py"
      ],
      "review": "да — права агента и согласие на сборку",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "51b3c2a9d73d5c7db8eba0570ee6f2b432291ddf1cb42df4966ad291bcf6767c",
      "status": "done",
      "startedAt": "2026-12-25T23:04:30+01:00",
      "finishedAt": "2026-12-26T00:40:14+01:00",
      "retries": 0,
      "repairs": 2,
      "repairFindings": [
        "ответ на один раунд закрывает следующий неотвеченный (тот же since); новый файл в папке с одним игнорируемым не виден сверке",
        "сверка кода в проекте из подпапки репозитория сравнивает пути от разных корней: новый файл не виден"
      ],
      "tests": {
        "passed": 1892,
        "failed": 0
      },
      "commit": "e604a48",
      "placeholders": [],
      "plannedRouting": {
        "ticket": "03",
        "provider": "anthropic",
        "model": "opus",
        "effort": "high",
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
        "reason": "score=65; profile=critical; high-risk=True; premium tier; class=сложный; risk=высокий; why=ограды сессии, которая ведёт прогон сама: права роли, снимок, сверка манифеста и запись утверждения, дыра здесь пускает чужую правку в код или сборку без согласия",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "51b3c2a9d73d5c7db8eba0570ee6f2b432291ddf1cb42df4966ad291bcf6767c",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "74967f3f541d27fbf841e270bbfc7c6bd2724538"
    },
    {
      "id": "04",
      "title": "Таблица плана: кто что сделает, и запуск",
      "requirements": [
        "R24",
        "R25",
        "R26"
      ],
      "blockedBy": [
        "07"
      ],
      "wave": 5,
      "zone": [
        "ide/views.py",
        "ide/web.py",
        "ide/serve.py",
        "ide/page/",
        "ide/engine.py",
        "skills/shopfloor/tools/run_moves.py",
        "docs/shopfloor/core-api.md",
        "docs/ide/protocol.md",
        "tests/test_ide_table.py",
        "tests/test_run_core.py"
      ],
      "review": "да — меняет ядро run_moves.py",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "b56cd4bae8b9c8890295d99c43d6640c5cae1f5416ef1af01ebb66b210d2f647",
      "status": "done",
      "startedAt": "2026-12-26T02:16:11+01:00",
      "finishedAt": "2026-12-26T02:51:33+01:00",
      "retries": 0,
      "repairs": 0,
      "tests": {
        "passed": 1940,
        "failed": 0
      },
      "commit": "2dec571",
      "placeholders": [],
      "plannedRouting": {
        "ticket": "04",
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
        "reason": "score=51; profile=balanced; high-risk=False; class=обычный; risk=обычный; why=таблица и одна новая ветка ядра по готовому образцу (маршрут F-таска), гонка «сменить и начать» решается блокировкой ядра",
        "requiresReview": false,
        "status": "blocked",
        "fingerprint": "b56cd4bae8b9c8890295d99c43d6640c5cae1f5416ef1af01ebb66b210d2f647",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "06b8df834c0d44e5d09668e5b76a832a8363470a"
    },
    {
      "id": "05",
      "title": "Ревью, приёмка и сдача из окна",
      "requirements": [
        "R35",
        "R36",
        "R37",
        "R45"
      ],
      "blockedBy": [
        "04"
      ],
      "wave": 6,
      "zone": [
        "ide/review.py",
        "ide/plan.py",
        "ide/engine.py",
        "ide/rights.py",
        "ide/watch.py",
        "ide/web.py",
        "ide/serve.py",
        "ide/page/",
        "docs/ide/protocol.md",
        "tests/test_ide_review.py",
        "tests/test_ide_engine.py",
        "tests/test_ide_rights.py"
      ],
      "review": "да — чужой код исполняется под ревью",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "c3182c8ee9826344d6d511176fa9d5d72635e041c8c17bc01c5db8d0f38150f7",
      "status": "done",
      "startedAt": "2026-12-26T02:51:33+01:00",
      "finishedAt": "2026-12-26T06:59:54+01:00",
      "retries": 0,
      "repairs": 2,
      "repairFindings": [
        "приёмку можно пропустить командой blind из сессии ревью; в manual чужой finish принимается без кнопки; приёмка выходит из копии через карточку «Да»",
        "приёмка: путь, слитый с пучком ключей, и раскрытие {} у curl доходят до карточки «Да»"
      ],
      "tests": {
        "passed": 1983,
        "failed": 0
      },
      "commit": "d9558ce",
      "placeholders": [],
      "plannedRouting": {
        "ticket": "05",
        "provider": "anthropic",
        "model": "opus",
        "effort": "high",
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
        "reason": "score=65; profile=critical; high-risk=True; premium tier; class=сложный; risk=высокий; why=длинная связка движка и сессий с навыком, приёмка запускает код проекта, сдача меняет состояние прогона",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "c3182c8ee9826344d6d511176fa9d5d72635e041c8c17bc01c5db8d0f38150f7",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "b5956ebc49661e4ba44234ea7cf25ef060e527b0"
    },
    {
      "id": "06",
      "title": "Результат, слова пользователя, замер и документы",
      "requirements": [
        "R07",
        "R09",
        "R14",
        "R27",
        "R28",
        "R29",
        "R30",
        "R41"
      ],
      "blockedBy": [
        "05"
      ],
      "wave": 7,
      "zone": [
        "ide/views.py",
        "ide/words.py",
        "ide/review.py",
        "ide/web.py",
        "ide/serve.py",
        "ide/page/",
        "docs/ide/",
        "docs/architecture.md",
        "docs/ide-brief.md",
        "CHANGELOG.md",
        "tools/measure-ide.py",
        "tests/test_ide_result.py"
      ],
      "review": "да — слова от имени пользователя и открытие файлов проекта",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "706a36ae1380d230ce47d7394229ddc25a14a583d71558a87b4bd0951c86f3b7",
      "status": "done",
      "startedAt": "2026-12-26T06:59:55+01:00",
      "finishedAt": "2026-12-26T09:22:33+01:00",
      "retries": 0,
      "repairs": 2,
      "repairFindings": [
        "на ходе снятия сессия может снять и другое требование, взяв кусок набранных слов",
        "отмена снятия: бриф и план остаются со следами снятия; возврат строки затирает более позднюю законную правку"
      ],
      "tests": {
        "passed": 2017,
        "failed": 0
      },
      "commit": "0c8ec72",
      "placeholders": [],
      "plannedRouting": {
        "ticket": "06",
        "provider": "anthropic",
        "model": "opus",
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
        "reason": "score=66; profile=strong; high-risk=True; premium tier; class=обычный; risk=высокий; why=`--by-user` и открытие файла, написанного моделью: ошибка тут даёт поддельное решение или запуск чужого кода",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "706a36ae1380d230ce47d7394229ddc25a14a583d71558a87b4bd0951c86f3b7",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "c9d08bcc55e7f4ffd7685a8b99b942874eed325d"
    },
    {
      "id": "07",
      "title": "Первая проверка и окно планирования",
      "requirements": [
        "R08",
        "R18",
        "R20",
        "R21",
        "R32",
        "R33",
        "R34",
        "R44",
        "R48"
      ],
      "blockedBy": [
        "03"
      ],
      "wave": 4,
      "zone": [
        "ide/plan.py",
        "ide/firstrun.py",
        "ide/web.py",
        "ide/serve.py",
        "ide/page/",
        "ide/engine.py",
        "ide/permits.py",
        "ide/executors/",
        "docs/ide/protocol.md",
        "tests/test_ide_plan.py",
        "tests/test_ide_web.py"
      ],
      "review": "да — деньги и первый запуск планировщика",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "80c9b1f330b72f73e8be1cb874f4a9a49b7b5654abc47b9db0b6f789f9852f8b",
      "status": "done",
      "startedAt": "2026-12-26T00:40:15+01:00",
      "finishedAt": "2026-12-26T02:16:10+01:00",
      "retries": 0,
      "repairs": 1,
      "repairFindings": [
        "замечание теряется при обрыве хода до отправки задания; проверка репозитория не обновляется; отложенные требования свёрнуты"
      ],
      "tests": {
        "passed": 1931,
        "failed": 0
      },
      "commit": "cf4ed65",
      "placeholders": [],
      "plannedRouting": {
        "ticket": "07",
        "provider": "anthropic",
        "model": "opus",
        "effort": "high",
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
        "reason": "score=65; profile=critical; high-risk=True; premium tier; class=сложный; risk=высокий; why=первый запуск агента, который ведёт прогон сам: разрешение на деньги, вопросы, утверждение кнопкой и продолжение сессии после убитой IDE без повторной оплаты",
        "requiresReview": true,
        "status": "blocked",
        "fingerprint": "80c9b1f330b72f73e8be1cb874f4a9a49b7b5654abc47b9db0b6f789f9852f8b",
        "hostExecutionVerified": false,
        "error": "No verified host capabilities",
        "applied": false
      },
      "startHead": "b4f246e40b1ac77a6de536aee0ab8df6a14ffdbf"
    },
    {
      "id": "F1",
      "title": "Приёмке — только точный список команд",
      "requirements": [
        "R36"
      ],
      "blockedBy": [],
      "wave": 8,
      "zone": [
        "ide/rights.py",
        "ide/review.py",
        "docs/ide/protocol.md",
        "tests/test_ide_rights.py",
        "tests/test_ide_review.py"
      ],
      "review": "да — права слепой приёмки, которая запускает чужой код",
      "model": "сильная",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "be433d3312e1f1e55130dfc7d9634f1488e9c07d33ae56df0fe4749ab899885f",
      "status": "done",
      "startedAt": "2026-12-26T06:04:47+01:00",
      "finishedAt": "2026-12-26T06:59:54+01:00",
      "retries": 0,
      "repairs": 1,
      "repairFindings": [
        "приёмка не получает команду полной проверки в checks: дословный запуск — deny"
      ],
      "tests": {
        "passed": 1983,
        "failed": 0
      },
      "commit": "d9558ce",
      "placeholders": [],
      "routing": {
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "high",
        "reason": "открытое замечание таска 05 после двух ремонтов; Opus для ремонта не разрешён"
      },
      "startHead": "addd6a29ee1a54efdc405138b0a4e65cf08ab9e8"
    },
    {
      "id": "F2",
      "title": "«Не снимать» не появляется после отработавшего хода",
      "requirements": [
        "R29"
      ],
      "blockedBy": [],
      "wave": 9,
      "zone": [
        "ide/plan.py",
        "tests/test_ide_result.py"
      ],
      "review": "да — слова пользователя и строки манифеста",
      "model": "средняя",
      "repro": false,
      "testsEdit": null,
      "fingerprint": "8514c1a3f2d6c5cf47d530723d2d1aed696d3e3ea40e537e9ba2ed262a1839d4",
      "status": "done",
      "retries": 0,
      "repairs": 0,
      "routing": {
        "provider": "anthropic",
        "model": "sonnet",
        "effort": "medium",
        "reason": "остаток замечания таска 06: одна строка"
      },
      "startedAt": "2026-12-26T08:59:24+01:00",
      "startHead": "591374bda991ec38dfa1e87a3e2827738a5e1192",
      "finishedAt": "2026-12-26T09:22:33+01:00",
      "placeholders": [],
      "tests": {
        "passed": 2017,
        "failed": 0
      },
      "commit": "0c8ec72"
    }
  ],
  "tests": {
    "passed": 2017,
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
    "found": 19,
    "fixed": 18,
    "deferred": 1,
    "items": []
  },
  "concerns": [
    "ide/probe.py (пункт «и»): <synthetic> после ответа даёт ложное «пришли позже»; сообщение субагента без model дало бы KeyError",
    "ide/probe.py (пункт «и»): при остановке не на ответе fork поля события стоят в конце строки и могут обрезаться на 700 знаках",
    "ide/page/app.js drawOutcome: после «Вернуть» пишет «Готово: сделано всё», текст должен отвечать кнопке",
    "ide/engine.py около 156: комментарий «наш git бы не пустил» неверен для HEAD.lock и замка ветки; index.lock от убитой проверки, которая сама зовёт git, может остаться",
    "ide/claude_stream.py около 250: строка BEGIN PRIVATE KEY без END в stderr отбрасывает все следующие строки, причина падения теряется",
    "ide/rights.py _git: git stash list для planner/review отклоняется, хотя только читает; echo x >| src/n и &> дают ask, а не deny",
    "ide/plan.py около 230: список перед первым коммитом обрезан на 40, а git add -A берёт всё и «да» принимается",
    "ide/plan.py около 594: docs/, .env.example, AGENTS.md коммитятся без проверки на секрет",
    "ide/plan.py около 298: сбой между start_run и записью сессии — окно навсегда отвечает «планировал чат», набранная задача стирается",
    "T07 повторное ревью, не блокирует: если оборван первый ход при уже известной сессии, повтор начинается с GO_ON и /shopfloor-ide manual стоит не в начале; без сохранённого исходного сообщения навык не развернётся сам (путь к нему в правилах есть). На настоящем claude не проверено.",
    "T04 чинить: ide/serve.py:39 — у пределов нет верхней границы; minutes=10**400 POST-ом пишется в permits.json и все следующие сборки падают OverflowError (воспроизведено); 1e308 со страницы даёт Infinity в /api/state. Нужен потолок -> bad-request.",
    "T04 чинить: ide/engine.py:400, ide/serve.py:122 — в строгом прогоне route отвечает ok:true, хотя ядро отказало (отказ только в ленте).",
    "T04 чинить: ide/serve.py:152 — route без model молча ставит sonnet; нужен bad-request.",
    "T04 чинить: ide/page/app.js:415 — change перерисовывает таблицу, фокус уходит с select, с клавиатуры стрелками список не пройти.",
    "T04: ide/page/strings.ru.js:51 — при открытом вопросе прогона правка строки ждёт ответа и живёт в памяти окна, подпись обещает «после сверки»; нет теста, что route не закрывает открытый вопрос (ide/engine.py:389).",
    "T05 чинить: tests/test_ide_review.py — 25 тестов идут 315 с (около 13 с на тест), полная проверка выросла с ~100 с до ~10 минут; найти, на что уходит время (опрос/паузы, повторные полные проверки в подделке), и ускорить без потери покрытия.",
    "Тесты IDE на Windows оставляют в Temp папки «ide test *» (rmtree в tests/ide_fakes.py молча не удаляет); по отчёту исполнителя T05 накопилось около 7800.",
    "T05: живые сессии Claude ревью и приёмки не проверены (платный запуск — только пользователя); .env не идёт в копию приёмки; git-хуки последнего коммита идут вне снимка; красная полная проверка перед ревью — стоп с починкой в чате.",
    "Документы отстали от волны 1б: CHANGELOG, docs/ide/engine.md (фраза «Окна пока нет»), docs/architecture.md, AGENTS.md (команда запуска окна), README; docs/adr/0046 строка 17 говорит о пункте «и» как о будущем.",
    "F1 ревью: Write file_path=/dev/null даёт allow приёмке (правило старое, на Windows это может быть C:\\dev\\null); продукт с аргументами напрямую не запустить (python app.py add x — deny), только через скрипт в копии.",
    "tests/test_ide_probe.py ~351: calls() иногда читает недописанную строку calls.jsonl поддельной программы (JSONDecodeError, один раз на полном прогоне) — нужна блокировка записи, как в tests/ide_fakes.py."
  ],
  "blockingFindings": [
    {
      "id": "B01",
      "text": "пункт «и»: при остановке проверкой в подробностях нет причины, полей отклонённого ответа и ранней модели",
      "ticket": "01",
      "openedAt": "2026-12-25T21:19:18+01:00",
      "status": "resolved",
      "openedCommit": "ce0b812",
      "resolvedAt": "2026-12-25T21:29:21+01:00",
      "resolutionCommit": "fc75813",
      "resolutionTests": {
        "passed": 1800,
        "failed": 0
      },
      "review": "Независимый ревьюер перепроверил оба условия: закрыты"
    },
    {
      "id": "B02",
      "text": "«Остановить» во время коммита оставляет замки git; кусок секрета после обрезки; «Остановить» стирает черновик (R17)",
      "ticket": "02",
      "openedAt": "2026-12-25T22:22:53+01:00",
      "status": "resolved",
      "openedCommit": "51ed609",
      "resolvedAt": "2026-12-25T23:04:19+01:00",
      "resolutionCommit": "31972ee",
      "resolutionTests": {
        "passed": 1844,
        "failed": 0
      },
      "review": "Независимый ревьюер перепроверил условие: закрыто"
    },
    {
      "id": "B03",
      "text": "приватный ключ в многострочном выводе обходит маскировку: проверка с кодом 0, но красная; обрезка stderr до 20 строк",
      "ticket": "02",
      "openedAt": "2026-12-25T22:49:01+01:00",
      "status": "resolved",
      "openedCommit": "0d99e5c",
      "resolvedAt": "2026-12-25T23:04:20+01:00",
      "resolutionCommit": "31972ee",
      "resolutionTests": {
        "passed": 1844,
        "failed": 0
      },
      "review": "Независимый ревьюер перепроверил условие: закрыто"
    },
    {
      "id": "B04",
      "text": "ответ на один раунд закрывает следующий неотвеченный (тот же since); новый файл в папке с одним игнорируемым не виден сверке",
      "ticket": "03",
      "openedAt": "2026-12-26T00:05:52+01:00",
      "status": "resolved",
      "openedCommit": "daef15a",
      "resolvedAt": "2026-12-26T00:40:13+01:00",
      "resolutionCommit": "e604a48",
      "resolutionTests": {
        "passed": 1892,
        "failed": 0
      },
      "review": "Независимый ревьюер перепроверил условие: закрыто"
    },
    {
      "id": "B05",
      "text": "сверка кода в проекте из подпапки репозитория сравнивает пути от разных корней: новый файл не виден",
      "ticket": "03",
      "openedAt": "2026-12-26T00:24:23+01:00",
      "status": "resolved",
      "openedCommit": "2f20106",
      "resolvedAt": "2026-12-26T00:40:14+01:00",
      "resolutionCommit": "e604a48",
      "resolutionTests": {
        "passed": 1892,
        "failed": 0
      },
      "review": "Независимый ревьюер перепроверил условие: закрыто"
    },
    {
      "id": "B06",
      "text": "замечание теряется при обрыве хода до отправки задания; проверка репозитория не обновляется; отложенные требования свёрнуты",
      "ticket": "07",
      "openedAt": "2026-12-26T01:46:03+01:00",
      "status": "resolved",
      "openedCommit": "f30dfc9",
      "resolvedAt": "2026-12-26T02:16:10+01:00",
      "resolutionCommit": "cf4ed65",
      "resolutionTests": {
        "passed": 1931,
        "failed": 0
      },
      "review": "Независимый ревьюер перепроверил условие: все три закрыты; две правки интерфейса проверены в браузере"
    },
    {
      "id": "B07",
      "text": "приёмку можно пропустить командой blind из сессии ревью; в manual чужой finish принимается без кнопки; приёмка выходит из копии через карточку «Да»",
      "ticket": "05",
      "openedAt": "2026-12-26T04:15:24+01:00",
      "status": "resolved",
      "openedCommit": "b64f05d",
      "resolvedAt": "2026-12-26T06:59:52+01:00",
      "resolutionCommit": "d9558ce",
      "resolutionTests": {
        "passed": 1983,
        "failed": 0
      },
      "review": "Закрыто ремонтами T05 и F1; независимые ревьюеры перепроверили: B1 и B2 закрыты, выход приёмки из копии закрыт точным списком команд"
    },
    {
      "id": "B08",
      "text": "приёмка: путь, слитый с пучком ключей, и раскрытие {} у curl доходят до карточки «Да»",
      "ticket": "05",
      "openedAt": "2026-12-26T05:24:45+01:00",
      "status": "resolved",
      "openedCommit": "f45a41f",
      "resolvedAt": "2026-12-26T06:59:53+01:00",
      "resolutionCommit": "d9558ce",
      "resolutionTests": {
        "passed": 1983,
        "failed": 0
      },
      "review": "Закрыто ремонтами T05 и F1; независимые ревьюеры перепроверили: B1 и B2 закрыты, выход приёмки из копии закрыт точным списком команд"
    },
    {
      "id": "B09",
      "text": "приёмка не получает команду полной проверки в checks: дословный запуск — deny",
      "ticket": "F1",
      "openedAt": "2026-12-26T06:42:06+01:00",
      "status": "resolved",
      "openedCommit": "303f26a",
      "resolvedAt": "2026-12-26T06:59:53+01:00",
      "resolutionCommit": "d9558ce",
      "resolutionTests": {
        "passed": 1983,
        "failed": 0
      },
      "review": "Независимый ревьюер перепроверил условие: закрыто"
    },
    {
      "id": "B10",
      "text": "на ходе снятия сессия может снять и другое требование, взяв кусок набранных слов",
      "ticket": "06",
      "openedAt": "2026-12-26T08:02:43+01:00",
      "status": "resolved",
      "openedCommit": "850289b",
      "resolvedAt": "2026-12-26T09:22:32+01:00",
      "resolutionCommit": "0c8ec72",
      "resolutionTests": {
        "passed": 2017,
        "failed": 0
      },
      "review": "Закрыто ремонтами T06 и F2; независимый ревьюер перепроверил условие: закрыто"
    },
    {
      "id": "B11",
      "text": "отмена снятия: бриф и план остаются со следами снятия; возврат строки затирает более позднюю законную правку",
      "ticket": "06",
      "openedAt": "2026-12-26T08:29:51+01:00",
      "status": "resolved",
      "openedCommit": "25d7ff0",
      "resolvedAt": "2026-12-26T09:22:32+01:00",
      "resolutionCommit": "0c8ec72",
      "resolutionTests": {
        "passed": 2017,
        "failed": 0
      },
      "review": "Закрыто ремонтами T06 и F2; независимый ревьюер перепроверил условие: закрыто"
    }
  ],
  "blind": null,
  "beats": [
    "2026-12-25T20:03:38+01:00",
    "2026-12-25T20:03:58+01:00",
    "2026-12-25T20:03:59+01:00",
    "2026-12-25T20:04:48+01:00",
    "2026-12-25T20:06:13+01:00",
    "2026-12-25T20:06:59+01:00",
    "2026-12-25T20:08:28+01:00",
    "2026-12-25T20:08:29+01:00",
    "2026-12-25T20:08:37+01:00",
    "2026-12-25T20:08:49+01:00",
    "2026-12-25T20:18:06+01:00",
    "2026-12-25T20:18:07+01:00",
    "2026-12-25T20:27:40+01:00",
    "2026-12-25T20:27:49+01:00",
    "2026-12-25T20:27:50+01:00",
    "2026-12-25T20:31:38+01:00",
    "2026-12-25T20:31:39+01:00",
    "2026-12-25T20:31:40+01:00",
    "2026-12-25T20:35:54+01:00",
    "2026-12-25T20:35:55+01:00",
    "2026-12-25T20:36:01+01:00",
    "2026-12-25T20:36:10+01:00",
    "2026-12-25T20:36:26+01:00",
    "2026-12-25T21:07:52+01:00",
    "2026-12-25T21:15:47+01:00",
    "2026-12-25T21:15:55+01:00",
    "2026-12-25T21:19:18+01:00",
    "2026-12-25T21:29:21+01:00",
    "2026-12-25T21:29:22+01:00",
    "2026-12-25T21:29:23+01:00",
    "2026-12-25T21:35:27+01:00",
    "2026-12-25T21:35:45+01:00",
    "2026-12-25T22:07:42+01:00",
    "2026-12-25T22:15:21+01:00",
    "2026-12-25T22:15:31+01:00",
    "2026-12-25T22:22:53+01:00",
    "2026-12-25T22:49:01+01:00",
    "2026-12-25T22:49:02+01:00",
    "2026-12-25T23:04:19+01:00",
    "2026-12-25T23:04:20+01:00",
    "2026-12-25T23:04:21+01:00",
    "2026-12-25T23:04:30+01:00",
    "2026-12-25T23:50:59+01:00",
    "2026-12-25T23:59:33+01:00",
    "2026-12-25T23:59:43+01:00",
    "2026-12-26T00:05:52+01:00",
    "2026-12-26T00:24:23+01:00",
    "2026-12-26T00:40:13+01:00",
    "2026-12-26T00:40:14+01:00",
    "2026-12-26T00:40:15+01:00",
    "2026-12-26T01:32:19+01:00",
    "2026-12-26T01:42:14+01:00",
    "2026-12-26T01:42:23+01:00",
    "2026-12-26T01:46:03+01:00",
    "2026-12-26T01:46:04+01:00",
    "2026-12-26T02:16:02+01:00",
    "2026-12-26T02:16:10+01:00",
    "2026-12-26T02:16:11+01:00",
    "2026-12-26T02:38:39+01:00",
    "2026-12-26T02:47:52+01:00",
    "2026-12-26T02:48:01+01:00",
    "2026-12-26T02:51:31+01:00",
    "2026-12-26T02:51:32+01:00",
    "2026-12-26T02:51:33+01:00",
    "2026-12-26T03:53:08+01:00",
    "2026-12-26T04:04:56+01:00",
    "2026-12-26T04:05:05+01:00",
    "2026-12-26T04:10:37+01:00",
    "2026-12-26T04:10:38+01:00",
    "2026-12-26T04:15:24+01:00",
    "2026-12-26T05:24:45+01:00",
    "2026-12-26T06:04:46+01:00",
    "2026-12-26T06:04:47+01:00",
    "2026-12-26T06:26:18+01:00",
    "2026-12-26T06:33:55+01:00",
    "2026-12-26T06:33:56+01:00",
    "2026-12-26T06:42:06+01:00",
    "2026-12-26T06:59:52+01:00",
    "2026-12-26T06:59:53+01:00",
    "2026-12-26T06:59:54+01:00",
    "2026-12-26T06:59:55+01:00",
    "2026-12-26T07:47:31+01:00",
    "2026-12-26T07:59:22+01:00",
    "2026-12-26T07:59:28+01:00",
    "2026-12-26T08:02:43+01:00",
    "2026-12-26T08:29:51+01:00",
    "2026-12-26T08:48:57+01:00",
    "2026-12-26T08:59:23+01:00",
    "2026-12-26T08:59:24+01:00",
    "2026-12-26T09:21:28+01:00",
    "2026-12-26T09:22:32+01:00",
    "2026-12-26T09:22:33+01:00"
  ],
  "rev": 128,
  "waiting": null,
  "waits": [
    {
      "kind": "plan",
      "from": "2026-12-25T20:08:49+01:00",
      "to": "2026-12-25T20:18:06+01:00"
    },
    {
      "kind": "action",
      "from": "2026-12-25T21:29:23+01:00",
      "to": "2026-12-25T21:35:27+01:00"
    }
  ],
  "log": [
    {
      "t": "2026-12-25T20:03:38+01:00",
      "k": "init"
    },
    {
      "t": "2026-12-25T20:03:58+01:00",
      "k": "stage",
      "id": "manifest",
      "act": "start"
    },
    {
      "t": "2026-12-25T20:04:48+01:00",
      "k": "stage",
      "id": "briefing",
      "act": "skip",
      "note": "развилок для вопроса нет: бриф закрыт; решения по деньгам помечены в плане на проверку"
    },
    {
      "t": "2026-12-25T20:06:13+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "open": 41,
      "total": 41
    },
    {
      "t": "2026-12-25T20:06:13+01:00",
      "k": "stage",
      "id": "spec",
      "act": "start"
    },
    {
      "t": "2026-12-25T20:06:59+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 10,
      "fixed": 9,
      "deferred": 1
    },
    {
      "t": "2026-12-25T20:08:28+01:00",
      "k": "stage",
      "id": "plan",
      "act": "start"
    },
    {
      "t": "2026-12-25T20:08:28+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 41
    },
    {
      "t": "2026-12-25T20:08:29+01:00",
      "k": "tier",
      "v": "T2"
    },
    {
      "t": "2026-12-25T20:08:29+01:00",
      "k": "tickets",
      "n": 6
    },
    {
      "t": "2026-12-25T20:08:29+01:00",
      "k": "gate",
      "g": "G3",
      "ok": false,
      "problems": 1
    },
    {
      "t": "2026-12-25T20:08:37+01:00",
      "k": "tickets",
      "n": 6
    },
    {
      "t": "2026-12-25T20:08:37+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-25T20:08:37+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 6,
      "blocked": 6
    },
    {
      "t": "2026-12-25T20:08:49+01:00",
      "k": "ask",
      "kind": "plan",
      "note": "проверь план волны 1б: 6 тасков, код не начат"
    },
    {
      "t": "2026-12-25T20:18:06+01:00",
      "k": "answered",
      "kind": "plan"
    },
    {
      "t": "2026-12-25T20:18:06+01:00",
      "k": "opus-approve",
      "tickets": [
        "01",
        "02",
        "03",
        "05",
        "06"
      ],
      "quote": "Утверждаю план; таски 01, 02, 03, 05, 06 отдать Opus"
    },
    {
      "t": "2026-12-25T20:18:07+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 6,
      "blocked": 6
    },
    {
      "t": "2026-12-25T20:27:40+01:00",
      "k": "tickets",
      "n": 7
    },
    {
      "t": "2026-12-25T20:27:40+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 49
    },
    {
      "t": "2026-12-25T20:27:40+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-25T20:27:40+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T20:27:40+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T20:27:40+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T20:27:49+01:00",
      "k": "opus-approve",
      "tickets": [
        "01",
        "02",
        "03",
        "05",
        "06",
        "07"
      ],
      "quote": "Opus разрешаю для 01, 02, 03, 05, 06 и для нового таска из пункта 7. Таск 04 остаётся на Sonnet."
    },
    {
      "t": "2026-12-25T20:27:50+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 7,
      "blocked": 7
    },
    {
      "t": "2026-12-25T20:31:38+01:00",
      "k": "tickets",
      "n": 7
    },
    {
      "t": "2026-12-25T20:31:39+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-25T20:31:39+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T20:31:39+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T20:31:39+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T20:31:39+01:00",
      "k": "gate",
      "g": "G2",
      "ok": true,
      "found": 19,
      "fixed": 18,
      "deferred": 1
    },
    {
      "t": "2026-12-25T20:31:40+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 7,
      "blocked": 7
    },
    {
      "t": "2026-12-25T20:35:54+01:00",
      "k": "gate",
      "g": "G1",
      "ok": true,
      "open": 0,
      "total": 49
    },
    {
      "t": "2026-12-25T20:35:54+01:00",
      "k": "stage",
      "id": "spec",
      "act": "done"
    },
    {
      "t": "2026-12-25T20:35:55+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-25T20:36:01+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-25T20:36:10+01:00",
      "k": "plan-models",
      "provider": "anthropic",
      "applied": false,
      "tickets": 7,
      "blocked": 7
    },
    {
      "t": "2026-12-25T20:36:10+01:00",
      "k": "stage",
      "id": "plan",
      "act": "done"
    },
    {
      "t": "2026-12-25T20:36:10+01:00",
      "k": "stage",
      "id": "build",
      "act": "start"
    },
    {
      "t": "2026-12-25T20:36:26+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-25T21:15:47+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 1800,
        "failed": 0
      }
    },
    {
      "t": "2026-12-25T21:15:55+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-25T21:19:18+01:00",
      "k": "blocker",
      "id": "B01",
      "act": "open",
      "ticket": "01"
    },
    {
      "t": "2026-12-25T21:19:18+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "repair",
      "note": "пункт «и»: при остановке проверкой в подробностях нет причины, полей отклонённого ответа и ранней модели"
    },
    {
      "t": "2026-12-25T21:29:21+01:00",
      "k": "blocker",
      "id": "B01",
      "act": "resolve",
      "ticket": "01"
    },
    {
      "t": "2026-12-25T21:29:22+01:00",
      "k": "ticket",
      "ids": [
        "01"
      ],
      "act": "done",
      "tests": {
        "passed": 1800,
        "failed": 0
      }
    },
    {
      "t": "2026-12-25T21:29:22+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-25T21:29:22+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-25T21:29:23+01:00",
      "k": "ask",
      "kind": "action",
      "note": "запусти py -3 ide/probe.py --execute --only и и пришли вывод"
    },
    {
      "t": "2026-12-25T21:35:27+01:00",
      "k": "answered",
      "kind": "action"
    },
    {
      "t": "2026-12-25T21:35:27+01:00",
      "k": "gate",
      "g": "G3",
      "ok": true,
      "problems": 0
    },
    {
      "t": "2026-12-25T21:35:27+01:00",
      "k": "gate",
      "g": "G1",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T21:35:27+01:00",
      "k": "gate",
      "g": "G2",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T21:35:27+01:00",
      "k": "gate",
      "g": "G4",
      "ok": false,
      "reason": "plan-changed"
    },
    {
      "t": "2026-12-25T21:35:45+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-25T22:15:21+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "done",
      "tests": {
        "passed": 1832,
        "failed": 0
      }
    },
    {
      "t": "2026-12-25T22:15:31+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-25T22:22:53+01:00",
      "k": "blocker",
      "id": "B02",
      "act": "open",
      "ticket": "02"
    },
    {
      "t": "2026-12-25T22:22:53+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "repair",
      "note": "«Остановить» во время коммита оставляет замки git; кусок секрета после обрезки; «Остановить» стирает черновик (R17)"
    },
    {
      "t": "2026-12-25T22:22:53+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-25T22:49:01+01:00",
      "k": "blocker",
      "id": "B03",
      "act": "open",
      "ticket": "02"
    },
    {
      "t": "2026-12-25T22:49:01+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "repair",
      "note": "приватный ключ в многострочном выводе обходит маскировку: проверка с кодом 0, но красная; обрезка stderr до 20 строк"
    },
    {
      "t": "2026-12-25T22:49:02+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-25T23:04:19+01:00",
      "k": "blocker",
      "id": "B02",
      "act": "resolve",
      "ticket": "02"
    },
    {
      "t": "2026-12-25T23:04:20+01:00",
      "k": "blocker",
      "id": "B03",
      "act": "resolve",
      "ticket": "02"
    },
    {
      "t": "2026-12-25T23:04:20+01:00",
      "k": "ticket",
      "ids": [
        "02"
      ],
      "act": "done",
      "tests": {
        "passed": 1844,
        "failed": 0
      }
    },
    {
      "t": "2026-12-25T23:04:21+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-25T23:04:30+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-25T23:59:33+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "done",
      "tests": {
        "passed": 1888,
        "failed": 0
      }
    },
    {
      "t": "2026-12-25T23:59:43+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T00:05:52+01:00",
      "k": "blocker",
      "id": "B04",
      "act": "open",
      "ticket": "03"
    },
    {
      "t": "2026-12-26T00:05:52+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "repair",
      "note": "ответ на один раунд закрывает следующий неотвеченный (тот же since); новый файл в папке с одним игнорируемым не виден сверке"
    },
    {
      "t": "2026-12-26T00:05:52+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T00:24:23+01:00",
      "k": "blocker",
      "id": "B05",
      "act": "open",
      "ticket": "03"
    },
    {
      "t": "2026-12-26T00:24:23+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "repair",
      "note": "сверка кода в проекте из подпапки репозитория сравнивает пути от разных корней: новый файл не виден"
    },
    {
      "t": "2026-12-26T00:40:13+01:00",
      "k": "blocker",
      "id": "B04",
      "act": "resolve",
      "ticket": "03"
    },
    {
      "t": "2026-12-26T00:40:14+01:00",
      "k": "blocker",
      "id": "B05",
      "act": "resolve",
      "ticket": "03"
    },
    {
      "t": "2026-12-26T00:40:14+01:00",
      "k": "ticket",
      "ids": [
        "03"
      ],
      "act": "done",
      "tests": {
        "passed": 1892,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T00:40:15+01:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-26T01:42:14+01:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "done",
      "tests": {
        "passed": 1929,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T01:42:23+01:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T01:46:03+01:00",
      "k": "blocker",
      "id": "B06",
      "act": "open",
      "ticket": "07"
    },
    {
      "t": "2026-12-26T01:46:03+01:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "repair",
      "note": "замечание теряется при обрыве хода до отправки задания; проверка репозитория не обновляется; отложенные требования свёрнуты"
    },
    {
      "t": "2026-12-26T01:46:04+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T01:46:04+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T01:46:04+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T02:16:02+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T02:16:10+01:00",
      "k": "blocker",
      "id": "B06",
      "act": "resolve",
      "ticket": "07"
    },
    {
      "t": "2026-12-26T02:16:10+01:00",
      "k": "ticket",
      "ids": [
        "07"
      ],
      "act": "done",
      "tests": {
        "passed": 1931,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T02:16:11+01:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-26T02:47:52+01:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "done",
      "tests": {
        "passed": 1940,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T02:48:01+01:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T02:51:31+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T02:51:31+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T02:51:32+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T02:51:32+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T02:51:32+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T02:51:33+01:00",
      "k": "ticket",
      "ids": [
        "04"
      ],
      "act": "done",
      "tests": {
        "passed": 1940,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T02:51:33+01:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-26T04:04:56+01:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "done",
      "tests": {
        "passed": 1967,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T04:05:05+01:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T04:10:37+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T04:10:37+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T04:10:37+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T04:10:38+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T04:15:24+01:00",
      "k": "blocker",
      "id": "B07",
      "act": "open",
      "ticket": "05"
    },
    {
      "t": "2026-12-26T04:15:24+01:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "repair",
      "note": "приёмку можно пропустить командой blind из сессии ревью; в manual чужой finish принимается без кнопки; приёмка выходит из копии через карточку «Да»"
    },
    {
      "t": "2026-12-26T05:24:45+01:00",
      "k": "blocker",
      "id": "B08",
      "act": "open",
      "ticket": "05"
    },
    {
      "t": "2026-12-26T05:24:45+01:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "repair",
      "note": "приёмка: путь, слитый с пучком ключей, и раскрытие {} у curl доходят до карточки «Да»"
    },
    {
      "t": "2026-12-26T06:04:46+01:00",
      "k": "tickets",
      "n": 8
    },
    {
      "t": "2026-12-26T06:04:47+01:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "route"
    },
    {
      "t": "2026-12-26T06:04:47+01:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-26T06:26:18+01:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T06:33:55+01:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "done",
      "tests": {
        "passed": 1983,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T06:33:56+01:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T06:42:06+01:00",
      "k": "blocker",
      "id": "B09",
      "act": "open",
      "ticket": "F1"
    },
    {
      "t": "2026-12-26T06:42:06+01:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "repair",
      "note": "приёмка не получает команду полной проверки в checks: дословный запуск — deny"
    },
    {
      "t": "2026-12-26T06:42:06+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T06:59:52+01:00",
      "k": "blocker",
      "id": "B07",
      "act": "resolve",
      "ticket": "05"
    },
    {
      "t": "2026-12-26T06:59:53+01:00",
      "k": "blocker",
      "id": "B08",
      "act": "resolve",
      "ticket": "05"
    },
    {
      "t": "2026-12-26T06:59:53+01:00",
      "k": "blocker",
      "id": "B09",
      "act": "resolve",
      "ticket": "F1"
    },
    {
      "t": "2026-12-26T06:59:54+01:00",
      "k": "ticket",
      "ids": [
        "F1"
      ],
      "act": "done",
      "tests": {
        "passed": 1983,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T06:59:54+01:00",
      "k": "ticket",
      "ids": [
        "05"
      ],
      "act": "done",
      "tests": {
        "passed": 1983,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T06:59:55+01:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-26T07:59:22+01:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "done",
      "tests": {
        "passed": 2007,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T07:59:28+01:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T08:02:43+01:00",
      "k": "blocker",
      "id": "B10",
      "act": "open",
      "ticket": "06"
    },
    {
      "t": "2026-12-26T08:02:43+01:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "repair",
      "note": "на ходе снятия сессия может снять и другое требование, взяв кусок набранных слов"
    },
    {
      "t": "2026-12-26T08:29:51+01:00",
      "k": "blocker",
      "id": "B11",
      "act": "open",
      "ticket": "06"
    },
    {
      "t": "2026-12-26T08:29:51+01:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "repair",
      "note": "отмена снятия: бриф и план остаются со следами снятия; возврат строки затирает более позднюю законную правку"
    },
    {
      "t": "2026-12-26T08:48:57+01:00",
      "k": "add",
      "key": "concerns",
      "n": 1
    },
    {
      "t": "2026-12-26T08:59:23+01:00",
      "k": "tickets",
      "n": 9
    },
    {
      "t": "2026-12-26T08:59:23+01:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T08:59:24+01:00",
      "k": "ticket",
      "ids": [
        "F2"
      ],
      "act": "route"
    },
    {
      "t": "2026-12-26T08:59:24+01:00",
      "k": "ticket",
      "ids": [
        "F2"
      ],
      "act": "start"
    },
    {
      "t": "2026-12-26T09:21:28+01:00",
      "k": "ticket",
      "ids": [
        "F2"
      ],
      "act": "done",
      "tests": {
        "passed": 2017,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T09:21:28+01:00",
      "k": "ticket",
      "ids": [
        "F2"
      ],
      "act": "review"
    },
    {
      "t": "2026-12-26T09:22:32+01:00",
      "k": "blocker",
      "id": "B10",
      "act": "resolve",
      "ticket": "06"
    },
    {
      "t": "2026-12-26T09:22:32+01:00",
      "k": "blocker",
      "id": "B11",
      "act": "resolve",
      "ticket": "06"
    },
    {
      "t": "2026-12-26T09:22:33+01:00",
      "k": "ticket",
      "ids": [
        "F2"
      ],
      "act": "done",
      "tests": {
        "passed": 2017,
        "failed": 0
      }
    },
    {
      "t": "2026-12-26T09:22:33+01:00",
      "k": "ticket",
      "ids": [
        "06"
      ],
      "act": "done",
      "tests": {
        "passed": 2017,
        "failed": 0
      }
    }
  ],
  "reqList": [
    {
      "id": "R01",
      "text": "«отклоняй Agent и Task с subagent_type \"fork\" (он игнорирует model) и с isolation \"remote\" (IDE его не остановит и не посчитает расход)»",
      "status": "done"
    },
    {
      "id": "R02",
      "text": "«сверяй фактическую модель субагентов по событиям сессии: Opus без моего подтверждения или Fable — остановить сессию»",
      "status": "done"
    },
    {
      "id": "R03",
      "text": "«Если события модель субагента не показывают, скажи об этом, не считай пункт сделанным»",
      "status": "done"
    },
    {
      "id": "R04",
      "text": "«Пункт 1 сделай до первого запуска планировщика из IDE»",
      "status": "done"
    },
    {
      "id": "R05",
      "text": "«Когда план будет готов, остановись и жди: я его проверю до утверждения. Код до этого не пиши»",
      "status": "done"
    },
    {
      "id": "R06",
      "text": "«Отказ «прогон ждёт ответа человека» должен показывать сам вопрос и папку проекта»",
      "status": "done"
    },
    {
      "id": "R07",
      "text": "«Вживую ещё не проверены вопрос о разрешении, отказ в правах и Ctrl+C с «продолжить»»",
      "status": "done"
    },
    {
      "id": "R08",
      "text": "«Проба «б» проверила планирование только с одним вопросом на маленькой задаче»",
      "status": "done"
    },
    {
      "id": "R09",
      "text": "(Б, волна 1б) «весь путь в окне, вместе с ревью и сдачей»; «маленький проект прошёл от задачи до сдачи в окне»",
      "status": "done"
    },
    {
      "id": "R10",
      "text": "(Б-R12) «Слушает только 127.0.0.1. Токен, проверка Host и Origin по образцу ADR 0001 и 0015»; «запрос без токена и с чужим Origin отклонён»",
      "status": "done"
    },
    {
      "id": "R11",
      "text": "(Б-R12) «События через SSE, после обрыва страница догоняет состояние»; «обрыв SSE не дублирует карточки»",
      "status": "done"
    },
    {
      "id": "R12",
      "text": "(Б-R12) «Ключи и токены в ленту и на страницу не попадают»",
      "status": "done"
    },
    {
      "id": "R13",
      "text": "(Б-R12) «Договор описан в docs/ide/protocol.md: перечень запросов, событий и полей»",
      "status": "done"
    },
    {
      "id": "R14",
      "text": "(Б-R12) «на Windows 11 измерены задержка события до страницы и память сервера»",
      "status": "done"
    },
    {
      "id": "R15",
      "text": "(Б-§3) «Только стандартная библиотека Python. Страница: HTML, CSS и JavaScript без библиотек и CDN»; «Закрытая вкладка не останавливает прогон»",
      "status": "done"
    },
    {
      "id": "R16",
      "text": "(Б-R18) «Поле для задачи, выбор планировщика, вопросы агента с вариантами и своим ответом, запросы разрешений»; «Черновик ответа не теряется»",
      "status": "done"
    },
    {
      "id": "R17",
      "text": "(Б-R18) «список задач, живая лента простыми словами, расход, «Остановить» и «Продолжить»»",
      "status": "done"
    },
    {
      "id": "R18",
      "text": "(Б-R18) «Спецификацию и план можно прочитать и утвердить или вернуть с замечанием»",
      "status": "done"
    },
    {
      "id": "R19",
      "text": "(Б-R18) «Язык экрана русский; строки лежат отдельно, чтобы добавить английский»",
      "status": "done"
    },
    {
      "id": "R20",
      "text": "(Б-R07) «Разрешений два: на планирование, до плана, и на сборку… В каждом число запусков, время, предел токенов и срок»; «разрешение на план не запускает таски; изменить лимит может только действие пользователя»",
      "status": "done"
    },
    {
      "id": "R21",
      "text": "(Б-R07) «Субагентов внутри одной сессии число запусков не видит. Экран говорит это; их расход берётся из журналов сессии»; «Нет данных о токенах — показывается «нет данных»»; «Экран говорит это словами» (предел мягкий)",
      "status": "done"
    },
    {
      "id": "R22",
      "text": "(Б-R23) «Планировщику и ревью нужен ap.py… IDE сама отвечает «да» только командам из списка роли; незнакомая команда — вопрос»; «Навык для планирования и ревью IDE передаёт сама, из своей копии»; «Claude запускается в ручном режиме, без ac…",
      "status": "done"
    },
    {
      "id": "R23",
      "text": "(Б-R23, Б-R20) «Пока сборка ждёт ответа пользователя, без вопроса проходят только чтение и await»; «план не утверждается никакой командой агента»; «при открытом ожидании плана stage build, ticket 01 start и set mode=full от агента не прохо…",
      "status": "done"
    },
    {
      "id": "R24",
      "text": "(Б-R15) «Таблица: задача, сложность, кто делает, кто проверяет, причина. Внизу лимиты и одна кнопка запуска»; «запустить без подтверждённых лимитов нельзя»",
      "status": "done"
    },
    {
      "id": "R25",
      "text": "(Б-R15) «Модель и усилие можно сменить и по ходу сборки, пока таск не начат»; «Усилие предлагается только то, которое умеет выбранная программа»; «Рядом остаётся, что советовала программа»",
      "status": "done"
    },
    {
      "id": "R26",
      "text": "(Б-R15) «правка строки сохраняется после перезагрузки страницы; смена модели у начатого таска отклоняется и при одновременном нажатии и старте»",
      "status": "done"
    },
    {
      "id": "R27",
      "text": "(Б-R19) «У таска видны изменённые файлы, сами изменения, тесты и коммит, только для просмотра. Файл открывается в редакторе пользователя»",
      "status": "done"
    },
    {
      "id": "R28",
      "text": "(Б-R19) «В конце — отчёт: что сделано, что не вошло, какие заглушки остались, как запустить»; «каждое требование манифеста есть в отчёте со своим статусом»",
      "status": "done"
    },
    {
      "id": "R29",
      "text": "(Б-R20) «Снять требование, вернуть упавший таск, сдать с оговорками — только отдельным окном, где пользователь пишет сам. Ничего не подставлено»; «пустой текст отклоняется»",
      "status": "done"
    },
    {
      "id": "R30",
      "text": "(Б-R20) «--by-user с текстом, которого пользователь не вводил, IDE отклоняет»; «answered проходит, только если пользователь ответил на это ожидание»",
      "status": "done"
    },
    {
      "id": "R31",
      "text": "(Б-R20) «manifest.md сверяется после каждого хода агента. Новое dropped, исчезнувшая строка или изменённая цитата без слов пользователя — остановка»; «новая после утверждения [deferred] — тоже остановка с вопросом»",
      "status": "done"
    },
    {
      "id": "R32",
      "text": "(Б-R20, Б-R10) «Opus, Fable и Astra разрешаются кнопкой»; «Подтверждение — одна кнопка, и на экране рядом с ней названы модель, задача или область и число запусков»",
      "status": "done"
    },
    {
      "id": "R33",
      "text": "(Б-R21) «Вход проверяется до первого запуска»; «без входа IDE называет команду, которой войти, и не показывает поля для ключа»",
      "status": "done"
    },
    {
      "id": "R34",
      "text": "(Б-R14) «Первый запуск проверяет Python, Git, вход в Claude и ключи и говорит, что именно сделать. Короткая текстовая версия этой проверки делается в волне 1б»",
      "status": "done"
    },
    {
      "id": "R35",
      "text": "(Б-R11) «Ревью и слепая приёмка идут текущими фазами навыка в новой сессии claude -p»; «Нет второго семейства — экран пишет «проверено той же моделью»»; «слепая приёмка по-прежнему не видит плана»",
      "status": "done"
    },
    {
      "id": "R36",
      "text": "(Б-R06) «точечное ревью после посадки, если у таска «Ревью: да», а после последнего таска — ревью ветки и приёмка»; «поддельная сборка из пяти тасков доходит… до сдачи (1б)»",
      "status": "done"
    },
    {
      "id": "R37",
      "text": "(Б-R22) «тот же план доходит до сдачи в IDE (1б)»; «Вместе они один прогон не ведут: если запись чужая и свежая, IDE только показывает состояние»",
      "status": "done"
    },
    {
      "id": "R38",
      "text": "(Б-R17) «пользователь видит, какие файлы изменил исполнитель, и выбирает: оставить или отложить. Отложенное сохраняется в папку IDE и восстанавливается»",
      "status": "done"
    },
    {
      "id": "R39",
      "text": "(Б-R06) «После перезапуска она показывает незавершённый таск и предлагает «продолжить» или «начать заново». Платный запуск сам не повторяется»",
      "status": "done"
    },
    {
      "id": "R40",
      "text": "(Б-R05) «IDE показывает имена и команды проверки перед сборкой, и действуют они только после согласия пользователя»; «изменения Husky дают вопрос»",
      "status": "done"
    },
    {
      "id": "R41",
      "text": "(Б-§10) «Закончив, поставить «на проверке», назвать, что и как проверить пользователю, и остановиться»",
      "status": "done"
    },
    {
      "id": "R42",
      "text": "«вызов Agent, который отклонили права или который не запустился, сессию не останавливает… Стоп — только для субагента, который отработал, а модель не названа. Добавь критерий и тест»",
      "status": "done"
    },
    {
      "id": "R43",
      "text": "«F-таски ревью и записи IDE о построенном не отменяют утверждение плана. Правка исходных тасков, спецификации или строки проверки — отменяет. Утверждение переживает перезапуск IDE. План, сделанный в чате, утверждается той же кнопкой»",
      "status": "done"
    },
    {
      "id": "R44",
      "text": "«IDE, убитая во время планирования или ревью, после запуска показывает неотвеченную карточку и предлагает продолжить ту же сессию. Оплаченный ответ второй раз не запускается, новый платный запуск — только по кнопке. Кончились запуски — кар…",
      "status": "done"
    },
    {
      "id": "R45",
      "text": "«в режиме manual навык перед сдачей ждёт accept. Нужна карточка «Принять сдачу» с отчётом, закрывает её только пользователь»",
      "status": "done"
    },
    {
      "id": "R46",
      "text": "«после остановки сверкой манифеста пользователь может вернуть строку как было или подтвердить изменение своими словами. Слова, которые он сам ввёл в ответах, считаются его словами»",
      "status": "done"
    },
    {
      "id": "R47",
      "text": "«serve.py сам открывает браузер и печатает адрес без токена, адрес с токеном — только по отдельному ключу --url (по образцу ADR 0001). Ctrl+C в консоли завершает и процессы модели»",
      "status": "done"
    },
    {
      "id": "R48",
      "text": "«Первая проверка смотрит и git user.name/user.email»",
      "status": "done"
    },
    {
      "id": "R49",
      "text": "«После посадки T01 остановись: я сам запущу пункт «и» пробы и пришлю вывод, до этого следующий таск не начинай»",
      "status": "done"
    }
  ],
  "gates": {
    "G1": {
      "ok": false,
      "at": "2026-12-25T21:35:27+01:00",
      "reason": "plan-changed"
    },
    "G2": {
      "ok": false,
      "at": "2026-12-25T21:35:27+01:00",
      "reason": "plan-changed"
    },
    "G3": {
      "ok": true,
      "at": "2026-12-25T21:35:27+01:00",
      "problems": 0
    },
    "G4": {
      "ok": false,
      "at": "2026-12-25T21:35:27+01:00",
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
      "dir": "2026-12-24-ide-wave1a-engine",
      "title": "IDE, волна 1а: двигатель",
      "startedAt": "2026-12-24T22:35:26+01:00",
      "finishedAt": "2026-12-25T09:14:32+01:00",
      "minutes": 639,
      "tickets": 8,
      "repairs": 8,
      "result": "Волна 1а IDE: python ide/run.py --project ПУТЬ ведёт таски плана из чата до коммита; на проверке, с настоящей моделью не запускалась; приёмка с расхождениями",
      "tokens": 2781646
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
    }
  ],
  "logFailures": 0,
  "planContractDigest": "1258c66fabdf845af8d9f5fbd2bfcdfb515213d7a640b33983d079b3781e6dda",
  "planValidationDigest": "046106e5ebd48638859ddec535568e33ec8ebec5ae037340a5d443d58b1f6368",
  "opusApproval": {
    "tickets": [
      "01",
      "02",
      "03",
      "05",
      "06",
      "07"
    ],
    "roles": [],
    "sig": "bc8c9dd6f80d8b3247180292bd7926fceaafbcc395076c2cc7a73ee7f387ba4f",
    "quotes": [
      {
        "at": "2026-12-25T20:18:06+01:00",
        "quote": "Утверждаю план; таски 01, 02, 03, 05, 06 отдать Opus"
      },
      {
        "at": "2026-12-25T20:27:49+01:00",
        "quote": "Opus разрешаю для 01, 02, 03, 05, 06 и для нового таска из пункта 7. Таск 04 остаётся на Sonnet."
      }
    ]
  }
}
