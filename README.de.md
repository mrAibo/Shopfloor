<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/shopfloor-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/shopfloor-logo-light.svg">
    <img src="assets/shopfloor-logo-light.svg" alt="Shopfloor" width="440">
  </picture>
</p>

<h1 align="center">Shopfloor 2.8</h1>

<p align="center"><a href="https://github.com/mrAibo/Shopfloor">GitHub: mrAibo/Shopfloor</a></p>

<p align="center"><strong>Beschreibe, was gebaut werden soll – und bekomm ein fertiges Projekt.</strong></p>

<p align="center"><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <b>Deutsch</b></p>

Shopfloor ist ein Entwicklungs-Framework in Form eines Skills. Er nimmt deine Idee, stellt genau dort Fragen, wo sie sich verzweigt, und erledigt den Rest allein: schreibt die Spezifikation, durchdenkt, woran du nicht gedacht hast, zerlegt die Arbeit in Aufgaben und baut das ganze Projekt. Du musst weder die Spezifikation lesen noch Aufgaben einschätzen noch den Code verstehen.

Er funktioniert für sich allein: Du musst nichts weiter installieren.

### Schnellstart

1. **Installieren** und den Agenten neu starten (Skills werden beim Start geladen): `npx skills add mrAibo/Shopfloor`. Details und eine Variante ohne Terminal: [Installation](#installation).
2. **Beschreiben**: `/shopfloor Ich möchte einen Telegram-Bot, der Reparaturanfragen annimmt`, bei einer großen Idee `/shopfloor brief.md`. Je mehr du erzählst, desto weniger wird geraten.
3. **Bauen**: In Claude Code hält Shopfloor nach dem Plan an; öffne einen **neuen Chat** im selben Ordner und tippe `/shopfloor` (der Grund steht in [So benutzt du es](#so-benutzt-du-es)). Codex läuft in einem Durchgang.
4. **Zuschauen**: Der Agent öffnet das Dashboard selbst und sagt dir, wie du es im Browser öffnest; die Seite aktualisiert sich von allein, kein Internet nötig.

**Günstiger bauen:** Starte den Bau mit Sonnet (`claude --model sonnet`), öffne für jeden neuen Bau einen neuen Chat und schalte unnötige MCP-Server in der Bausitzung ab: Jeder vergrößert den Kontext des Orchestrators bei jedem Schritt.

## Wozu Shopfloor

**Erst die Schienen, dann der Zug.** Shopfloor legt die Strecke, bevor die erste Codezeile entsteht: Deine Worte werden zu einer nummerierten Anforderungsliste, dann zu einer Spezifikation, dann zu kleinen Tasks. Erst danach beginnt der Bau. Nichts von dem, was du bestellt hast, geht unterwegs stillschweigend verloren.

- **Große Projekte bleiben beherrschbar.** Die Arbeit wird in kleine Tasks zerlegt. Jeden erledigt ein frischer Agent, der nur seinen Task, den passenden Teil der Spezifikation und die vereinbarten Schnittstellen bekommt. So versinkt ein langer Bau nicht im eigenen Kontext.
- **Weniger Nacharbeit.** Weil der Plan vor dem Code steht, musst du seltener korrigieren, weder während des Schreibens noch danach. Reviews und eine abschließende Blindprüfung gegen deine ursprünglichen Worte fangen ab, was durchrutscht. „Weniger“ ist das ehrliche Wort: Die Prüfungen schicken selbst manchmal einen Task zur Korrektur zurück.
- **Schneller zu einem lauffähigen Ergebnis.** Du diktierst einmal und beantwortest nur die Fragen, an denen sich die Idee wirklich verzweigt. Unabhängige Tasks laufen nebeneinander; Spezifikation und Code musst du nicht lesen.
- **Tokens gehen dorthin, wo sie zählen.** Jeder Task bekommt Modell und Aufwand passend zu seiner Schwierigkeit: ein günstiges Modell für Routine, ein starkes nur dort, wo es sich lohnt. Ein frischer, kurzer Kontext pro Task ist günstiger als eine lange Sitzung, weil jeder Schritt alles Vorherige neu liest. `ap.py budget` deckelt die Ausgaben, `measure-run.py` zeigt, was tatsächlich angefallen ist.

Was **nicht** behauptet wird: Eine gemessene Zahl „X % weniger Tokens“ gibt es nicht. Die zusätzlichen Review-Stufen kosten ebenfalls Tokens. Was gemessen ist und was nicht, steht in [measuring-cost.md](docs/shopfloor/measuring-cost.md).

### Ohne und mit Shopfloor

| | Ohne | Mit Shopfloor |
|---|---|---|
| Deine Anforderungen | Schrumpfen unterwegs still | Wörtlich nummeriert; nur du kannst eine streichen |
| Lücken in der Beschreibung | Du findest sie nach dem Bau | Für dich durchdacht, so tief wie eingestellt |
| Kontext | Ein langer Chat liest alles neu | Ein frischer Agent und ein Commit pro Task |
| Prüfung | Du liest den Code | Blindabnahme gegen deine eigenen Worte |
| Nächste Sitzung | Der Agent lernt das Projekt neu | `AGENTS.md` entsteht vor der ersten Codezeile |
| Abgebrochener Chat | Von vorn anfangen | `/shopfloor` macht anhand der Dateien weiter |
| Deine Rolle | Manager von Agenten | Auftraggeber |

### Was du bekommst

- [Anforderungen gehen nicht verloren, Lücken werden durchdacht](#zwei-dinge-die-shopfloor-anders-macht)
- [Vier Modi und ein Tiefenregler](#vier-modi): wie viel du gefragt wirst und wie viel für dich durchdacht wird
- [Ein Dashboard, das sich selbst öffnet](#der-fortschritt-ist-immer-sichtbar)
- [Ein Projekt, das sich selbst erinnert](#das-projekt-erinnert-sich-selbst)
- [Ein vorhandenes Projekt fortsetzen oder prüfen](#ein-vorhandenes-projekt-weiterentwickeln) und [nach einem Abbruch fortsetzen](#fortsetzen-wenn-ein-agent-oder-chat-unterbrochen-wurde)
- [Schlüssel werden nie verlangt](#schlüssel-passwörter-und-zugänge), du nennst sie nur
- [Kostenkontrolle](#sparsamer-arbeiten)
- [Shopfloor Studio](#shopfloor-studio-bauen-in-einem-eigenen-fenster): derselbe Bau in einem eigenen Fenster, ohne Chat (in Entwicklung)

<p align="center">
  <a href="assets/dashboard-31-desktop.png"><img src="assets/dashboard-31-desktop.png" width="650" alt="Dashboard 3.1, Desktop-Layout mit synthetischen Daten"></a>
  <a href="assets/dashboard-31-narrow.png"><img src="assets/dashboard-31-narrow.png" width="230" alt="Dashboard 3.1, schmales Layout mit synthetischen Daten"></a>
</p>

<p align="center"><sub>Dashboard 3.1 · Vorlage 2.8, Design Aurora · synthetische Demonstrationsdaten</sub></p>
<p align="center"><a href="assets/dashboard-31-models.png"><img src="assets/dashboard-31-models.png" width="830" alt="Shopfloor 2.8: Modelle, Token-Verbrauch und Worktrees; synthetische Demo"></a></p>

**Und du siehst jederzeit, was gerade passiert.** Zu Beginn des Baus öffnet der Agent das Dashboard selbst — eine einzelne HTML-Datei, die du weder suchen noch starten musst. Die Farbe der Kopfzeile zeigt den Zustand auf einen Blick: blau — der Bau läuft, orange — er wartet auf deine Antwort, grün — fertig. Darunter: was gerade passiert, wie viel noch übrig ist, jede Aufgabe als farbiger Balken und jede deiner Anforderungen in deinen eigenen Worten. Die Zeitmesser laufen live, die Seite aktualisiert sich selbst, Internet ist nicht nötig.

---

**Bereits laufende Projekte:** Das aktuelle Dashboard 3.1 ist eine kopierte HTML-Datei; es aktualisiert sich in bestehenden Projekten nicht automatisch.
[Aktualisiere es sicher](docs/shopfloor/gui-clients.md), ohne Aufgaben zurückzusetzen.

**Projekte mit dem alten Namen (`.autopilot/`):** Schließe den laufenden Bau ab, aktualisiere den Skill und führe im Projekt
`python3 "<Skill-Ordner>/tools/ap.py" migrate --project .` aus. Der Befehl verschiebt den Ordner samt Archiv der Bauten,
passt die Namen im Projektgedächtnis, in `.gitignore`, Hooks und Agentenprofilen an und kopiert den Signaturschlüssel nach
`~/.shopfloor/`. Der alte Schlüssel bleibt, nicht umgezogene Projekte laufen weiter ([Details](docs/adr/0037-shopfloor-folder-names.md)).

**Was fertig ist:** die ursprünglichen Skill-Stufen, Anforderungs-Gates,
die Modell-Routing-Richtlinie, das Dashboard, die Git-Isolation und vertrauenswürdige Tests.
**Was unverifiziert bleibt:** die native Ausführung benannter Agenten in der
Codex-GUI-Sitzung des Eigentümers und belegte Einsparungen. (Claude Code ist in der Desktop-App
und in der Terminal-CLI qualifiziert; siehe den Hinweis zu 2.4.0 oben.)
Der optionale Codex-CLI-Pfad startet derzeit **keine** kostenpflichtigen Modelle.

Siehe [Umfang und optionale Komponenten](docs/shopfloor/scope-and-labs.md), [Testdetails](docs/history/STATUS.md) und
[Host-Werkzeuge](docs/shopfloor/controller.md).

Gemessene Ergebnisse für 2.2 gegenüber 2.3 findest du im [reproduzierbaren Offline-Benchmark R06](docs/shopfloor/r06-offline-benchmark.md). Er misst reine Host-Git-/CLI-Prüfungen ohne Modellaufrufe. **Einsparungen bei KI-Tokens zwischen 2.2 und 2.3 sind nicht belegt**; was das Modell der Hauptsitzung und das Ticket-Routing sparen, ist in [measuring-cost.md](docs/shopfloor/measuring-cost.md) gemessen.

## Stand und Grenzen

Alles Folgende sind Release-Stand und bekannte Grenzen; danach kommt die Installation.

> **Entwicklungsstand und Übergabe:** [STATUS.md](docs/history/STATUS.md) hält den gemergten Stand von main, die aktuelle Validierung, ungelöste Blocker und Anweisungen zum Weitermachen fest.

> **Cargo-Testprüfung nach dem Release:** [Vertrauenswürdige Offline-Cargo-Integrationstests](docs/shopfloor/trusted-cargo-tests.md) werden auf dem aktuellen Entwicklungsstand `main` für eingeschränkte, eigenständige Rust-Crates ohne Abhängigkeiten unterstützt, mit Test/Manifest/Lock fest an die Basis gebunden, unabhängigem Wiederholungslauf auf dem Host und ohne beliebige Befehle. Das ändert **nicht** den veröffentlichten, rein Python-basierten Tag `v2.3.0` und bedeutet keine Sandbox.

> **Git-Vorabprüfung für bestehende Projekte:** Eine [schreibgeschützte Repository-Diagnose](docs/shopfloor/repository-preflight.md) erkennt grundlegende Hindernisse für die Git-Isolation, ohne Dateien zu ändern oder Dateinamen preiszugeben. Das ist projektunabhängige Shopfloor-Funktionalität.

> **Routing nur nach Modell (Änderung nach 2.3):** Wenn ein Host das Modell des benannten Agenten wirklich durchsetzen, aber keinen Effort setzen kann, erlaubt `effort_selection:false` Profile ohne Effort-Feld. Der angezeigte Effort ist nur ein Hinweis. Die Prüfungen von Modell, Name und Host bleiben Pflicht; die native Agentenunterstützung der Codex-GUI wird durch diese Änderung **nicht** freigeschaltet. Siehe [Modell-Routing](docs/shopfloor/model-routing.md).

> **Automatische Modellwahl bei der Planung:** `ap.py plan-models` wählt Modell und Reasoning Effort **pro Ticket** nach Komplexität und Risiko. `--apply` registriert alle Profile nur bei vom Host unterstützten Fähigkeiten. Siehe [adaptives Routing](docs/shopfloor/model-routing.md). Das belegt nicht die tatsächliche Ausführung in der GUI.

> **Sicherer sequenzieller Fallback:** Der [hostverifizierte Ein-Ticket-Modus](docs/shopfloor/sequential-host.md) nutzt echte Git-Worktrees und unabhängige Tests, wenn benannte GUI-Subagenten nicht verfügbar sind. Das verifiziert weder das aktuelle GUI-Modell/den Effort noch die Token-Abrechnung. Hat Codex einen noch nicht gestarteten Lauf wegen der Subagenten-Prüfung angehalten, schaltet `py -3 .shopfloor/ap.py execution sequential-host --no-serve` ihn ohne `init` um. Nötig ist eine verifizierte Git-Basis; die veröffentlichte 2.3.0 akzeptiert Python unittest, spätere Entwicklung brachte einen begrenzten Cargo-Testadapter.

> **Release-Qualifikation:** [R01–R06-Nachweise und der abgegrenzte Support in 2.3.0](docs/shopfloor/release-readiness.md) — der sequenzielle Host-Modus von Codex ist veröffentlicht; native benannte GUI-Agenten und Modellerzwingung sind weiterhin nicht verifiziert; das strikte Routing von Claude Code ist in 2.4.0 stabil (Desktop-App und Terminal-CLI).

> **Shopfloor 2.3.0 — eingeschränkter Codex-Release.** Unterstützter Ablauf: expliziter [sequenzieller Host-Modus](docs/shopfloor/sequential-host.md) mit jeweils einem Git-isolierten Ticket und unabhängiger Verifikation per Python-unittest auf dem Host. **Nicht enthalten:** garantierte native benannte Subagenten der Codex-GUI, erzwungenes GUI-Modell/Effort, verifizierte Abo-Abrechnung oder automatische CLI-/API-Inferenz. Siehe [Release-Umfang](docs/shopfloor/release-readiness.md), [STATUS.md](docs/history/STATUS.md) und [brief.md](brief.md).

> **Shopfloor 2.4.0 — Claude Code.** Claude Code mit Abonnement wird im strikten Routing-Modus unterstützt und wurde live in der Desktop-App und in der Terminal-CLI (headless `claude -p`) qualifiziert: siehe [claude-code.md](docs/shopfloor/claude-code.md) und die [Qualifikationsergebnisse](docs/shopfloor/claude-qualification.md). Bekannte Grenzen:
> - parallele Tickets sind nur mit `--isolated-tickets` (Shopfloor-eigene Worktrees) live getestet; in einem gemeinsamen Baum führe sie einzeln aus;
> - nutze `/subtask` und `/fork` nicht während strikter Tickets;
> - ein eigener `ANTHROPIC_BASE_URL`-/`ANTHROPIC_MODEL`-Router ändert, was läuft und was die Attestierung sieht.

## Installation

### Wenn du lieber kein Terminal öffnen willst

Öffne deinen KI-Agenten — Claude Code, Cursor, Codex — und füge das hier ein:

```
Installiere mir den Skill Shopfloor. Führe im Terminal aus:

npx skills add mrAibo/Shopfloor --skill shopfloor -g -y -a <setz dich selbst ein: claude-code, cursor, codex>

Falls npx nicht gefunden wird, gib mir einen Link zum Download von Node.js und warte.
Installiere sonst nichts.
Wenn du fertig bist, sag mir in einer Zeile, dass alles bereit ist und dass die Sitzung neu gestartet werden muss.
```

Den Rest erledigt der Agent. Starte ihn danach neu — Skills werden beim Start geladen.

Dieser Befehl ist für die **erste** Installation. Das spätere Aktualisieren läuft über [einen anderen Befehl](#aktualisieren-und-entfernen).

### Im Terminal

Kopiere diese Zeile:

```bash
npx skills add mrAibo/Shopfloor
```

Der Installer fragt, welche Skills für welche Agenten installiert werden sollen — bestätige einfach.

<details>
<summary>Installation in einer Zeile, ohne Rückfragen</summary>

```bash
npx skills add mrAibo/Shopfloor --skill shopfloor -a claude-code -g -y
```

| Flag | Was es bewirkt |
|------|----------------|
| `--skill shopfloor` | Installiert nur Shopfloor |
| `-a claude-code` | Installiert für Claude Code |
| `-g` | Global — der Skill steht in jedem Projekt zur Verfügung |
| `-y` | Keine Rückfragen |

Ohne `-g` wird der Skill nur in den aktuellen Projektordner installiert.

</details>

**Voraussetzungen:** [Node.js](https://nodejs.org) (für `npx`) und ein beliebiger unterstützter KI-Agent — Claude Code, Cursor, Codex und [70+ weitere](https://github.com/vercel-labs/skills#supported-agents). Sonst nichts.

---

## So benutzt du es

Hier geht es um den Skill im Chat. Den Bau in einem eigenen Fenster führt [Shopfloor Studio](#shopfloor-studio-bauen-in-einem-eigenen-fenster).

Öffne deinen Agenten im Ordner des künftigen Projekts und tippe:

```
/shopfloor Ich möchte einen Telegram-Bot, der Reparaturanfragen für Haushaltsgeräte annimmt
und in eine Google-Tabelle schreibt
```

Shopfloor startet **nur mit diesem Befehl**. Von selbst startet er nie, auch nicht, wenn du „bau es einfach“ schreibst: Er legt ein Repository an, schreibt Code und committet, und das soll nur auf dein Wort hin beginnen.

### In Claude Code: zwei Durchgänge — Plan, dann Bau

Ein Projekt (neu oder bestehend) braucht **zwei Chats** im selben Ordner:

1. **Plan.** Öffne einen Chat im Projektordner. Wähle das Modell: **Sonnet** für normale Aufgaben, **Opus** nur, wenn die Idee groß oder noch unscharf ist. Tippe `/shopfloor` mit deiner Idee oder einer Datei (`/shopfloor brief.md`). Beantworte die Fragen. Shopfloor schreibt die Spezifikation und die Aufgabenliste, registriert die Bau-Agenten und **hält an** mit: *„Die Bau-Agenten sind registriert … öffne einen neuen Chat in diesem Ordner und tippe `/shopfloor`“*.
2. **Bau.** Öffne einen **neuen** Chat im selben Ordner, wähle **Sonnet**, tippe nur `/shopfloor`. Er übernimmt den Plan und baut das Projekt bis zum Ende: wieder ohne Fragen, das Dashboard zeigt den Fortschritt, am Ende kommt ein Bericht.

Warum zwei Chats: Claude Code sieht nur Agenten, die beim Start des Chats schon existierten, deshalb kann der Bau nicht im Planungs-Chat laufen. Und ein frischer Chat mit Sonnet ist der günstigere Weg zu bauen (in unserer Messung etwa die Hälfte der Kosten gegenüber dem ganzen Lauf auf Opus).

Terminal: `claude --model opus` (oder `sonnet`) → `/shopfloor …`; danach ein neues `claude --model sonnet` → `/shopfloor`. Bricht ein Chat an irgendeiner Stelle ab, öffne einen neuen im Ordner und tippe `/shopfloor` — der Lauf geht dort weiter, wo er stehen geblieben ist. **Codex** arbeitet wie bisher in einem Durchgang.

**Wenn die Aufgabe groß ist, leg sie in eine Datei.** Eine ausführliche Beschreibung passt nicht in eine Chatzeile, und du solltest sie nicht kürzen: Je mehr du erzählst, desto weniger muss für dich geraten werden. Lege neben dem Projekt eine Datei an — beliebiger Name, `brief.md`, `idea.txt`, `task.md` — und beschreibe darin alles frei: was das Projekt ist, für wen, was es können muss, was dir an der Konkurrenz nicht gefällt, welche Budget- und Terminvorgaben es gibt. Dann verweise einfach darauf:

```
/shopfloor brief.md
```

```
/shopfloor deep docs/idea.md aber ohne Kartenzahlung
```

Der Agent liest die Datei und übernimmt ihren Inhalt als Aufgabe; deine Datei bleibt unberührt, und eine Kopie landet in `.shopfloor/` — gegen genau diese Kopie wird das Ergebnis am Ende geprüft. Wörter, die hinter dem Pfad stehen, gehören zur selben Aufgabe.

Danach beantwortest du nur noch ein paar Fragen ganz am Anfang.

Die erste Antwort des Agenten sagt dir, in welchem Modus er arbeitet und welche anderen es gibt, und **er öffnet das Dashboard selbst** — keine Befehle zum Merken, keine Dateien zum Suchen:

```
Modus: Halbautomatik · Tiefe: normal — ich frage nur, was die Aufgabe offenlässt, den Rest baue ich selbst.
Dashboard ist offen und aktualisiert sich selbst. Im Browser öffnen: `python3 .shopfloor/ap.py url` gibt die Adresse aus
Projektgedächtnis — AGENTS.md (+ CLAUDE.md, das darauf verweist).

Du kannst jederzeit wechseln, sag einfach:
• „vollautomatisch“ — ich frage gar nichts
• „interviewe mich“ — ich gehe die Aufgabe mit Fragen bis zum Ende durch, dann baue ich selbst
• „jeden Schritt freigeben“ — dasselbe, und du gibst zusätzlich Spezifikation und Aufgabenliste frei
• „genau wie geschrieben“ / „geh in die Tiefe“ — weniger oder mehr Ausarbeitung über das Gesagte hinaus
```

Fragen kommen in **Runden**: mehrere auf einmal, nummeriert, jeweils mit der Antwort, die der Agent selbst wählen würde. Bist du mit allen einverstanden — antworte „ok“; bei einer nicht — „2 — eine Tabelle, der Rest ok“.

### Typische Szenarien

| Du willst … | Durchgang 1 (Plan) | Durchgang 2 (Bau) |
|---|---|---|
| **Ein neues Projekt bauen** | Leerer Ordner, Sonnet (Opus bei großer oder unscharfer Idee): `/shopfloor <Idee>` oder `/shopfloor brief.md`, Fragen beantworten | Neuer Chat, Sonnet: `/shopfloor` |
| **Eine Funktion zu einem vorhandenen Projekt hinzufügen** | Projektwurzel, Sonnet: `/shopfloor füge CSV-Export hinzu, API und Daten unverändert lassen` | Neuer Chat, Sonnet: `/shopfloor` |
| **Probleme in einem Projekt finden** | Projektwurzel, Sonnet: `/shopfloor Audit` (oder `Audit: Sicherheit`) — nur lesend, schreibt `.shopfloor/audits/<Datum>-audit.md` | — |
| **Gefundenes aus dem Audit beheben** | Befunde im Bericht mit `[x]` anhaken, dann `/shopfloor .shopfloor/audits/<Datum>-audit.md` | Neuer Chat, Sonnet: `/shopfloor` |
| **Nach einer Pause oder einem abgebrochenen Chat weitermachen** | — | Neuer Chat im selben Ordner: `/shopfloor` — macht an derselben Stelle weiter |

In **Codex** ist jedes Szenario ein Durchgang, ohne zweiten Chat. Den Fortschritt zeigt das Dashboard, das der Agent selbst öffnet; am Ende kommt ein Bericht in einfachen Worten.

---

## Shopfloor Studio: Bauen in einem eigenen Fenster

Shopfloor arbeitet auf zwei Arten: als Skill im Chat und als Shopfloor Studio, ein eigenes Programm. Regeln, Anforderungen und Prüfungen sind dieselben. Im Fenster und in der Konsole heißt es jetzt „Studio“; in den Dokumenten und Befehlen bleiben Ordner und Namen `ide`.

| | Skill im Chat | Shopfloor Studio |
|---|---|---|
| Wo | Chat in Claude Code, Codex oder Cursor | Eigenes Programm, Seite im Browser |
| Start mit | `/shopfloor <Idee>` | `ide/serve.py` |
| Wer den Bau führt | Der Agent im Chat | Das Programm: Es gibt dem Modell die Tasks, prüft und committet |
| Was du entscheidest | Du antwortest im Chat | Du drückst Knöpfe auf Karten |
| Modelle | Was dein Agent bietet | Claude über Claude Code; einzelne Tasks über DeepSeek (einer live erprobt) |
| Stand | Stabile Version | In Entwicklung, Branch `ide`, Fenster nur auf Russisch |

<p align="center"><img src="assets/ru/ide-plan.png" width="830" alt="Studio vor dem Bau: Task-Tabelle mit Modellen, Grenzen und Verlauf; Demonstrationsdaten"></p>
<p align="center"><sub>Der Plan vor dem Bau · Demonstrationsdaten</sub></p>

### Wozu es Studio gibt

Im Chat führt ein und derselbe Agent den Bau und achtet auch auf die Regeln. Bei einem langen Bau wächst sein Kontext, und er kann einen wichtigen Schritt auslassen. In Studio hält ein gewöhnliches Programm die Reihenfolge ein; das Modell schreibt nur Code und beantwortet Fragen.

- **Das Wort des Modells reicht nicht.** „Fertig“ zählt erst, wenn Studio die Prüfung selbst ausgeführt hat. Auch den Commit macht Studio.
- **Fremde Änderungen fallen sofort auf.** Nach jedem Task vergleicht Studio, welche Dateien sich geändert haben, und zeigt dir Änderungen außerhalb der Zone des Tasks.
- **Wichtiges entscheidest du.** Ein bezahlter Start, der Plan und die Abnahme warten auf deinen Knopf.
- **Das Führen des Baus kostet keine Tokens.** Nur die Arbeit des Modells kostet welche; wie viel das spart, wurde nicht gemessen.
- **Ein Abbruch ist nicht schlimm.** Studio merkt sich, wo es aufgehört hat, und zeigt den Verbrauch und den Rest des Limits.

**Was du wählen solltest:** den Skill im Chat, wenn du die stabile Version, Codex oder Cursor brauchst. Studio, wenn du den ganzen Bau in einem Fenster sehen willst und eine Version in Entwicklung akzeptierst.

### Studio aus dem Chat

Du kannst Studio auch aus einem Chat mit einem Agenten steuern, der ein Terminal hat (Claude Code, Codex, OpenCode). Den Bau führt Studio selbst; der Agent gibt die Aufgabe weiter, wartet und sagt dir, wann du gebraucht wirst. Das schützt vor einem Versehen, nicht vor böser Absicht: Ein Programm mit deinen Rechten kann mehr.

**So schaltest du es ein**

- Claude Code: Kopiere den Skill in deinen Skill-Ordner: `cp -r ide/claude/shopfloor-studio ~/.claude/skills/` (Studio selbst schreibt nichts in deinen Home-Ordner).
- Codex und OpenCode: Sag dem Agenten, er solle `docs/ide/agent.md` lesen.
- Nenne dem Agenten den Shopfloor-Ordner: `ide/agent.py` liegt dort und nicht in deinem Projekt, der Agent braucht den vollen Pfad.
- Der Agent startet Studio mit `python ide/agent.py --project PFAD start --task "…"`. Die Fensteradresse mit Token sieht er nie: Den Browser öffnet Studio selbst.

**Was du dem Agenten schreibst**

- „Bau das in Studio: …“
- „Was ist gerade in Studio los?“
- „Wirf einen zweiten Blick auf das Ergebnis“ — nur auf deine Bitte; der Agent nennt sein Modell, und der Verlauf zeigt, ob es dasselbe ist, das den Code geschrieben hat. Der zweite Blick entscheidet nichts.

**Was bei dir bleibt** (der Server lehnt den Agenten ab und nennt den Knopf):

1. ein bezahlter Start und seine Grenzen;
2. die Freigabe von Spezifikation und Plan;
3. die Abnahme der Lieferung;
4. die Wahl von Opus, Fable oder Astra (einen solchen Knopf gibt es noch nicht; wenn er kommt, bleibt er deiner);
5. Zahlung über das Abo hinaus;
6. eine Anforderung streichen oder zurückstellen;
7. einen gescheiterten Task zurück in die Warteschlange;
8. Lieferung mit Vorbehalten.

„Bau starten“ und „Fortsetzen“ nach einem Stopp drückst ebenfalls du. Gewöhnliche Fragen des Planungsmodells beantwortet der Agent nur, wenn du im Fenster „Агент отвечает на вопросы“ einschaltest; bei jedem Start ist es aus, und der Verlauf zeigt, dass der Agent geantwortet hat. Details: `docs/ide/agent.md`.

**Live geprüft:** ein kleiner Bau unter Windows, von der Aufgabe bis zur Übergabe, mit Claude Code als Agent. Mit Codex und OpenCode sowie unter Linux und macOS gab es keine Live-Läufe. **Nicht fertig:** Die Modellwahl per Knopf und ein zweites Modell zur Prüfung sind nicht gebaut.

### Was Studio braucht

- [Python](https://www.python.org/downloads) 3.11 oder neuer und [Git](https://git-scm.com/downloads) mit deinem Namen und deiner E-Mail.
- Claude Code mit Anmeldung: `claude auth login`. Ein Abo reicht, ein Feld für Schlüssel hat Studio nicht.
- Das Repository selbst: `npx skills add` installiert nur den Skill. Hol dir den Branch `ide`:

```bash
git clone -b ide https://github.com/mrAibo/Shopfloor.git
```

### Der erste Bau in Studio

Die Knöpfe stehen hier so, wie sie im Fenster heißen, mit Übersetzung.

1. **Starte Studio** in einem normalen Terminal (PowerShell, cmd, Terminal). Der Projektordner muss existieren und darf leer sein:

   ```bash
   python Shopfloor/ide/serve.py --project "PFAD ZUM PROJEKT"
   ```

   Der Browser öffnet sich von selbst. Wenn nicht, beende Studio und starte es mit `--url`: Dann wird die vollständige Adresse ausgegeben. Sie enthält den Zugangsschlüssel zum Fenster, gehört also nicht in Chats oder Screenshots.
2. **Erste Prüfung.** Das Fenster zeigt, was fehlt und was zu tun ist. Das Git-Repository legt ein Knopf an.
3. **Aufgabe.** Beschreibe mit eigenen Worten, was gebaut werden soll, wähle den Planer und drücke «Начать планирование» (Planung starten). Das Modell startet erst, wenn du die Grenzen erlaubst: Zahl der Starts, Minuten, Tokens und Stunden.
4. **Fragen und Plan.** Beantworte die Karten, dann gib Spezifikation und Plan frei. Den Plan kannst du mit einer Anmerkung zurückgeben.
5. **Bau.** Die Tabelle zeigt, welches Modell welchen Task übernimmt; bei einem nicht begonnenen Task kannst du es ändern. Drücke «Начать сборку» (Bau starten) und wähle: «Авто» (automatisch) führt den Code des Projekts ohne Rückfrage aus, «Спрашивать» (fragen) fragt vorher.
6. **Ergebnis.** Review und Abnahme macht Studio selbst und fragt, ob du das Ergebnis annimmst. Danach zeigt es einen Bericht: was zu jeder Anforderung erledigt ist, was offen bleibt und wie das Projekt gestartet wird.

### Einen Task an DeepSeek geben (optional)

Planung und Prüfung macht immer Claude, aber den Code eines einzelnen Tasks kann DeepSeek über das Programm DeepSeek Harness (`dsh`) schreiben. Mit dem echten DeepSeek ist bisher ein Task erprobt, unter Windows, fang also mit einem einfachen an.

1. **Vorbereiten.** `dsh --version` muss im Terminal funktionieren; Studio ist auf Version `0.2.2-rc.1` ausgelegt. Den DeepSeek-Schlüssel legst du in die Umgebungsvariable `DEEPSEEK_API_KEY` oder als Zeile `DEEPSEEK_API_KEY=…` in die `.env` des Projekts. Diese Datei darf nicht in git landen.
2. **Task wählen.** Gib den Plan frei und starte den Bau noch nicht. Im Fenster lässt sich DeepSeek noch nicht wählen, gib deshalb im Projektordner ein (`01` ist die Nummer des Tasks; unter macOS und Linux `python3` statt `py -3`):

   ```bash
   py -3 .shopfloor/ap.py ticket 01 route --provider deepseek --model deepseek-flash --effort high --reason "einfacher Task"
   ```

   Das Modell ist hier nur ein Vermerk: `dsh` nimmt es aus den eigenen Einstellungen.
3. **Starten.** Warte fünf Minuten und drücke «Начать сборку» (Bau starten). Studio fragt, ob der Code des Projekts an DeepSeek gehen darf. Ohne dein Ja wird nichts gesendet.

Dollar für DeepSeek zählt Studio nicht, du siehst sie in deinem DeepSeek-Konto. Zahl der Starts und Zeit sind wie sonst begrenzt.

### Anhalten, Grenzen und Fehlschläge

- **Anhalten:** Knopf «Остановить» (anhalten) oder Strg+C im Terminal. Ein geschlossener Tab hält den Bau nicht an. Starte denselben Befehl wieder und drücke «Продолжить» (fortsetzen): Erledigtes bleibt erhalten.
- **Verbrauch:** Jeder Modellstart kostet Geld oder zählt auf das Limit deines Abos. Das Fenster zeigt Verbrauch, Prognose und Rest des Limits und fragt, wenn weniger als deine Reserve übrig ist. Die Grenzen sind weich: Ein Start kann den Rest überschreiten.
- **Ein Task ist gescheitert oder die Abnahme nicht bestanden:** «Вернуть в очередь» (zurück in die Warteschlange) gibt dem Task einen neuen Versuch, «Сдать с оговорками» (mit Vorbehalt abschließen) beendet den Bau so, wie er ist. Beides braucht deine eigenen Worte.
- **«state.js только что менял кто-то другой»:** Etwas anderes als Studio hat den Lauf gerade geändert. Warte fünf Minuten.
- **Welches Projekt Studio ablehnt:** die Kopie von Shopfloor, aus der es selbst läuft.
- **Sicherheit:** Der Code des Projekts läuft auf deinem Rechner. Dateien außerhalb des Projekts und das Netz sind nicht vollständig gesperrt.

Alle Fragen, die Grenzen des Schutzes und der Weg ohne Browser (auf Russisch): [docs/ide/engine.md](docs/ide/engine.md). Pläne: [docs/ide-brief.md](docs/ide-brief.md). Was neu ist: [CHANGELOG.md](CHANGELOG.md).

---

## Ein vorhandenes Projekt weiterentwickeln

**Shopfloor ist nicht auf neue Repositories beschränkt.** Öffne Codex, Claude Code oder
einen anderen Skill-fähigen Agenten **im Wurzelverzeichnis deines bestehenden Projekts**, nicht
im Quellrepository von Shopfloor. Stelle sicher, dass der Skill installiert ist, und starte
eine neue Aufgabe, die beschreibt, was sich ändern soll:

```text
/shopfloor Erweitere diese bestehende Anwendung um einen CSV-Export.
Erhalte die aktuelle API, die Datenbank, die Tests und die Nutzerdaten.
```

Oder schreibe deinen Wunsch in eine Datei im Projekt und rufe `/shopfloor brief.md` auf.
Der Agent untersucht zuerst das Repository, seinen Git-Verlauf und Worktree,
`AGENTS.md` / `CLAUDE.md`, den aktuellen Stack, die Tests und festgehaltene Entscheidungen.
Er **nutzt den vorhandenen Code weiter**, schreibt Anforderungen für die *neue Änderung*
und plant nur die fehlende Arbeit. Deine nicht committeten Änderungen löscht, überschreibt, stasht
oder resettet er nicht und committet sie auch nicht. Vor
destruktiven Aktionen oder Änderungen außerhalb des vereinbarten Umfangs muss er fragen.

Gibt es im Projekt schon einen Ordner `.shopfloor/`, prüft der Agent
`.shopfloor/state.js`, **bevor** er entscheidet, ob ein neuer Lauf beginnt.
Ein abgeschlossener Lauf bleibt in der Historie; eine neue Funktion kann einen neuen Lauf starten.
Um **denselben abgeschlossenen Lauf** zu erweitern, statt einen eigenen anzulegen,
gibt es im Skill den dokumentierten Weg `reopen`. In keinem der beiden Fälle muss
das Projekt von Grund auf neu gebaut werden.

> **Ein vorhandenes Projekt prüfen.** `/shopfloor Audit` (oder `/shopfloor Audit: Sicherheit und Performance`) liest das Projekt und schreibt einen Bericht nach `.shopfloor/audits/<Datum>-audit.md` – sonst ändert es nichts: keine Änderungen, keine Commits, keine Installationen, kein Netzwerk. Günstige Explorer prüfen parallel je einen Bereich (Korrektheit, Sicherheit, Performance, Tests, toter Code, Doku, Abhängigkeiten), und ein stärkerer Prüfer behält nur, was er im Code mit einem konkreten Fehlerszenario bestätigt. Jeder Befund hat eine ID (`A01`…) und ein Kästchen. Hake an, was behoben werden soll, und starte `/shopfloor .shopfloor/audits/<Datei>.md` – der Build übernimmt nur die angehakten Punkte. Details: [docs/shopfloor/audit.md](docs/shopfloor/audit.md).

## Fortsetzen, wenn ein Agent oder Chat unterbrochen wurde

**Nichts startet sich im Hintergrund von selbst neu.** Öffne nach einem Absturz, Kontextlimit,
geschlossenem Terminal oder verlorenem Chat **dasselbe Projektverzeichnis** in einer
neuen Agentensitzung und gib ein:

```text
/shopfloor
```

Der Projektagent — nicht du — folgt dann
[`phases/0-resume.md`](skills/shopfloor/phases/0-resume.md):

1. Den unfertigen Lauf anhand von `.shopfloor/state.js` identifizieren; das Gedächtnis des Projekts
   (`AGENTS.md` / `CLAUDE.md`), sein Manifest, datierte
   `*-brief.md`-Dateien, Schnittstellen, Tickets und die aktuelle Phase lesen. Die Datei
   `.shopfloor/PROGRESS.md` als zusätzlichen Kontext lesen, nicht als Ersatz
   für den aktuellen Zustand. **`init` nicht erneut starten.**
2. `git status --short --branch` und `python3 .shopfloor/ap.py commits` ausführen. Prüfen, dass
   erledigte Aufgaben ihre tatsächlichen Commits noch haben. Unterbrochene
   Aufgaben und ihre ausstehenden Worktrees/Diffs untersuchen, bevor der Status einer Aufgabe zurückgesetzt wird.
   Unfertigen Code nicht verwerfen, nicht blind übernehmen und nicht automatisch committen.
3. Das lokale Dashboard wiederherstellen und die aktuelle Phase, die nächste Aufgabe und
   jede offene Frage anzeigen. Die etablierten Prüfungen des Projekts erneut ausführen, bevor
   es weitergeht; bereits akzeptierte Aufgaben oder schon beantwortete
   Fragen **nicht** wiederholen. Wurde eine Entscheidung nie gespeichert, nur nach dieser fragen.
4. Vom letzten **verifizierten** Punkt aus fortsetzen. Die verborgenen
   Gedanken des vorigen Chats oder ein Modell-Werkzeugaufruf, der nie dauerhafte Dateien erzeugt hat, **lassen sich
   nicht wiederherstellen**; als Beleg zählen nur committeter Code und gespeicherter Zustand.

Besitzt bereits eine andere laufende Sitzung den Lauf, muss der Agent **anhalten, statt
zwei Schreiber** auf denselben `state.js` loszulassen. Lösche nicht
`.shopfloor/`, bearbeite `state.js` nicht von Hand und führe kein `git reset --hard` aus,
um eine Fortsetzung zu „reparieren“. Ein Agent, der auf die Projektdateien nicht zugreifen kann, muss das sagen,
statt so zu tun, als hätte er weitergemacht.

Das ist die **Fortsetzung eines unfertigen Laufs**; für *neue Arbeit nach einem abgeschlossenen
Lauf* gilt der vorige Abschnitt. Lies die ausführliche
[Entscheidungstabelle der Vorabprüfung](skills/shopfloor/phases/0-preflight.md)
und die [Worktree-Wiederherstellungsregeln](docs/shopfloor/worktrees.md).

---

## Vier Modi

Nach `/shopfloor` kannst du ergänzen, wie eng du beteiligt sein willst. Ergänzt du nichts, bekommst du **Halbautomatik**.

| Modus | Wie du ihn einschaltest | Was du gefragt wirst |
|---|---|---|
| **Vollautomatisch** | `/shopfloor full ...` oder „vollautomatisch“ | Nichts. Am Ende — eine Liste der Entscheidungen, die für dich getroffen wurden |
| **Halbautomatik** *(Standard)* | nichts zu ergänzen | Nur, was die Aufgabe offenlässt: meist eine oder zwei Fragerunden. Ist alles klar — keine |
| **Interview** | `/shopfloor interview ...`, „interviewe mich“, „frag mich alles“ | Jede Verzweigung, dazu die Stellen, an denen die Idee scheitern könnte. Dann baut er allein |
| **Manuell** | `/shopfloor manual ...` oder „jeden Schritt freigeben“ | Wie Interview, danach dein „ok“ zur Spezifikation und zur Aufgabenliste |

```
/shopfloor full eine Landingpage für einen Pizza-Lieferdienst

/shopfloor Ein Telegram-Bot zur Buchung von Maniküre-Terminen

/shopfloor manual CRM für eine Autowerkstatt, ich möchte die Spezifikation selbst freigeben
```

Die Wörter `full`, `semi`, `interview`, `manual` schreibst du ohne Bindestriche. Den Modus kannst du unterwegs ändern — „wechsle auf manuell“ — er gilt ab der nächsten Stufe.

**Was kein Modus ändert:** Der Agent fragt vor allem, was sich nicht rückgängig machen lässt — Veröffentlichung, Zahlungen, Nachrichten an Personen, Löschen von Daten. Und kein Modus schaltet den Abgleich mit deiner ursprünglichen Aufgabe ab.

---

## Tiefe

Ein eigener Regler, unabhängig vom Modus. Der Modus bestimmt, **wie viel du gefragt wirst**; die Tiefe bestimmt, **wie viel für dich durchdacht wird**.

| Tiefe | Wie du sie einschaltest | Was der Agent tut |
|---|---|---|
| **Strict** | `/shopfloor strict ...` oder „genau wie geschrieben“ | Nur, was du geschrieben hast. Keine eigenen Funktionen — auch keine guten. Fehler und leere Zustände werden trotzdem behandelt: Ohne sie funktioniert eine Anforderung schlicht nicht |
| **Normal** *(Standard)* | nichts zu ergänzen | Arbeitet die Lücken durch, die das Ergebnis offensichtlich verderben würden. Er darf Eigenes ergänzen, aber jeweils an eine deiner Anforderungen gebunden |
| **Maximum** | `/shopfloor deep ...` oder „geh in die Tiefe“, „denk es durch“ | Jede Anforderung durchläuft die volle Checkliste: erster Start, leerer Bildschirm, falsche Eingabe, Fehlschlag, abgebrochene Verbindung, Wachstum, Berechtigungen, Folgen |

```
/shopfloor strict ein Feedback-Formular, genau wie beschrieben

/shopfloor deep ein Online-Shop für Keramik

/shopfloor full deep ein Marktplatz für Handwerker
```

Die Reihenfolge der Wörter ist egal, beide Einstellungen sind optional. Wie den Modus kannst du auch die Tiefe unterwegs ändern: „weniger Eigenes“ oder „denk mehr durch“.

**Eine Regel gilt in jeder Tiefe:** Alles, was der Agent von sich aus hinzufügt, ist an eine deiner Anforderungen gebunden und steht im Abschlussbericht gesondert aufgelistet. Eine Funktion, die an nichts gebunden ist, wird gestrichen.

---

## Referenz — wie das Ergebnis aussehen soll

Gibt es Websites, Apps oder Texte, denen das Ergebnis ähneln soll, sag es, wenn der Agent im Briefing danach fragt. Sie landen in `reference.md` und gehen an die Agenten, die das bauen, was du später siehst: Die Oberfläche wird von Anfang an „so wie dort“ gemacht, nicht erst nachträglich angepasst. Der Agent gibt seinen eigenen Geschmack nie als deinen aus — eine Referenz kommt immer nur von dir.

---

## Zwei Dinge, die Shopfloor anders macht

### Deine Aufgabe geht unterwegs nicht verloren

Das übliche Problem beim Bauen „nach Beschreibung“: Du diktierst ein großes Briefing, dann kommen Fragen, eine Spezifikation, Aufgaben, Code — und am Ende fehlt die Hälfte dessen, was du verlangt hast. Nicht, weil sich jemand geweigert hätte, sondern weil es an irgendeinem Schritt nicht mehr erwähnt wurde.

Shopfloors erster Schritt ist, deinen Text in **nummerierte Anforderungen** zu zerlegen und sie wortwörtlich festzuhalten. Ab dann hat jede Anforderung einen Status, und jede Stufe hat eine Prüfung:

- nach der Spezifikation — keine Anforderung bleibt ohne Abschnitt;
- nach der Aufteilung — jede Anforderung hat eine Aufgabe, **und jede Aufgabe hat eine Anforderung** (das fängt Arbeit ab, die niemand bestellt hat);
- am Ende — die **Blindabnahme**: Ein separater Agent bekommt nur deinen Originaltext und das fertige Projekt, nicht die Spezifikation. Er prüft das Ergebnis gegen deine Worte, nicht gegen eine Nacherzählung. Weichen er und der Tracker voneinander ab, siehst du das im Bericht.

**Nur du kannst eine Anforderung fallen lassen.** Der Agent darf vorschlagen, eine zu verschieben — streichen darf er sie nicht. Schweigen gilt nicht als Absage.

### Woran du nicht gedacht hast, wird für dich durchdacht

In einem Briefing beschreibst du, wie alles funktioniert, wenn alles gut geht. Du beschreibst nicht, was auf einem leeren Bildschirm erscheinen soll, was passiert, wenn die Verbindung abbricht, was geschieht, wenn jemand zweimal auf „Senden“ drückt, oder was ein Mensch beim allerersten Start sieht. Das ist kein Versäumnis — auf dieser Ebene beschreibt man eine Aufgabe einfach nicht.

Das Durchdenken ist ein großer Teil von Shopfloors Wert, und wie viel davon passiert, legst du mit der [Tiefe](#tiefe) fest. Bei normaler Tiefe schließt der Agent die Lücken, die das Ergebnis offensichtlich verderben würden; bei maximaler Tiefe schickt er jede Anforderung durch die volle Checkliste. Manches entscheidet er selbst (eine Fehlermeldung, sinnvolle Grenzen); wo die Entscheidung wirklich bei dir liegt, macht er daraus eine Frage.

Bei maximaler Tiefe entfaltet sich eine Anforderung aus dem Briefing zu mehreren ausgearbeiteten Szenarien — so vielen, wie sie wirklich Seiten hat. Das ist der Unterschied zwischen „läuft in der Demo“ und „läuft“.

---

## Der Fortschritt ist immer sichtbar

`.shopfloor/dashboard.html` **öffnet sich von selbst** ganz zu Beginn des Baus — nichts zu suchen oder zu starten. Kann der Agent eine Seite in seinem eigenen Fenster anzeigen (zum Beispiel im Seitenbereich der Claude-App), öffnet sich das Dashboard dort und alles bleibt in einem Fenster; sonst in deinem Browser. In einem schmalen Bereich neben dem Chat wird es dichter: dieselben Blöcke, nur ohne die riesigen Zahlen. Funktioniert offline. Solange der Bau läuft, holt sich die Seite alle zehn Sekunden frische Zahlen — ohne Neuladen, sodass deine Scrollposition und markierter Text erhalten bleiben; der Pfeil ⟳ oben aktualisiert sofort. Daneben sind die Schalter für Design (hell / dunkel) und Sprache (RU / EN); solange du das Design nicht anfasst, folgt das Dashboard deinem System.

**Die Kopfzeile — was passiert, in einem Satz.** Blau: Der Bau läuft — „2 von 6 Tickets fertig, 3 weitere in Arbeit“, welche Tickets geschrieben werden, welche im Review sind und wie lange es bis zum Ende dauert, einschließlich Review und Abnahme. Orange: **Der Bau wartet auf dich** — Briefing-Fragen, dein „ok“ zur Spezifikation im manuellen Modus, eine Entscheidung vor einem unumkehrbaren Schritt; der Browser-Tab zeigt „● Wartet auf dich“, und die Bauuhr steht in der Zwischenzeit still. Grün: fertig — was du jetzt hast und was du tun musst, um es wirklich laufen zu lassen. Unter dem Satz — acht Stufen von der Vorbereitung bis zur Abnahme: bestanden, aktuell, übersprungen.

**Bau-Fortschritt — jeder Zustand hat seine eigene Farbe.** Grün — Aufgabe fertig, orange gestreift — wird geschrieben, türkis — im Review, lila — vom Review zur Nachbesserung zurückgekommen, rot — fehlgeschlagen, gestrichelt — wartet, bis sie dran ist. Unter einem Nachbesserungs- oder Review-Balken steht, warum. Aufgaben sind in Wellen gruppiert: Du siehst, was parallel läuft und worauf die nächste Welle wartet.

**Deine Worte.** Jede Anforderung aus dem Briefing — als dein Zitat, mit dem, was daraus wurde: erledigt, in Arbeit, braucht deine Daten, verschoben, von dir gestrichen. Bei Verschobenem und Platzhaltern steht der Grund. Das ist Shopfloors wichtigstes Versprechen — nichts verschwindet stillschweigend — und hier kannst du es mit eigenen Augen prüfen.


| Block | Was er zeigt |
|---|---|
| **Anforderungen** | Wie viele deiner Anforderungen abgeschlossen sind. Aufgaben können zu 100 % fertig sein, während das Briefing bei 70 % steht |
| **Prüfungen G1–G4** | Das Briefing ist vollständig gelesen · die Spezifikation hat nichts verloren · jede Anforderung steckt in einer Aufgabe · Blindabnahme. Eine Prüfung bekommt ihr Häkchen, wenn sie besteht |
| **Feed** | Die letzten Ereignisse in Worten: Aufgabe fertig, ins Review geschickt, zur Nachbesserung zurück, der Plan geht auf. Die beste Antwort auf „lebt es noch?“ |
| **Von dir benötigt** | Schlüssel für `.env`, Platzhalter, die für deine Daten stehen, für dich getroffene Entscheidungen |
| **Tests und Zeit** | Wie viele Tests grün sind; Arbeitszeit ohne Leerlauf und ohne das Warten auf deine Antwort |
| **Im Bericht** | Blindabnahme und ihre Abweichungen, offene Fragen, Review-Anmerkungen mit ihrer Stelle im Code |

Auch wenn das Projekt klein ist und als einzelne Aufgabe gebaut wird, füllt sich das Dashboard genauso: Stufen, Anforderungen, Tests, Commit und Platzhalter. Reißt die Sitzung ab, tippe `/shopfloor` ohne weitere Worte — der Agent stellt den Zustand aus den Dateien wieder her und macht dort weiter, wo er aufgehört hat.

---

## Das Projekt erinnert sich selbst

Der übliche Ärger in der zweiten Sitzung: Der Agent öffnet ein fertiges Projekt und braucht eine halbe Stunde, um herauszufinden, was hier überhaupt gebaut wurde — auf dein Geld. Shopfloor behebt das mit einer Projektbeschreibung im Wurzelverzeichnis — `AGENTS.md`.

Die Datei entsteht **sofort**, noch vor der ersten Codezeile: der Name, die Startbefehle. Danach kommt nur hinein, was unterwegs wirklich herausgefunden wurde — der echte Prüfbefehl, Stolperfallen, in die schon jemand getreten ist, eine neue Umgebungsvariable. Ganz am Ende liest ein separater Agent den **fertigen Code** (nicht die Spezifikation — sonst würde die Beschreibung von Plänen erzählen) und schreibt Wegweiser: wie man es startet, wo was liegt, wo es wehtut. Bei einem großen Projekt wandert die Architektur nach `docs/architecture.md` und Entscheidungen samt Gründen nach `docs/adr/`.

| | |
|---|---|
| Welche Datei | `AGENTS.md` — gelesen von Claude Code, Codex, Cursor und anderen Agenten. Daneben liegt eine `CLAUDE.md` mit der einen Zeile `@AGENTS.md`: Ohne sie überspringt Claude Code `AGENTS.md`, wenn irgendwo weiter oben im Ordnerbaum eine andere `CLAUDE.md` liegt |
| Du hast schon eine eigene `CLAUDE.md` oder `AGENTS.md` | Shopfloor **fasst sie nicht an**. Am Ende schlägt er vor, was ergänzt werden könnte — neue Befehle, Variablen, Stolperfallen — und fragt, ob er es anwenden soll. Im vollautomatischen Modus bleibt der Vorschlag einfach als Datei liegen |
| Umfang | Proportional zum Projekt und kurz: Jede Zeile dieser Datei wird in jeder künftigen Sitzung gelesen |
| Dein Text | Alles, was du geschrieben hast, ist unantastbar. Shopfloor schreibt nur innerhalb seiner eigenen Markierungen |

---

## So funktioniert es

Das Hauptprinzip: **Die Reihenfolge ist das Produkt**. Code wird in der vorletzten Phase geschrieben; alles davor klärt, was genau gebaut werden soll, alles danach beweist, dass genau das gebaut wurde.

| Phase | Was passiert |
|---|---|
| **Vorabprüfung** | Einrichtung des Projektordners, `.gitignore`, Instrumente — das Dashboard öffnet sich sofort |
| **Anforderungen** | Dein Text → nummerierte Anforderungen, wortwörtlich |
| **Briefing** | Fragen in Runden, nur bei echten Verzweigungen; zuerst die, ohne die das Projekt nicht gebaut werden kann: Zahlungen, Hosting, Zugänge |
| **Spezifikation** | Anforderungen entfalten sich zu ausgearbeiteten Szenarien |
| **Plan** | Die Spezifikation wird in Aufgaben zerlegt — oder nicht, wenn die Arbeit klein ist — und in Wellen angeordnet: was gleichzeitig gebaut werden kann und was nur der Reihe nach |
| **Entwicklung** | Eine Aufgabe = ein eigener Agent mit sauberem Gedächtnis, ein Commit; unabhängige Aufgaben laufen parallel |
| **Code-Review** | Am Ende, immer — der gesamte Bau: Übereinstimmung mit Briefing und Spezifikation, Codequalität, Sicherheit. Früher und einzeln — nur die erste Aufgabe, auf der die übrigen aufbauen, und Aufgaben zu Anmeldung, Schlüsseln, Geld und Löschen von Daten; diese Prüfung läuft nebenher und hält den Bau nie auf |
| **Abnahme** | Ein separater Agent installiert das Projekt von Grund auf in einer sauberen Kopie, startet es und prüft das Ergebnis gegen deine ursprüngliche Aufgabe; die Projektbeschreibung für die Zukunft; der Bericht |

### Zur Aufteilung in Aufgaben

Jede Aufgabe ist ein eigener Agent, der sich von null in das Projekt einarbeiten muss: Verträge lesen, Code studieren, den Stack klären. Das ist teuer. Deshalb teilt Shopfloor nach Codeumfang auf, nicht nach „je kleiner, desto sicherer“: Ein Agent schreibt etwa 3.000 Zeilen, Tests eingeschlossen.

| Umfang | Wie viele Aufgaben |
|---|---|
| Bis ca. 3.000 Zeilen — eine Landingpage, ein Formular, ein Skript, eine Änderungsliste für ein bestehendes Projekt | **eine.** Ein Agent baut alles in einem Durchgang, wie in einem normalen Dialog |
| ca. 3.000–6.000 | 2 |
| ca. 6.000–18.000 | 3–6, eine pro ca. 3.000 Zeilen |
| ca. 18.000–36.000 | 7–12 |

Mehr als 12 sind nicht erlaubt: Die Arbeit wird auf zwei Läufe verteilt. Feinteilige Aufteilung kauft keine Zuverlässigkeit, sie kauft Kosten.

Auch am anderen Ende gibt es eine Grenze. Bei jedem Schritt liest ein Agent seinen gesamten Kontext neu aus dem Cache, eine Aufgabe wird pro Schritt also teurer, je länger sie läuft. Etwa 3.000 Zeilen entsprechen grob 300–400.000 Token Kontext: Darüber ist ein frischer Agent günstiger als ein langer.

### Zur Entwicklung

| Was Shopfloor tut | Warum |
|---|---|
| Jede Aufgabe erledigt ein eigener Agent | Er verheddert sich nicht im angesammelten Kontext und zerstört nicht, was funktionierte |
| Gibt dem nächsten Agenten die Verträge früherer Aufgaben mit | Sonst erfindet Aufgabe sechs neu, was Aufgabe drei gebaut hat |
| Unabhängige Aufgaben laufen parallel, mehrere Agenten gleichzeitig | Auf Unabhängiges der Reihe nach zu warten, sind verschenkte Stunden |
| Ein Commit pro Aufgabe | Deine Rücksetzpunkte |
| Aufgaben mit gemeinsamen Dateien laufen nacheinander | Sonst überschreiben sich zwei Agenten gegenseitig |
| Nach jeder Aufgabe eine vollständige Prüfung — Tests, Typen, Linter | Eine Regression kostet eine Minute, nicht einen Abend |
| Routineaufgaben gehen an ein günstigeres Modell, das Fundament und Riskantes an ein starkes | Du zahlst das starke Modell dort, wo es einen Unterschied macht |
| Review am Ende; eigenständig nur das Fundament und eine enge Liste von Risiken — parallel, ohne den Bau zu stoppen, und höchstens eine Nachprüfung | Das Review fraß früher bis zur Hälfte der Kosten, und eine Prüfung nach jeder Aufgabe hielt den Bau 15–40 Minuten auf; die Fehler, die man früher abfangen sollte, stecken im Fundament und im Code für Anmeldung, Schlüssel, Geld und Löschen |
| Korrekturen nach dem Review macht derselbe Agent, der den Code geschrieben hat | Er weiß noch, warum der Code so ist; ein anderer behebt das Symptom und zerstört die Ursache |
| Die Hauptunterhaltung schreibt überhaupt keinen Code — sie verteilt und prüft nur | Ihr Kontext ist ein einziger für den ganzen Lauf und wird nie erneuert: Jeder bei Aufgabe zwei gelesene Diff stört bei Aufgabe acht |
| Eine gescheiterte Aufgabe — ein Wiederholungsversuch, dann ein Versuch auf anderem Weg | Scheitert auch der, hält der Agent an und erklärt es in einfachen Worten |
| Ein Plan, der vom Code abgewichen ist, wird laut korrigiert | Zeigt sich unterwegs, dass der Plan nicht trägt, korrigiert der Agent den Plan und sagt es dir in einer Zeile — statt still etwas anderes zu bauen |

### Sparsamer arbeiten

- **Modell der Hauptsitzung.** Für normale Arbeit starte `/shopfloor` einfach mit Sonnet. Opus lohnt sich nur bei einer komplexen oder unscharfen Idee, und dann in drei Schritten: (1) starte `/shopfloor` mit Opus und lass Briefing, Spezifikation und Plan durchlaufen; (2) wenn der Plan steht, öffne einen **neuen Chat im selben Ordner** mit Sonnet (Desktop-App: Modellauswahl; CLI: `claude --model sonnet` oder `/model sonnet` vor der Eingabe); (3) tippe dort `/shopfloor` — der Lauf setzt anhand der Dateien in `.shopfloor/` beim Bau fort, und der neue Chat beginnt mit kleinem Kontext. Lass den alten Chat ungenutzt. Shopfloor schlägt das am Ende der Planphase selbst vor. In einem strikten Claude-Code-Lauf ist der neue Chat **Pflicht**, auch mit Sonnet: Die Bau-Agenten, die Shopfloor am Ende des Plans registriert, sieht Claude Code erst in einer neuen Sitzung, deshalb hält der Plan-Chat dort an. Die Hauptunterhaltung lebt den ganzen Lauf und liest bei jedem Schritt ihren wachsenden Kontext neu, deshalb ist sie der größte Kostenfaktor. In einem kleinen gemessenen Lauf (3 Tickets, Claude-Desktop-App, OpenTelemetry-Schätzung) lag die Hauptsitzung auf Opus bei etwa 1,40 USD und alle drei Subagenten zusammen bei etwa 0,054 USD, rund 96 % der Schätzung; ein zweiter Lauf (2 Tickets, Terminal-CLI, Opus) kam auf etwa 1,20 USD. Das sind `cost.usage`-Schätzungen, keine Abo-Abbuchungen, aus zwei kleinen Läufen; bei größeren Projekten verschiebt sich der Anteil zu den Subagenten. Ein A/B-Vergleich desselben 3-Ticket-Laufs mit der Hauptsitzung auf **Sonnet** kam auf etwa 0,68 USD statt etwa 1,45 USD auf Opus — rund 53 % weniger. Details: [measuring-cost.md](docs/shopfloor/measuring-cost.md).
- **Budget.** `python3 .shopfloor/ap.py budget --tokens N` verhindert den Start neuer Tickets, sobald die bekannten Eingabe- und Ausgabe-Tokens N erreichen.
- **Messen.** `python3 skills/shopfloor/tools/measure-run.py <Projektordner>` liest die Claude-Code-Logs; auch das Dashboard zeigt den Token-Verbrauch.
- **Aufgaben groß lassen.** Verlange kein Review nach jeder Aufgabe und vermeide parallele Läufe in einem gemeinsamen Baum: Sie kosten mehr, als sie sparen.
- Das Modell-Routing gilt nur für Subagenten, nicht für das Modell, das du für die Hauptsitzung gewählt hast.

Woher die Route kommt — für Anthropic, eine Zone aus einer Datei und ein Ticket ohne Umfangsschätzung (Umfang bis 900; `docs` = reine Dokumentzone, `sensitive` = z. B. `src/auth/`). Klasse und Risiko des Planers entscheiden; die sechs Gewichte sind nur eine manuelle Schätzung für `route --scores`.

| Zone | Klasse | Risiko | Profil | Modell | Aufwand |
|---|---|---|---|---|---|
| code | mechanisch | normal | cheap_code | haiku | high |
| code | mechanisch | hoch | strong | sonnet | high |
| code | normal | normal | balanced | sonnet | medium |
| code | normal | hoch | strong | sonnet | high |
| code | komplex | normal | strong | sonnet | high |
| code | komplex | hoch | critical | sonnet | xhigh |
| sensitive | mechanisch | beliebig | strong | sonnet | high |
| sensitive | normal | beliebig | strong | sonnet | high |
| sensitive | komplex | beliebig | critical | sonnet | xhigh |
| docs | mechanisch | normal | cheap_code | haiku | high |
| docs | mechanisch | hoch | strong | sonnet | high |
| docs | normal | normal | cheap_read | haiku | low |
| docs | normal | hoch | strong | sonnet | high |
| docs | komplex | normal | strong | sonnet | high |
| docs | komplex | hoch | critical | sonnet | xhigh |

---

---

## Wann es passt und wann nicht

**Eine gute Wahl, wenn:**

- du beschreibst, was du brauchst, und ein fertiges Ergebnis erwartest;
- du kein Programmierer bist und keine Spezifikationen und keinen Code lesen wirst;
- „bau es einfach“, „bau es von Anfang bis Ende“, „stell keine unnötigen Fragen“;
- du Spezifikation und Aufgabenliste freigeben, dich aber nicht um den Prozess kümmern willst — das ist der manuelle Modus.

**Nicht geeignet, wenn:**

| Situation | Was du stattdessen tun kannst |
|---|---|
| Du willst gemeinsam Code schreiben, Zeile für Zeile | Arbeite direkt mit dem Agenten |
| Die Aufgabe ist eine Änderung in einer Datei | Bitte einfach darum |
| Die Idee ist größer als ein Projekt und das Endziel ist unklar | Kläre zuerst das Ziel |

---

## Schlüssel, Passwörter und Zugänge

Shopfloor **fragt nie nach Schlüsseln, Tokens oder Passwörtern** — nur danach, welchen Dienst du nutzen willst und ob du dort ein Konto hast.

- die Frage lautet „nehmen wir Zahlungen über Stripe oder PayPal?“, nicht „schick mir den Schlüssel“;
- der Code bekommt einen Variablennamen — `STRIPE_SECRET_KEY`, und den Wert trägst du selbst in `.env` ein;
- `.env` kommt sofort in `.gitignore`;
- der Bericht listet die noch auszufüllenden Variablen auf, mit Namen und ohne Werte.

Schickst du doch einen Schlüssel in den Chat, landet er in **keiner Datei**: Bevor irgendetwas geschrieben wird, läuft dein gesamter Text durch einen Filter, der Schlüssel von Stripe, GitHub, AWS, Google und Slack, Telegram-Tokens, JWTs und Verbindungszeichenfolgen erkennt. In die Datei kommt `[REDACTED:STRIPE_SECRET_KEY]` statt des Werts, und du bekommst eine Warnung — ein Schlüssel, der in einem Chat war, sollte widerrufen und neu ausgestellt werden.

---

## Was Shopfloor nie tut

- schreibt Code, bevor es eine Spezifikation gibt;
- streicht deine Anforderungen — das kannst nur du;
- erfindet Fakten über dich: Preise, Texte und Adressen bleiben sichtbare Platzhalter, keine glaubhaften Lügen;
- bittet dich, Aufgaben, ihre Größe oder den Code zu prüfen;
- führt zwei Aufgaben im Gedächtnis eines Agenten aus;
- hebt sich Zahlungen, Zugänge und Hosting für den Schluss auf;
- fragt nach deinen Schlüsseln und Passwörtern oder speichert sie;
- installiert oder lädt nichts ohne dein Wissen.

---

## Aktualisieren und entfernen

**Nur `update` aktualisiert.** Installiere den Skill nicht mit dem Befehl aus „Installation“ neu — der ist für die erste Installation; fürs Aktualisieren gibt es einen eigenen Befehl:

```bash
npx skills update shopfloor -g
```

Das Flag `-g` gilt für eine globale Installation. Bei einer Projektinstallation führe den Befehl ohne Flag im Ordner dieses Projekts aus.

Wenn du lieber kein Terminal öffnen willst, füge das deinem Agenten ein:

```
Aktualisiere den Skill Shopfloor auf die neueste Version. Führe im Terminal aus:

npx skills update shopfloor -g

Wenn dort steht, dass alles aktuell ist, die Version aber trotzdem alt bleibt, installiere neu:
npx skills remove shopfloor -g -y && npx skills add mrAibo/Shopfloor --skill shopfloor -g -y -a <setz dich selbst ein: claude-code, cursor, codex>

Wenn du fertig bist, sag mir in einer Zeile, was aktualisiert wurde, und erinnere mich daran, die Sitzung neu zu starten.
```

Anzeigen, was installiert ist, und entfernen:

```bash
npx skills list
```

```bash
npx skills remove shopfloor -g
```

**Wenn der Skill sich wie eine alte Version verhält.** `update` vergleicht die Version der Quelle, nicht die Dateien auf der Festplatte: Wurde die lokale Kopie bearbeitet oder ist sie beschädigt, meldet er „alles aktuell“ und tut nichts. Abhilfe schafft eine Neuinstallation:

```bash
npx skills remove shopfloor -g -y && npx skills add mrAibo/Shopfloor --skill shopfloor -g -y -a claude-code
```

Damit der Agent die neue Version sieht, **starte die Sitzung neu** — Skills werden beim Start geladen.

### Woran du erkennst, dass eine neue Version erschienen ist

Zu Beginn jedes Baus vergleicht Shopfloor seine Version mit diesem Repository und teilt dir, falls eine neue erschienen ist, in einer Zeile mit, mit welchem Befehl du aktualisierst. Was sich geändert hat, steht in [CHANGELOG.md](CHANGELOG.md). Mitten im Bau aktualisiert sich der Skill nie.

Die Prüfung ist eine einzige Anfrage an GitHub pro Bau und sendet überhaupt keine Daten; ohne Internet bleibt sie stumm. Zum Abschalten: die Umgebungsvariable `SHOPFLOOR_NO_UPDATE_CHECK=1`.

---

## Was im Repository liegt

```
skills/shopfloor/
├── SKILL.md                    ← Orchestrator: Reihenfolge der Phasen, Gates, Regeln, die nie gebrochen werden
├── phases/                    ← Phasenregeln, jeweils eine gelesen, wenn die Phase beginnt
│   ├── 0-modes.md              Modi und Tiefe, die Eröffnungsnachricht
│   ├── 0-preflight.md          Einrichtung des Repositorys
│   ├── 0-resume.md             Fortsetzen eines unterbrochenen Baus
│   ├── 0-instruments.md        Dashboard: Start und ein Befehl pro Ereignis
│   ├── 0-memory.md             Auswahl der Projektgedächtnis-Datei
│   ├── 1-manifest.md           Briefing → Anforderungen, Filter für Geheimnisse
│   ├── 2-briefing.md           Fragen in Runden, Referenz
│   ├── 2-adversarial.md        wo die Idee scheitern könnte — im Interview-Modus und bei maximaler Tiefe
│   ├── 3-spec.md               die Spezifikation und wie tief sie ausgearbeitet wird
│   ├── 4-plan.md               Aufteilung in Aufgaben nach Umfang, Wellen, wer Review bekommt und welches Modell
│   ├── 4-plan-strict.md        strikter Claude-Code-Lauf: Agenten registrieren, neuer Chat — nur in diesem Modus
│   ├── 4-plan-opus.md          Opus-Angebot — nur wenn `opus propose` Kandidaten nennt
│   ├── 5-subagents.md          Ausführungs-Agenten und die Verträge zwischen ihnen
│   ├── 5-strict.md            strikte Routenwahl, isolierte Aufgaben, Controller — nur in diesen Modi
│   ├── 5-sequential-host.md    Rückfall `--sequential-host` — nur dort
│   ├── 5-repair.md             Nachbesserung und Fehlschlag — nur, wenn eine Aufgabe nicht sauber zurückkam
│   ├── 6-review.md             gezieltes Review und das Review des gesamten Baus
│   ├── 8-final.md              Blindabnahme und der Bericht
│   ├── 9-memory.md             die Projektbeschreibung und Entscheidungen
│   ├── rationalizations.md     Ausreden und Warnzeichen — eine Prüfung, keine Anweisung
│   └── dashboard-template.html das fertige Dashboard mit eingebautem Logo
├── prompts/                   ← Material für Subagenten, nicht für den Orchestrator
│   ├── executor.md             wie man Code und Tests schreibt, was zurückzugeben ist
│   └── review.md               woran der Reviewer urteilt: drei Achsen und Sicherheit
└── tools/
    └── ap.py                   Buchführung des Baus: Zustand, Dashboard, Server — ein Befehl pro Ereignis

ide/                             ← Shopfloor Studio: Bau im Fenster (`serve.py`) oder in der Konsole (`run.py`)
docs/shopfloor/design.md         ← warum es so gebaut ist, mit Messungen
tools/measure-run.py             ← Messung eines echten Laufs anhand der Claude-Code-Logs
CHANGELOG.md                     ← was neu ist, nach Version
```

Der Agent liest die Dateien in `phases/` einzeln und erst, wenn die passende Phase beginnt — sein Gedächtnis enthält also immer genau das, was gerade gebraucht wird. Alles, was nur in seltenen Fällen nötig ist — Nachbesserung, Fortsetzen, Belastungstest der Idee — liegt in eigenen Dateien und wird erst geöffnet, wenn dieser Fall eintritt. Die Gründe hinter den Entscheidungen stehen in `docs/`, nicht in den Anweisungen: Der Agent braucht sie nicht, und sie würden bei jedem Schritt Kosten verursachen.

Alles ist schlichtes Markdown. Du kannst es öffnen und lesen: [skills/shopfloor/SKILL.md](skills/shopfloor/SKILL.md).

Die Testsuite hat <!-- tests:count -->2310<!-- /tests:count --> `unittest`-Tests (`python3 -m unittest discover -s tests`); die Zahl trägt `skills/shopfloor/tools/test_count.py --write` ein.

---

## Lizenz

Inspiriert vom [ursprünglichen Shopfloor-Projekt](https://github.com/nick-vels/skills); dieser Fork wird unabhängig entwickelt. Der ursprüngliche Copyright-Hinweis bleibt, wie es die Bedingungen verlangen, in der [MIT-Lizenz](LICENSE) erhalten.
