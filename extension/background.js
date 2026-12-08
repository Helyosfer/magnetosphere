importScripts("i18n.js", "server-url.js");

// Giriş akışı burada çalışır: Kick penceresi açılınca popup kapanır, service worker açık kalır.
async function login(server) {
  await loadLang();
  // Panel de denetler; burada tekrar bakılır ki başka yoldan gelen mesaj token'ı şifresiz adrese taşımasın.
  const problem = serverUrlProblem(server);
  if (problem) throw Object.assign(new Error(problem), { friendly: true });
  const redirect = chrome.identity.getRedirectURL();
  const url = `${server}/auth/login?redirect=${encodeURIComponent(redirect)}&lang=${LANG}`;
  const finalUrl = await chrome.identity.launchWebAuthFlow({ url, interactive: true });
  const params = new URLSearchParams(new URL(finalUrl).hash.slice(1));
  // Sunucu, Kick tarafındaki hatayı kullanıcıya gösterilecek hazır bir mesajla döndürür.
  if (params.get("error")) throw Object.assign(new Error(params.get("error")), { friendly: true });
  const token = params.get("token");
  if (!token) throw new Error(t("noSession"));
  await chrome.storage.local.set({ token });
  // Kick penceresi açılınca panel kapanır. Davet bekliyorsa panel yeniden açılır ki kişi onayı görsün.
  const { pendingInvite } = await chrome.storage.local.get("pendingInvite");
  if (pendingInvite) chrome.action.openPopup?.().catch(() => {});
}

// Uzantının kendi sayfası (panel) mı? İçerik betikleri de buraya mesaj atabilir; girişi yalnızca panel başlatır.
// Yoksa bir sayfada çalışan içerik betiği ele geçirilirse, girişi başka bir sunucuya yönlendirip oturumu değiştirebilirdi.
const fromOwnPage = (sender) => sender.id === chrome.runtime.id && String(sender.url || "").startsWith(chrome.runtime.getURL(""));

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type !== "login" || !fromOwnPage(sender)) return;
  login(msg.server).then(
    () => sendResponse({ ok: true }),
    (e) => sendResponse({ ok: false, error: String(e.message || e), friendly: Boolean(e.friendly) })
  );
  return true;
});

// Davet sayfası (sunucunun /join adresi) kodu buraya verir. Katılma kendiliğinden olmaz: panel açılınca
// kullanıcıya sorulur. Chrome'da sayfa doğrudan mesaj atar (manifest'teki externally_connectable). Firefox bunu
// desteklemez; orada yalnızca davet sayfasında çalışan davet-koprusu.js mesajı aynı biçimde iletir.
const INVITE_ORIGINS = ["https://magnetosphere.helyosfer.me"];

function inviteMessage(msg, origin, sendResponse) {
  if (!INVITE_ORIGINS.includes(origin)) return;
  if (msg?.type === "ping") return sendResponse({ ok: true });
  if (msg?.type !== "invite" || !/^[A-Za-z0-9_-]{6,64}$/.test(msg.code || "")) return sendResponse({ ok: false });
  (async () => {
    await chrome.storage.local.set({ pendingInvite: { code: msg.code, server: origin, at: Date.now() } });
    // Panel kendiliğinden açılamazsa (eski Chrome, odakta olmayan pencere) sayfa simgeye tıklamayı söyler.
    let opened = false;
    try {
      await chrome.action.openPopup();
      opened = true;
    } catch {}
    return { ok: true, opened };
  })().then(sendResponse, () => sendResponse({ ok: false }));
  return true;
}

chrome.runtime.onMessageExternal.addListener((msg, sender, sendResponse) => inviteMessage(msg, sender.origin, sendResponse));

// Firefox köprüsü: mesaj bu uzantının bir sekmedeki içerik betiğinden gelmeli; köken o sekmenin adresinden alınır.
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type !== "davet-koprusu" || sender.id !== chrome.runtime.id || !sender.tab || !sender.url) return;
  let origin;
  try {
    origin = new URL(sender.url).origin;
  } catch {
    return;
  }
  return inviteMessage(msg.msg, origin, sendResponse);
});

chrome.runtime.onInstalled.addListener(async ({ reason }) => {
  // Yeni kuran kişi politikanın güncel halini mağazada görmüştür; "güncellendi" notu ona gösterilmez.
  if (reason === "install") {
    await chrome.storage.local.set({ policySeen: POLICY_VERSION, notesSeen: chrome.runtime.getManifest().version });
  }
  await loadLang();
  chrome.contextMenus.create({
    id: "crossban",
    title: t("contextMenu"),
    contexts: ["selection", "link"],
    documentUrlPatterns: ["https://kick.com/*", "https://*.kick.com/*"],
  });
});

// Bekleyen davet simgede işaretlenir: panel kendiliğinden açılamadıysa kişi nereye tıklayacağını görür.
function inviteBadge(waiting) {
  chrome.action.setBadgeText({ text: waiting ? "1" : "" });
  if (waiting) chrome.action.setBadgeBackgroundColor({ color: "#5eead4" });
}

