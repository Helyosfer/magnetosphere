// Firefox'ta davet sayfası (magnetosphere.helyosfer.me/join) uzantıya doğrudan mesaj atamaz: externally_connectable
// Firefox'ta yoktur. Bu betik yalnızca o sayfada çalışır ve yalnızca davet mesajlarını (ping, invite) arka plana
// iletir; sayfadan başka hiçbir şey okumaz. Chrome paketine girmez (bkz. tools/paketle.py).
addEventListener("message", (event) => {
  if (event.source !== window || event.origin !== location.origin) return;
  const data = event.data;
  if (!data || data.magnetosphere !== "istek" || typeof data.id !== "string") return;
  const msg = data.msg;
  const valid = msg && (msg.type === "ping" || (msg.type === "invite" && typeof msg.code === "string" && msg.code.length <= 64));
  const reply = (res) => postMessage({ magnetosphere: "yanit", id: data.id, res: res ?? null }, location.origin);
  if (!valid) return reply(null);
  chrome.runtime.sendMessage({ type: "davet-koprusu", msg: { type: msg.type, code: msg.code } }).then(reply, () => reply(null));
});
