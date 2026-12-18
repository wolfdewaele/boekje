/* Family sign-in for the website version of Boekje.
 *
 * On your own computer (python app.py) this does nothing. On the website the
 * server says it is "hosted": then everyone signs in with their family account
 * (Supabase), parents go to the parent page, and every /api call carries the
 * sign-in so the server knows whose Boekje it is.
 */
(() => {
  const SUPABASE_JS = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2";
  let client = null;

  const loadScript = (src) =>
    new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = src;
      script.onload = resolve;
      script.onerror = () => reject(new Error("Could not load the sign-in. Check your internet connection."));
      document.head.appendChild(script);
    });

  async function token() {
    if (!client) return "";
    const { data } = await client.auth.getSession();
    return data.session?.access_token || "";
  }

  // Add the sign-in to every call to our own /api.
  const plainFetch = window.fetch.bind(window);
  async function signedFetch(input, init = {}) {
    const url = typeof input === "string" ? input : input.url;
    if (!client || !url.startsWith("/api/") || url === "/api/config") return plainFetch(input, init);
    const headers = new Headers(init.headers || {});
    headers.set("Authorization", `Bearer ${await token()}`);
    const response = await plainFetch(input, { ...init, headers });
    if (response.status === 401) showLogin("Your sign-in expired. Please sign in again.");
    return response;
  }

  function loginCard() {
    let card = document.getElementById("family-login");
    if (card) return card;
    card = document.createElement("div");
    card.id = "family-login";
    card.className = "family-login";
    card.innerHTML = `
      <form class="family-login-card" novalidate>
        <p class="eyebrow">Boekje · family</p>
        <h1>Sign in</h1>
        <p class="settings-note" data-msg></p>
        <label class="settings-field wide">Email
          <input type="email" name="email" autocomplete="username" required>
        </label>
        <label class="settings-field wide">Password
          <input type="password" name="password" autocomplete="current-password" required>
        </label>
        <button type="submit" class="primary">Sign in</button>
        <button type="button" class="ghost small" data-forgot>Forgot password?</button>
      </form>`;
    document.body.appendChild(card);
    const form = card.querySelector("form");
    const msg = card.querySelector("[data-msg]");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      msg.textContent = "Signing in…";
      const { error } = await client.auth.signInWithPassword({
        email: form.email.value.trim(),
        password: form.password.value,
      });
      if (error) {
        msg.textContent = error.message;
        return;
      }
      location.reload();
    });
    card.querySelector("[data-forgot]").addEventListener("click", async () => {
      const email = form.email.value.trim();
      if (!email) {
        msg.textContent = "Fill in your email first.";
        return;
      }
      // The parent page has the "choose a new password" screen.
      const { error } = await client.auth.resetPasswordForEmail(email, { redirectTo: `${location.origin}/mama/` });
      msg.textContent = error ? error.message : "Check your mail for a link to choose a new password.";
    });
    return card;
  }

  function showLogin(message = "") {
    document.body.classList.add("signed-out");
    const card = loginCard();
    card.querySelector("[data-msg]").textContent = message;
    card.querySelector("input[name=email]").focus();
  }

  async function signOut() {
    if (client) await client.auth.signOut();
    location.reload();
  }

  async function start() {
    let config;
    try {
      config = await (await plainFetch("/api/config")).json();
    } catch {
      return { hosted: false };
    }
    if (!config.hosted) return { hosted: false };
    document.body.classList.add("hosted");
    await loadScript(SUPABASE_JS);
    client = window.supabase.createClient(config.supabase_url, config.supabase_anon_key);
    window.fetch = signedFetch;
    const { data } = await client.auth.getSession();
    const user = data.session?.user;
    if (!user) {
      showLogin();
      return new Promise(() => {}); // wait for the sign-in (it reloads the page)
    }
    const { data: member, error } = await client.from("members").select("role, display_name").eq("user_id", user.id).maybeSingle();
    if (error) {
      showLogin(`Could not read the family list: ${error.message}. Run supabase/setup.sql again (see WEBSITE.md).`);
      await client.auth.signOut();
      return new Promise(() => {});
    }
    if (!member) {
      showLogin("This account is not in the family list yet. Ask Wolf to add you.");
      await client.auth.signOut();
      return new Promise(() => {});
    }
    if (member.role === "parent") {
      location.replace("/mama/");
      return new Promise(() => {});
    }
    return { hosted: true, email: user.email, name: member.display_name, signOut };
  }

  window.boekjeAuth = start().catch((err) => {
    document.body.classList.add("signed-out");
    const card = loginCard();
    card.querySelector("[data-msg]").textContent = err.message || String(err);
    return new Promise(() => {});
  });
})();
