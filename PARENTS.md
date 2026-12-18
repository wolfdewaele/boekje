# Parent page: set-up (once, about 20 minutes)

> **Using the family website on Vercel?** Follow [WEBSITE.md](WEBSITE.md) instead.
> This guide is for the computer version plus a parent page on GitHub Pages.

Each child (Wolf, Kobe, Merel…) runs Boekje on their own computer and clicks
**Send to parents**. Mama (and Papa) log in on a web page, on a phone or laptop.
For every child they see the lines to repay. They can tick ✓ or ✕ per line,
ask a question, and mark the whole request as **paid**. The child's Boekje
then shows what was paid and what was not.

Only the ticked lines travel (date, What, shop, amount). Bank files,
descriptions and account numbers never leave the child's computer.

It runs on two free services:

* **Supabase** stores the requests and handles the logins.
* **GitHub Pages** shows the parent page (the `docs/` folder of this repository).

---

## 1. Create the Supabase project

1. Go to [supabase.com](https://supabase.com), sign up (free), then click **New project**.
   Pick any name (e.g. `boekje`), a strong database password and region **West EU**.
2. When it is ready, open **SQL Editor → New query**, paste everything from
   [`supabase/setup.sql`](supabase/setup.sql) and click **Run**. You can run it
   again later without harm.
3. Open **Authentication → Sign In / Providers**. Turn **off** “Allow new users to sign up”,
   so nobody else can make an account.
4. Open **Authentication → URL Configuration** and set **Site URL** to the
   parent page address from step 3 below (e.g. `https://wolfdewaele.github.io/boekje/`).
   The “forgot password” e-mails then point to the right page.

## 2. Make the accounts

1. **Authentication → Users → Add user → Create new user**: add one for every
   person (e.g. Mama, Papa, Wolf, Kobe, Merel), each with their e-mail and a
   password. Tick **Auto Confirm User**.
2. Back in the **SQL Editor**, tell Supabase who is who. Change the e-mails, then run:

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

Children only ever see their own requests. Parents see everyone's.

## 3. Put the parent page online

1. In Supabase, open **Project Settings → API** (or **Data API**). Copy the **Project URL**
   and the **anon public** key.
2. In this repository, edit [`docs/config.js`](docs/config.js): paste both values.
   You can also fill in `payTo` to show your account number with a copy button.
   The anon key is safe to publish, because the database rules only show data to
   the accounts you created.
3. On GitHub, open the repository's **Settings → Pages**. Under *Source*, pick
   **Deploy from a branch**, branch **main**, folder **/docs**, and click **Save**.
   After a minute the page is at `https://<your-github-name>.github.io/boekje/`.
4. Send that address to Mama. She logs in with her e-mail and password.
   On a phone she can use *Add to Home Screen*.

## 4. Connect each child's Boekje

On every child's computer: start Boekje, open **Settings → Parents**, and fill in:

* the **Supabase project URL** and **anon public key** (same as above),
* the **parent page address** (optional, shown after sending).

Then click **Save connection** and **Sign in** with that child's own e-mail and password.

From now on: build the report, check it, click **Send to parents**.
Lines that were already sent are unticked automatically next month, so nothing
is asked twice. A request sent by mistake can be withdrawn while it is still open.

---

### Something went wrong

**“The parent page refused this … members table”**
That account is not in `members` as a child. Run step 2.2 again for that e-mail.

**Mama logs in but sees nothing / “not part of the family”**
Her account is not in `members` as a parent. Run step 2.2 for her e-mail.

**The page says “Not set up yet”**
`docs/config.js` still has the placeholder values, or GitHub Pages has not finished deploying.

**“Your parent-page sign-in expired”**
Open Settings → Parents in Boekje and sign in again.
