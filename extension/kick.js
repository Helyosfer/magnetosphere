// Kick sohbetinde, ekibin mesaj denetiminin işaretlediği mesajların yanına "Şüpheli" rozeti koyar.
// Rozete tıklanınca neden işaretlendiği ve (moderatörlere) bu kanalda sustur/banla düğmeleri açılır.
// Veriler arka plandan (background.js) gelir; sayfaya token verilmez. Yalnızca ekip üyeleri görür.
(() => {
  const POLL = 6000;
  const KEY_LEN = 200;
  let flags = new Map();      // "kullanıcı\nmesaj" -> işaretlenen mesaj
  let canMod = false;
  let slug = "";
  let observed = null;
  let pop = null;

  // kick.com/kanal, kick.com/popout/kanal/chat
  function currentSlug() {
    const parts = location.pathname.split("/").filter(Boolean);
    const name = parts[0] === "popout" ? parts[1] : parts[0];
    return /^[A-Za-z0-9_-]{1,64}$/.test(name || "") ? name.toLowerCase() : "";
  }

  const norm = (s) => s.replace(/\[emote:\d+:([^\]]*)\]/g, "$1").toLowerCase().replace(/\s+/g, " ").trim().slice(0, KEY_LEN);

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

  async function refresh() {
    const now = currentSlug();
    if (now !== slug) {
      slug = now;
      flags = new Map();
    }
    if (!slug || document.hidden) return;
    const res = await send({ type: "kickFlags", slug });
    if (!res || res.off || res.error) {
      flags = new Map();
    } else {
      canMod = res.canMod;
      flags = new Map(res.items.map((i) => [`${i.username.toLowerCase()}\n${norm(i.content)}`, i]));
    }
    attach();
    decorate();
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
      const badge = row.querySelector(".mgs-flag");
      if (badge && (!item || badge.dataset.id !== item.id)) badge.remove();
      if (item && !(badge && badge.dataset.id === item.id)) user.after(makeBadge(item));
    }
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
        button.addEventListener("click", async () => {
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

  loadLang().then(() => {
    refresh();
    setInterval(refresh, POLL);
  });
})();
