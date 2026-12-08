// Kick sohbetinde, ekibin mesaj denetiminin işaretlediği mesajlarda kullanıcı adının önüne "Şüpheli" rozeti koyar.
// Rozete tıklanınca neden işaretlendiği ve (moderatörlere) bu kanalda sustur/banla düğmeleri açılır.
// İşaret mesajdan 20-40 sn sonra gelir; hızlı sohbette satır o arada ekrandan kaymış olur. Bu durumda işaret
// sohbetin üstünde kısa bir bildirim olarak da gösterilir.
// Veriler arka plandan (background.js) gelir; sayfaya token verilmez. Yalnızca ekip üyeleri görür.
(() => {
  const POLL = 3000;
  const KEY_LEN = 200;
  const OVERLAP = 120;        // sn; işaretler mesaj saatine göre sıralı ama geç işlenir, son birkaç dakika yeniden sorulur
  const KEEP = 1800;          // sn; Kick'in sohbet geçmişi bundan kısa, daha eski işaretler bırakılır
  const TOAST_MS = 60_000;
  const TOAST_MAX = 3;
  let flags = new Map();      // "kullanıcı\nmesaj" -> işaretlenen mesaj
  let seen = new Set();       // gösterilmiş işaret kimlikleri
  let since = 0;              // sunucunun son yanıt saati; 0 ise ilk istek
  let canMod = false;
  let slug = "";
  let observed = null;
  let pop = null;
  let feed = null;
  const STYLES = ["badge", "frame", "both"];
  let look = STYLES[0];       // Ayarlar'daki "flagStyle"

  // kick.com/kanal, kick.com/popout/kanal/chat
  function currentSlug() {
    const parts = location.pathname.split("/").filter(Boolean);
    const name = parts[0] === "popout" ? parts[1] : parts[0];
    return /^[A-Za-z0-9_-]{1,64}$/.test(name || "") ? name.toLowerCase() : "";
  }

  // Emote'lar iki yanda boşlukla açılır: sunucuda "a[emote:1:x]b" olan mesaj sohbette "a x b" gibi okunur.
  const norm = (s) => s.replace(/\[emote:\d+:([^\]]*)\]/g, " $1 ").toLowerCase().replace(/\s+/g, " ").trim().slice(0, KEY_LEN);

  // Sohbet satırındaki mesaj metni: yazılar ve emote görsellerinin adları, sunucudaki biçimle aynı sırada.
  function rowText(span) {
    let out = "";
    const walk = (node) => {
      for (const child of node.childNodes) {
        if (child.nodeType === 3) out += child.textContent;
        else if (child.tagName === "IMG") out += ` ${child.alt} `;
        else if (!child.classList?.contains("mgs-flag")) walk(child);
      }
    };
    walk(span);
    return out;
  }

  function send(msg) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(msg, (res) => resolve(chrome.runtime.lastError ? null : res));
      } catch {
        resolve(null);   // eklenti güncellendiyse eski sayfa betiği sessizce durur
      }
    });
  }

  const keyOf = (item) => `${item.username.toLowerCase()}\n${norm(item.content)}`;

  function reset() {
    flags = new Map();
    seen = new Set();
    since = 0;
    feed?.remove();
    feed = null;
  }

  let busy = false;
  async function refresh() {
    const now = currentSlug();
    if (now !== slug) {
      slug = now;
      reset();
      decorate();
    }
    if (!slug || document.hidden || busy) return;
    busy = true;
    const first = !since;
    const res = await send({ type: "kickFlags", slug, after: first ? 0 : Math.max(0, since - OVERLAP) });
    busy = false;
    if (now !== slug) return;            // istek sürerken kanal değişti
    if (!res || res.off || res.error) {
      if (flags.size) reset();
      decorate();
      return;
    }
    canMod = res.canMod;
    since = res.now;
    const fresh = [];
    for (const item of res.items) {
      if (!seen.has(item.id)) {
        seen.add(item.id);
        if (!first) fresh.push(item);   // sayfa açılırken eskiler için bildirim çıkmasın
      }
      flags.set(keyOf(item), item);
    }
    for (const [key, item] of flags) if (item.created_at < since - KEEP) flags.delete(key);
    attach();
    decorate();
    // Satırı ekranda olan işaret rozetle görünür; ekrandan kaymış olanlar için bildirim çıkar.
    const shown = new Set([...document.querySelectorAll("#chatroom-messages :is(.mgs-flag, .mgs-head)")].map((b) => b.dataset.id));
    for (const item of fresh.reverse()) if (!shown.has(item.id)) toast(item);
  }

  // Sohbet kutusunun üstüne yapışan bildirim alanı.
  function placeFeed() {
    const box = document.querySelector("#chatroom-messages");
    if (!feed || !box) return;
    const r = box.getBoundingClientRect();
    feed.style.left = `${r.left + 8}px`;
    feed.style.top = `${r.top + 8}px`;
    feed.style.width = `${Math.max(180, r.width - 16)}px`;
  }

  const plain = (content) => content.replace(/\[emote:\d+:([^\]]*)\]/g, " $1 ").replace(/\s+/g, " ").trim();

  function toast(item) {
    if (!feed) {
      feed = document.createElement("div");
      feed.className = "mgs-feed";
      document.body.append(feed);
    }
    placeFeed();
    const top = Math.max(...Object.values(item.labels));
    const card = document.createElement("div");
    card.className = `mgs-toast mgs-sev-${top}`;
    const open = document.createElement("button");
    open.type = "button";
    open.className = "mgs-toast-open";
    const line = document.createElement("span");
    line.className = "mgs-toast-line";
    const name = document.createElement("b");
    name.textContent = item.username;
    line.append(name, plain(item.content));
    const why = document.createElement("span");
    why.className = "mgs-toast-why";
    why.textContent = labelText(item);
    open.append(line, why);
    open.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openPop(card, item);
    });
    const close = document.createElement("button");
    close.type = "button";
    close.className = "mgs-toast-close";
    close.textContent = "×";
    close.title = t("close");
    close.setAttribute("aria-label", t("close"));
    close.addEventListener("click", (e) => {
      e.stopPropagation();
      card.remove();
    });
    card.append(open, close);
    feed.prepend(card);
    while (feed.children.length > TOAST_MAX) feed.lastElementChild.remove();
    setTimeout(() => card.remove(), TOAST_MS);
  }

  function attach() {
    const box = document.querySelector("#chatroom-messages");
    if (!box || box === observed) return;
    observed = box;
    let queued = false;
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        decorate();
      });
    }).observe(box, { childList: true, subtree: true, characterData: true });
  }

  // Sanal liste satırları yeniden kullanır: rozet her seferinde satırdaki mesaja bakılarak konur ya da kaldırılır.
  function decorate() {
    for (const row of document.querySelectorAll("#chatroom-messages [data-index]")) {
      const user = row.querySelector("button[title]");
      const span = row.querySelector("span.font-normal");
      const item = user && span && flags.get(`${user.title.toLowerCase()}\n${norm(rowText(span))}`);
      const wantBadge = item && look !== "frame";
      const badge = row.querySelector(".mgs-flag");
      if (badge && (!wantBadge || badge.dataset.id !== item.id)) badge.remove();
      if (wantBadge && !(badge && badge.dataset.id === item.id)) user.before(makeBadge(item));
      const wantFrame = item && look !== "badge";
      const head = row.querySelector(".mgs-head");
      if (head && (!wantFrame || head.dataset.id !== item.id)) {
        head.parentElement.classList.remove("mgs-framed", "mgs-sev-1", "mgs-sev-2", "mgs-sev-3");
        head.remove();
      }
      const bubble = row.firstElementChild?.firstElementChild;
      if (wantFrame && bubble && !(head && head.dataset.id === item.id)) {
        bubble.classList.add("mgs-framed", `mgs-sev-${topOf(item)}`);
        bubble.prepend(makeHead(item));
      }
    }
  }

  const topOf = (item) => Math.max(...Object.values(item.labels));

  function makeHead(item) {
    const head = document.createElement("button");
    head.type = "button";
    head.className = "mgs-head";
    head.dataset.id = item.id;
    head.textContent = `${t("tabKarma")} · ${labelText(item)}`;
    head.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openPop(head, item);
    });
    return head;
  }

  function makeBadge(item) {
    const top = Math.max(...Object.values(item.labels));
    const badge = document.createElement("button");
    badge.type = "button";
    badge.className = `mgs-flag mgs-sev-${top}`;
    badge.dataset.id = item.id;
    badge.textContent = t("tabKarma");
    badge.title = labelText(item);
    badge.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openPop(badge, item);
    });
    return badge;
  }

  const labelText = (item) => Object.entries(item.labels)
    .map(([k, v]) => `${t("karmaLabels")[k] || k} · ${t("karmaSeverity")[v - 1]}`).join(", ");

  function closePop() {
    pop?.remove();
    pop = null;
  }

  function openPop(badge, item) {
    closePop();
    pop = document.createElement("div");
    pop.className = "mgs-pop";
    const title = document.createElement("div");
    title.className = "mgs-pop-title";
    title.textContent = item.username;
    const why = document.createElement("div");
    why.className = "mgs-pop-why";
    why.textContent = labelText(item);
    pop.append(title, why);
    if (canMod) {
      const actions = document.createElement("div");
      actions.className = "mgs-pop-actions";
      const status = document.createElement("div");
      status.className = "mgs-pop-status";
      const reason = `${t("tabKarma")}: ${labelText(item)}`;
      for (const [label, duration, danger] of [[t("kickMute10"), 10], [t("kickMute60"), 60], [t("kickBan"), null, true]]) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
        if (danger) button.className = "mgs-danger";
        button.addEventListener("click", async (e) => {
          // Düğme sayfanın DOM'unda durur: sayfadaki bir betiğin ürettiği sahte tıklama sayılmaz, yalnızca
          // kullanıcının gerçek tıklaması işlem yapar.
          if (!e.isTrusted) return;
          // Kalıcı ban ikinci tıklamayla gider.
          if (danger && !button.dataset.sure) {
            button.dataset.sure = "1";
            button.textContent = t("kickSure");
            return;
          }
          for (const b of actions.querySelectorAll("button")) b.disabled = true;
          status.textContent = "…";
          const res = await send({ type: "kickAction", slug, username: item.username, duration, reason });
          status.textContent = res?.ok ? t("kickQueued") : (res?.error || t("netDown"));
          if (!res?.ok) for (const b of actions.querySelectorAll("button")) b.disabled = false;
        });
        actions.append(button);
      }
      pop.append(actions, status);
    }
    document.body.append(pop);
    const r = badge.getBoundingClientRect();
    const w = pop.offsetWidth;
    pop.style.left = `${Math.max(8, Math.min(r.left, innerWidth - w - 8))}px`;
    pop.style.top = `${r.bottom + 6 + pop.offsetHeight > innerHeight ? r.top - pop.offsetHeight - 6 : r.bottom + 6}px`;
  }

  document.addEventListener("click", (e) => {
    if (pop && !pop.contains(e.target)) closePop();
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closePop();
  });
  addEventListener("resize", placeFeed);

  chrome.storage.onChanged.addListener((changes) => {
    if (!changes.flagStyle) return;
    look = STYLES.includes(changes.flagStyle.newValue) ? changes.flagStyle.newValue : STYLES[0];
    decorate();
  });

  loadLang().then(async () => {
    try {
      const { flagStyle } = await chrome.storage.local.get("flagStyle");
      if (STYLES.includes(flagStyle)) look = flagStyle;
    } catch { /* eklenti yenilendiyse eski sayfa betiği varsayılanla kalır */ }
    refresh();
    setInterval(refresh, POLL);
  });
})();
