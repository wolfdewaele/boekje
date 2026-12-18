# Boekje

A simple helper for **KBC reimbursements**.

You download your spending from the bank. Boekje turns that into a list. You tick what should be paid back. Then you open a spreadsheet and send that.

You do **not** need to know anything about coding, GitHub, or the terminal.

**Family website:** Boekje can also run as one website for the whole family (children send, parents approve and pay). Set-up: [WEBSITE.md](WEBSITE.md).

---

## Nederlands

**Wat het doet:** je haalt je uitgaven bij KBC op, vinkt aan wat terugbetaald mag worden, en opent een Excel-bestand om door te sturen.

### 1. Map op je computer

Heb je de map al (USB, mail, WhatsApp)? Ga naar stap 2.

Anders:

1. Open deze pagina: [https://github.com/wolfdewaele/boekje](https://github.com/wolfdewaele/boekje)
2. Klik op de groene knop **Code**
3. Klik op **Download ZIP**
4. Open het zip-bestand (meestal in *Downloads*)
5. Sleep de map eruit. Die heet vaak `boekje-main`

Je hebt **geen** GitHub-account nodig.

### 2. Python installeren (één keer in je leven)

Boekje heeft Python nodig. Dat is een gratis programma. Je moet het niet leren.

**Windows**

1. Open [https://www.python.org/downloads/](https://www.python.org/downloads/)
2. Klik op de grote gele downloadknop
3. Open het installatiebestand
4. **Heel belangrijk:** vink **Add python.exe to PATH** aan
5. Klik op **Install Now**, daarna op **Close**

**Mac** — open dezelfde site en installeer Python als het startbestand klaagt dat Python ontbreekt.

**Linux** — Python zit er vaak al op. Zo niet: zoek in je softwarewinkel naar “Python 3”.

### 3. Starten

| Computer | Wat je doet |
|---|---|
| Windows | Dubbelklik op **Start.bat**. Als Windows waarschuwt: *More info* → *Run anyway* |
| Mac | Dubbelklik op **Start.command**. Als Mac het blokkeert: rechtsklik → *Open* |
| Linux | Rechtsklik **start.sh** → *Uitvoeren als programma* (of *Run as a program*) |

Er blijft een zwart of wit venster open. **Laat dat open staan.** Je browser opent vanzelf. Gebeurt dat niet, typ in de adresbalk: `http://127.0.0.1:5057`

De **eerste keer** kan het een minuut duren en heb je internet nodig.

### 4. Gebruiken

1. In KBC: exporteer **Alle uitgaven** als **CSV** (niet PDF) voor de periode die je wilt
2. Sleep dat bestand naar het vak, of klik om het te kiezen, en klik op **Build report**
3. Boekje vult zelf in wat het al kent: winkels van vorige keer, vaste maandelijkse betalingen (gym, gsm, verzekering) en je opgeslagen regels. Met een Claude-sleutel zoekt Claude ook op **welk bedrijf** je betaalde en **wat je waarschijnlijk kocht**
4. Kijk de rijen bij **To check** na. Klopt alles? Klik **Accept all suggestions**. Pas alleen aan wat fout is (Enter springt naar de volgende rij). Alleen een deel terugbetaald? Klik op **⑂** (split)
5. Klik op **Send to parents** (zie [PARENTS.md](PARENTS.md)) of **Open spreadsheet**
6. Boekje onthoudt je keuzes: volgende maand is het nog minder werk

Klaar? Sluit het zwarte/witte venster.

Je naam, kleuren, Claude-sleutel en onthouden winkels blijven **op deze computer**. Alles staat onder **Settings**.

### Privacy

Je bankbestand blijft op **jouw** computer. Zet het niet op GitHub, en stuur het CSV-bestand niet zomaar naar vreemden.

---

## English

### 1. Get the folder onto your computer

If someone already gave you the folder, skip to step 2.

Otherwise:

1. Open this page: [https://github.com/wolfdewaele/boekje](https://github.com/wolfdewaele/boekje)
2. Click the green **Code** button
3. Click **Download ZIP**
4. Open the zip file (usually in *Downloads*)
5. Unzip it. The folder is often called `boekje-main`

You do **not** need a GitHub account.

### 2. Install Python (once, ever)

Boekje needs a free program called Python. You do not need to learn it.

**Windows**

1. Open [https://www.python.org/downloads/](https://www.python.org/downloads/)
2. Click the big yellow Download button
3. Run the installer
4. **Very important:** tick **Add python.exe to PATH**
5. Click **Install Now**, then **Close**

**Mac** — use the same website if the start file says Python is missing.

**Linux** — Python is often already there. If not, search your software store for “Python 3”.

### 3. Start Boekje

| Computer | What to do |
|---|---|
| Windows | Double-click **Start.bat**. If Windows warns you: *More info* → *Run anyway* |
| Mac | Double-click **Start.command**. If Mac blocks it: right-click → *Open* |
| Linux | Right-click **start.sh** → *Run as a program* |

A black or white window stays open. **Leave it open.** Your browser should open by itself. If it does not, type this in the address bar: `http://127.0.0.1:5057`

The **first time** can take a minute and needs internet.

### 4. Use it

1. In KBC, export **Alle uitgaven** as a **CSV** file (not PDF) for the dates you want
2. Drop that file on the box, or click to choose it, and click **Build report**
3. Boekje fills in what it already knows: shops from last time, monthly bills (gym, phone, insurance) and your saved rules. With a Claude key, Claude also looks up **which company** you paid and **what you most likely bought**
4. Check the rows under **To check**. All fine? Click **Accept all suggestions**. Only fix what is wrong (Enter jumps to the next row). Only part should be repaid? Click **⑂** (split)
5. Click **Send to parents** (see [PARENTS.md](PARENTS.md)) or **Open spreadsheet**
6. Boekje remembers your choices, so next month is even less work

When you are done, close the black/white window.

Your name, colours, Claude key and remembered shops stay **on this computer**. Everything is under **Settings**.

### Claude lookup (optional)

1. Make a key at [console.anthropic.com](https://console.anthropic.com/settings/keys) (you need a little prepaid credit)
2. In Boekje: **Settings → Claude**, paste the key, **Save key**
3. Tick **Ask Claude about unknown payments** before building, or click **Ask Claude** after building

Only the shop name, date, amount and bank text are sent, without card or account numbers.
Each shop is looked up once and remembered, so it costs a few cents per month.
It uses Claude Opus 5.5 and searches the web for shops it does not know.
Advanced: set `ANTHROPIC_MODEL` or `BOEKJE_WEB_SEARCH=0` in a `.env` file (see `.env.example`).

### Privacy

Your bank file stays on **your** computer. Remembered shops, your name, and colours also stay on this computer. Only when you use them: Claude gets the shop text, date and amount of unknown payments, and the parent page gets the lines you send. Do not put the CSV on GitHub. Do not send the CSV to people you do not trust.

---

## Something went wrong

**“Python is not installed”**  
Do step 2 again. On Windows, the PATH box must be ticked. Then start Boekje again.

**The browser did not open**  
Type `http://127.0.0.1:5057` in the address bar.

**Windows protected your PC**  
Click *More info*, then *Run anyway*. That is the start file, not a virus.

**Mac: “cannot be opened because it is from an unidentified developer”**  
Right-click **Start.command** → *Open* → *Open*.

**Double-clicking start.sh only shows text (Linux)**  
Right-click the file → *Properties* → allow executing as a program. Then right-click → *Run as a program*.

**“Address already in use”**  
Boekje is probably already running. Just open `http://127.0.0.1:5057`.

**The first start is stuck**  
You need internet the first time. Wait a minute. If it still fails, check Wi-Fi and try again.

**I closed the black window and the website died**  
That is normal. Start Boekje again with the Start file.

---

## How to get a CSV from KBC

1. Open KBC Mobile or KBC Click
2. Find your transactions / statements
3. Choose **Alle uitgaven** (all expenses) and the date range
4. Download as **CSV**, not PDF

Then drop that file into Boekje.

---

Bank files and finished Excel reports are never stored in this project on purpose. Keep them in your Downloads folder or wherever you like.