// Tarayıcı yeniden açılınca işaret kaybolur; panelin hâlâ kabul edeceği (bir günden yeni) davet için geri konur.
chrome.runtime.onStartup.addListener(async () => {
  const { pendingInvite } = await chrome.storage.local.get("pendingInvite");
  inviteBadge(Boolean(pendingInvite && Date.now() - pendingInvite.at < 24 * 3600 * 1000));
});

chrome.storage.onChanged.addListener(async (changes) => {
  if ("pendingInvite" in changes) inviteBadge(Boolean(changes.pendingInvite.newValue));
  // Panelden dil değişince sağ tık menüsü de o dile geçer.
  if (!("lang" in changes)) return;
  await loadLang();
  chrome.contextMenus.update("crossban", { title: t("contextMenu") });
});

chrome.contextMenus.onClicked.addListener((info) => {
  if (info.menuItemId !== "crossban") return;
  let user = (info.selectionText || "").trim();
  if (!user && info.linkUrl) {
    user = new URL(info.linkUrl).pathname.split("/").filter(Boolean)[0] || "";
  }
  chrome.windows.create({
    url: chrome.runtime.getURL(`panel.html?user=${encodeURIComponent(user)}`),
    type: "popup",
    width: 440,
    height: 680,
  });
});

// [sayfa-betigi] Buradan sonrası yalnızca içerik betiğine hizmet eder; mağaza paketine girmez (tools/paketle.py).
// Kick sohbetindeki "Şüpheli" rozetleri: sayfadaki betik (kick.js) işaretlenen mesajları ve moderasyon
// işlemlerini buradan ister. Token sayfaya hiç verilmez; istekler yalnızca buradan gider.
const KICK_TEAM_TTL = 60_000;
const kickTeams = new Map();   // ekip kimliği -> { at, team }

async function kickApi(method, path, body) {
  const { token, server = DEFAULT_SERVER } = await chrome.storage.local.get(["token", "server"]);
  if (!token || serverUrlProblem(server)) return null;
  const res = await fetch(server + path, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      "Accept-Language": LANG,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || t("serverDown", res.status));
  return data;
}

async function kickTeam(id) {
  const hit = kickTeams.get(id);
  if (hit && Date.now() - hit.at < KICK_TEAM_TTL) return hit.team;
  const team = await kickApi("GET", `/teams/${id}`);
  kickTeams.set(id, { at: Date.now(), team });
  return team;
}

// Kanalı içeren ve mesaj denetimi açık ilk ekip: önce panelde seçili ekip, sonra diğerleri.
let kickMe = null;      // /me yanıtı ve alındığı an; sohbet sekmesi birkaç saniyede bir sorduğu için önbellekte tutulur

async function kickTeamFor(slug) {
  if (!kickMe || Date.now() - kickMe.at >= KICK_TEAM_TTL) kickMe = { at: Date.now(), me: await kickApi("GET", "/me") };
  const { me } = kickMe;
  if (!me) return null;
  const { teamId } = await chrome.storage.local.get("teamId");
  const ids = me.teams.map((x) => x.id).sort((a, b) => (b === teamId) - (a === teamId));
  for (const id of ids) {
    const team = await kickTeam(id);
    const channel = team?.karma && team.channels.find((c) => c.slug.toLowerCase() === slug);
    if (channel) return { team, channel };
  }
  return null;
}

const ROLE_RANK_BG = { viewer: 0, mod: 1, admin: 2, owner: 3 };

async function kickMessage(msg) {
  await loadLang();
  const slug = String(msg.slug || "").toLowerCase();
  if (!/^[a-z0-9_-]{1,64}$/.test(slug)) return { off: true };
  const found = await kickTeamFor(slug);
  if (!found) return { off: true };
  const { team, channel } = found;
  if (msg.type === "kickFlags") {
    // after: sayfa daha önce aldıklarını tekrar istemesin diye yalnızca son birkaç dakikayı sorar.
    const after = Number.isInteger(msg.after) && msg.after > 0 ? `&after=${msg.after}` : "";
    const data = await kickApi("GET", `/teams/${team.id}/karma?channel=${encodeURIComponent(slug)}${after}`);
    return { items: data?.items || [], now: data?.now || 0, canMod: ROLE_RANK_BG[team.role || "mod"] >= ROLE_RANK_BG.mod, lang: LANG };
  }
  // kickAction: yalnızca bu kanalda süreli uzaklaştırma (duration dakika) ya da kalıcı ban (duration null).
  const duration = msg.duration === null ? null : Number(msg.duration);
  if (typeof msg.username !== "string" || !/^[A-Za-z0-9_.-]{1,64}$/.test(msg.username)
      || !(duration === null || [10, 60].includes(duration))) throw new Error(t("serverInvalid"));
  await kickApi("POST", `/teams/${team.id}/bans`, {
    username: msg.username, duration, channels: [channel.broadcaster_id], reason: String(msg.reason || "").slice(0, 100),
  });
  return { ok: true };
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  // Yalnızca kick.com'da çalışan içerik betiği (kick.js) sorabilir.
  if (!["kickFlags", "kickAction"].includes(msg?.type) || sender.id !== chrome.runtime.id || !sender.tab
      || !/^https:\/\/kick\.com\//.test(sender.url || "")) return;
  kickMessage(msg).then(sendResponse, (e) => sendResponse({ error: String(e.message || e) }));
  return true;
});
