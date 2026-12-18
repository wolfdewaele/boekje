# Boekje as a family website (Vercel)

One address for the whole family. Wolf, Kobe and Merel sign in, upload their
KBC export, check what Boekje and Claude filled in, and click **Send to parents**.
Mama (and Papa) sign in on the same address, from a phone or laptop, and land on
the parent page: tick ✓ or ✕ per line, ask a question, mark the whole list **paid**.

Set-up takes about 20 minutes, once. It uses:

* **Supabase** (free): the logins and the database.
* **Vercel** (free Hobby plan): runs the website from this GitHub repository.
* Optional, to look up unknown shops, **one** of:
  * **Claude** (best, pay per use): an API key from [console.anthropic.com](https://console.anthropic.com/settings/keys).
  * **The free option**: a Gemini key from [aistudio.google.com](https://aistudio.google.com/apikey)
    (free tier) plus a Tavily key from [tavily.com](https://tavily.com) (about 1,000 free
    web searches a month). Gemini reads the search results and guesses. Less accurate than
    Claude, and Google may use free-tier data (shop names, dates, amounts, bank text
    without card or account numbers) to improve its products.

  Everyone in the family uses the same key(s). Each shop is looked up once per person
  and then remembered. With no key at all everything else still works.

**What is stored where.** The bank file is sent to the website over HTTPS, read
in memory and never saved. What *is* saved in Supabase, per person, is what
Boekje remembers: shops you named, your earlier choices, Claude's answers, your
colours and which expenses were already sent. Only that person can read it.
The lists sent to the parents hold just date, What, shop and amount.

---

## 1. Supabase: database and logins

1. Go to [supabase.com](https://supabase.com), sign up and click **New project**.
   Any name (e.g. `boekje`), a strong database password, region **Central EU (Frankfurt)**
   or **West EU**.
2. Open **SQL Editor → New query**, paste everything from
   [`supabase/setup.sql`](supabase/setup.sql) and click **Run**.
   (Already ran it for the old parent page? Run it again; it only adds what is new.)
3. **Authentication → Sign In / Providers**: turn **off** “Allow new users to sign up”.
4. **Authentication → Users → Add user → Create new user**, once per person
   (Mama, Papa, Wolf, Kobe, Merel), with their e-mail and a password. Tick
   **Auto Confirm User**.
5. Back in the **SQL Editor**, say who is who (change the e-mails), then **Run**:

   ```sql
   insert into public.members (user_id, role, display_name)
   select id, 'parent', 'Mama' from auth.users where email = 'mama@example.com';

   insert into public.members (user_id, role, display_name)
   select id, 'child', 'Wolf' from auth.users where email = 'wolf@example.com';

   insert into public.members (user_id, role, display_name)
   select id, 'child', 'Kobe' from auth.users where email = 'kobe@example.com';

   insert into public.members (user_id, role, display_name)
   select id, 'child', 'Merel' from auth.users where email = 'merel@example.com';
   ```

6. **Project Settings → API Keys** (or **Data API**): copy the **Project URL** and the
   **publishable** key (older projects call it the **anon public** key). Never use the
   *secret* / *service_role* key here.

## 2. Vercel: put it online

1. On [vercel.com](https://vercel.com), click **Add New → Project** and import the
   `boekje` repository from GitHub. Vercel recognises it as a FastAPI app; leave the
   build settings as they are.
2. Open **Environment Variables** and add:

   | Name | Value |
   | --- | --- |
   | `SUPABASE_URL` | the Project URL from step 1.6 |
   | `SUPABASE_ANON_KEY` | the publishable / anon key from step 1.6 |
   | `ANTHROPIC_API_KEY` | your Claude API key (`sk-ant-…`), **or** leave it out and use the free option: |
   | `GEMINI_API_KEY` | free option: your Gemini key from Google AI Studio |
   | `TAVILY_API_KEY` | free option: your Tavily key (`tvly-…`), lets Gemini search the web |
   | `ANTHROPIC_MODEL` / `GEMINI_MODEL` | optional, default `claude-opus-5-5` / `gemini-3.8-flash` |
   | `BOEKJE_PARENT_LANGUAGE` | optional, `nl` (default) or `en` for the parent page |

3. Click **Deploy**. After a minute you get an address like `https://boekje-xyz.vercel.app`
   (you can rename it under **Settings → Domains**).
4. Back in Supabase, **Authentication → URL Configuration**: set **Site URL** to that
   address and add `https://<your-address>/mama/` under **Redirect URLs**, so
   “forgot password” mails open the right page.

Every push to `main` on GitHub updates the website automatically.

## 3. Use it

Send the address to the family.

* **Children** sign in and see their own Boekje: drop the KBC CSV, **Build report**,
  check the suggestions, **Send to parents**. **Download .xlsx** still gives a spreadsheet.
  Settings → Looks & name is saved per person.
* **Parents** sign in on the same address and go straight to the parent page
  (`/mama/`). They see every child's open lists.

On a phone, *Add to Home Screen* makes it feel like an app.

---

### Something went wrong

**“Your account is not in the family list yet”** — that e-mail is missing from
`members`. Run step 1.5 for it.

**“Not available on the website”** — that button only works in the computer
version (opening Excel or a folder). Use **Download .xlsx**.

**The free limit is used up** — Gemini's free tier has a daily limit; it resets the next day.

**The lookup says the key is missing or wrong** — check `ANTHROPIC_API_KEY` (or `GEMINI_API_KEY` / `TAVILY_API_KEY`) in Vercel
(**Settings → Environment Variables**), then **Deployments → … → Redeploy**.

**The page keeps asking to sign in** — `SUPABASE_URL` / `SUPABASE_ANON_KEY` in Vercel
do not match the Supabase project. Fix them and redeploy.

### The computer version still works

`python app.py` (or Start.bat / Start.command) runs Boekje on your own computer
exactly as before, without logins. See the README.
