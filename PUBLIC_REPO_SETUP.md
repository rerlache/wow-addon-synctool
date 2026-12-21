# Setting Repository to Read-Only (No Collaboration)

Diese Anleitung zeigt, wie du dein GitHub-Repository auf "Read-Only" einstellen kannst, damit niemand außer dir etwas ändern kann.

## GitHub Settings konfigurieren

### Schritt 1: Issues deaktivieren
1. Gehe zu **Settings** → **Features**
2. Deaktiviere das Häkchen bei **Issues**
   - ✅ Leute können still das Repo forken
   - ❌ Niemand kann Issues erstellen

### Schritt 2: Discussions deaktivieren
1. Gehe zu **Settings** → **Features**
2. Deaktiviere das Häkchen bei **Discussions**
   - ✅ Leute können Code lesen
   - ❌ Niemand kann Discussions starten

### Schritt 3: Pull Requests deaktivieren
1. Gehe zu **Settings** → **Features**
2. Deaktiviere das Häkchen bei **Pull Requests**
   - ✅ Leute können forken und eigene PRs in ihrem Fork machen
   - ❌ Niemand kann PRs hier einreichen

### Schritt 4: Branch Protection (Optional)
1. Gehe zu **Settings** → **Branches**
2. Klick auf **Add rule**
3. Pattern: `main`
4. Setze Häkchen bei:
   - **Require pull request reviews before merging** (irrelevant da PRs disabled, aber sicherheitshalber)
   - **Require status checks to pass before merging**
   - **Include administrators** - auch du brauchst dann Reviews (optional)

### Schritt 5: Repository machen öffentlich
1. Gehe zu **Settings** → **Danger zone**
2. Klick auf **Change visibility**
3. Wähle **Public**
4. Bestätige dein Passwort

---

## Was passiert nach dieser Konfiguration?

| Aktion | Erlaubt? |
|--------|----------|
| **Repository sehen** | ✅ Ja - jeder kann Code lesen |
| **Repository forken** | ✅ Ja - jeder kann eigene Version machen |
| **Issues erstellen** | ❌ Nein |
| **Discussions starten** | ❌ Nein |
| **Pull Requests einreichen** | ❌ Nein |
| **Als Collaborator hinzufügen** | ✅ Nur wenn du jemanden manuell hinzufügst |
| **Du selbst kannst Änderungen machen** | ✅ Ja - volle Kontrolle |

---

## Zusätzliche Sicherheit (Optional)

### Branch Protection für `main`
1. **Settings** → **Branches** → **Add rule**
2. **Branch name pattern**: `main`
3. Setze diese Häkchen:
   - ✅ Require status checks to pass
   - ✅ Dismiss stale pull request approvals when new commits
   - ✅ Include administrators

Das verhindert, dass auch du selbst versehentlich ohne Checks in `main` pushen kannst (erzwingt lokale Validierung).

---

## GitHub-Collaborators verwalten

### Zur Sicherheit überprüfen:
1. Gehe zu **Settings** → **Collaborators and teams**
2. Überprüfe die Liste
3. Entferne unerwünschte Collaborators mit dem **X**-Button

### Tipps:
- Wenn du ein persönliches Projekt brauchst: **Niemand** sollte als Collaborator eingetragen sein
- Nur Bots (wie Dependabot) können helpful sein, aber auch optional

---

## Nach dem Setup

✅ **Dein Repository ist jetzt:**
- Public (jeder kann es sehen)
- Read-Only (nur du kannst Änderungen machen)
- No Issues/Discussions (saubere Kommunikation)
- No PRs (niemand kann Code ändern wollen)

Leute können:
- 👀 Code lesen und verstehen
- 🍴 Forken und eigene Version machen
- 📚 Docs und README lesen
- 🔗 Als Referenz nutzen

Leute können NICHT:
- 📝 Issues/Bugs einreichen
- 💬 Discussions starten
- 🔀 Pull Requests einreichen
- ✏️ Direkt Code ändern

---

**Viel Spaß mit deinem öffentlichen persönlichen Projekt!** 🎉
