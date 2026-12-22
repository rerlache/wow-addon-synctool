# RH WoW Forever Sync Tool

Automatisches Synchronisierungstool für World of Warcraft AddOns zwischen Ihrem PC und dem RH WoW Forever Web-Portal.

**Sprachen:** 🇩🇪 Deutsch | 🇬🇧 English

---

## 🚀 Installation

1. **Zip-Datei entpacken**
   - Entpacke `RHWoWSync.zip` in einen beliebigen Ordner deiner Wahl
   - Z.B.: `C:\Programme\RHWoWSync\`

2. **Tool starten**
   - Doppelklick auf `RHWoWSync.exe`
   - Das Tool startet im Systray (oben rechts in der Taskleiste)

3. **Setup durchführen (beim ersten Start)**
   - **Sprache auswählen**: Deutsch oder English
   - **World of Warcraft Ordner angeben**: Navigiere zum Hauptordner von WoW
     - Üblicherweise: `C:\Program Files (x86)\World of Warcraft\`
   - **AddOns auswählen**: Wähle die AddOns aus, die du synchronisieren möchtest
     - 🔵 **SagaLog**: Bidirektionale Sync (Daten werden in beide Richtungen übertragen)
     - 🟡 **XP & Gold Tracker**: Einseitige Upload-Sync (nur Gerät → Server)
   - **Mit Web-Portal verbinden**: Folge den Anweisungen zur Pairing-Authentifizierung
   - **Speichern und Starten**: Deine AddOns werden nun automatisch synchronisiert

---

## 📖 Verwendung

### Auto-Sync im Hintergrund
Das Tool läuft im Systray und synchronisiert deine AddOn-Daten automatisch im Hintergrund, wenn:
- Du WoW beendest
- Der Scheduler eine Synchronisierung plant (Standard: alle 30 Minuten)
- Du die Sync manuell über das Menü triggern möchtest

### Systray-Menü
Rechtsklick auf das Symbol im Systray (Taskleiste oben rechts):
- **📊 Status**: Aktuelle Sync-Status aller konfigurierten AddOns
- **⚙️ Einstellungen**: Sprache, WoW-Pfad, und AddOns ändern
- **🔄 Jetzt synchronisieren**: Manuelle Synchronisierung starten
- **❌ Beenden**: Tool beenden

### Fehlerbehandlung
Wenn Fehler auftreten:
- Prüfe, ob WoW korrekt konfiguriert ist
- Stelle sicher, dass die AddOns in WoW aktiv sind
- Prüfe deine Internetverbindung zum Web-Portal
- Starte das Tool neu

---

## 🛠️ Unterstützte AddOns

### SagaLog (Saga Log) ✅
- **Typ**: Bidirektionale Synchronisierung
- **Speicher**: Account-weit (`SavedVariables`)
- **Was wird synchronisiert**: Saga-Einträge, Auktionen-Daten, Status
- **Info**: Daten werden vom Server heruntergeladen und lokal gespeichert

### XP & Gold Tracker ✅
- **Typ**: Einseitige Upload-Sync
- **Speicher**: Pro Charakter (`SavedVariablesPerCharacter`)
- **Was wird synchronisiert**: XP-Daten, Gold-Daten, Zonen-Statistiken
- **Info**: Daten werden nur zum Server hochgeladen (kein Download)

---

## ⚙️ Systemanforderungen

- **Windows 10 oder höher** (64-bit)
- **Internet-Verbindung** (für Synchronisierung erforderlich)
- **World of Warcraft** installiert
- **Mindestens 50MB freier Speicherplatz** für das Tool + Daten

---

## 📋 Häufig gestellte Fragen

**F: Werden meine Daten mit dem Server synchronisiert?**  
A: Ja, aber nur die AddOns, die du im Setup ausgewählt hast. Du kontrollierst, welche Daten synchronisiert werden.

**F: Kann ich die Synchronisierung jederzeit pausieren?**  
A: Ja, öffne die Einstellungen und deaktiviere die AddOns, die nicht mehr synchronisiert werden sollen.

**F: Was passiert, wenn WoW läuft?**  
A: Das Tool versucht nicht zu synchronisieren, während WoW aktiv ist. Es wartet, bis du WoW beendest.

**F: Kann ich die Synchronisierung auf mehreren PCs nutzen?**  
A: Ja, aber jeder PC braucht seine eigene Authentifizierung. Pairing-Codes sind einmalig pro Gerät.

**F: Wo werden meine Daten lokal gespeichert?**  
A: Im Konfigurationsordner des Tools, normalerweise unter `%APPDATA%\RHWoWSync\`

**F: Ist das Tool kostenlos?**  
A: Ja, das Tool ist kostenlos. Die Nutzung des Web-Portals folgt den Bedingungen auf der Website.

---

## 🐛 Problembehebung

### "World of Warcraft Ordner nicht gefunden"
- Überprüfe, dass du den Hauptordner von WoW angegeben hast (z.B. `C:\Program Files (x86)\World of Warcraft\`)
- Der Ordner sollte `_retail_`, `_classic_`, `Interface/AddOns/` etc. enthalten

### "AddOn nicht aktiv im Web-Portal"
- Manche AddOns müssen zuerst im Web-Portal aktiviert werden
- Melde dich im RH WoW Forever Web-Portal an und aktiviere die gewünschten AddOns
- Starte dann das Sync-Tool neu

### "Synchronisierung schlägt fehl"
- Überprüfe deine Internetverbindung
- Prüfe, ob die AddOns in WoW aktiv sind (in der AddOns-Liste im Spiel)
- Starte das Tool neu und versuche es erneut

### "Tool läuft nicht / Fehler beim Start"
- Vergewissere dich, dass noch keine andere Instanz läuft
- Starte das Tool mit Administratorrechten
- Versuche, einen Vollständigen Neustart des PCs durchzuführen

---

## 🔐 Sicherheit & Datenschutz

- **Authentifizierung**: Token-basiertes Pairing-System
- **Lokale Speicherung**: Tokens werden mit Windows DPAPI verschlüsselt
- **Keine Passwörter**: Das Tool speichert keine WoW-Passwörter
- **HTTPS**: Alle Kommunikation mit dem Server ist verschlüsselt

**Datenschutz-Info**: Bitte lies die Datenschutzerklärung auf der RH WoW Forever Website für Details über die Datenverarbeitung.

---

## 📞 Support & Feedback

Hast du Probleme oder Verbesserungsvorschläge?
- 🌐 Web: [RH WoW Forever Website](https://your-website.de)
- 📧 E-Mail: support@your-website.de
- 🐛 Issues: Melde Bugs über das Web-Portal

---

## 📄 Lizenz

Dieses Tool wird unter den Bedingungen der RH WoW Forever-Plattform bereitgestellt.

---

**Version**: siehe GitHub Release

**Zuletzt aktualisiert**: 2026-12-21

✨ Viel Spaß mit dem RH WoW Forever Sync Tool!
