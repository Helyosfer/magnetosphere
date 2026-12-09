# Firefox Add-ons (AMO) sayfası

Paket: `python tools/paketle.py --firefox` → `dist/magnetosphere-<sürüm>-firefox.zip`.
Gizlilik politikası kutusuna [`privacy-policy-en.txt`](privacy-policy-en.txt) yapıştırılır (docs/privacy.html'in
İngilizce bölümü; politika değişince yeniden üretilmeli).

| Alan | Değer |
|---|---|
| Name | Magnetosphere |
| Summary | manifest'teki açıklama (kendiliğinden gelir) |
| This add-on is experimental | işaretsiz |
| Requires payment… | işaretsiz |
| Categories | Social & Communication |
| Support email | destek@helyosfer.me |
| Support website | https://github.com/Helyosfer/magnetosphere |
| License | GNU General Public License v3.0 only |
| This add-on has a Privacy Policy | işaretli, metin `privacy-policy-en.txt` |

0.22.1'den beri Firefox paketinde davet sayfası köprüsü var (yalnızca magnetosphere.helyosfer.me/join üzerinde
çalışan içerik betiği); açıklamadaki "No unnecessary access" maddesi buna göre yazıldı.

## Description

```text
Magnetosphere is a shared ban list for people who moderate more than one Kick channel.

No need to ban a troll or spam bot on every channel one by one. Type the username once and Magnetosphere applies the ban to every channel on your list. Who banned whom, when and why is recorded too.

You can use Magnetosphere on your own and set up your ban list without inviting anyone. With a team, everyone sees the same list, and a ban placed by one moderator is applied to all of the team's channels.

FEATURES
• Ban across channels: Ban permanently on every channel in one go, or time a user out for 10 minutes, 1 hour, 1 day or 7 days.
• Automatic cross-ban: A ban issued on Kick in one of the team's channels can also be applied to the team's other channels. It is on by default; at least one member has to allow their own permission in the Team tab, and the team owner can turn it off.
• Bulk ban: Paste usernames or upload them from a .txt, .csv or .json file (up to 6,000 names at once).
• Runs in the background: Long lists keep being processed on the server, even if you close the panel or the browser.
• List and history: See permanent bans and active timeouts under List, and removed bans and ended timeouts under History. Who placed each ban, when, why and on which channels is recorded.
• Retry and undo: Retry a ban that couldn't be applied on a channel, or remove a ban from every channel, with one click.
• Unban by name: Type a username to lift the ban on every channel. Bans placed manually on Kick or before Magnetosphere are lifted too.
• Right-click to ban: On kick.com, open the user's card in chat, right-click their name and choose "Ban on all team channels". The panel opens with that name.
• Team roles: Decide who can do what with owner, admin, moderator and viewer roles.
• 9 languages and two themes: English, Turkish, German, Spanish, French, Indonesian, Portuguese, Russian and Arabic; Plain or Aurora theme.

HOW TO START
1. Add the extension and sign in with your Kick account.
2. Click "Start on my own", or enter the code of the team that invited you.
3. Add the channels you moderate. You can now manage bans on all of them from one place.

SECURITY AND PRIVACY
• Your password stays with you: You sign in on Kick's own page; the extension never sees your Kick password.
• Official API: Bans are placed through Kick's official API, with your own moderator permissions. For a ban to apply on a channel where you're not a moderator, that channel's streamer must have shared their permission with the team.
• The streamer decides: If you're a streamer, only you decide whether the team can ban with your permission. This sharing is off for everyone by default.
• Your data is encrypted: Your Kick access tokens and team invite codes are stored encrypted on the server, and the connection between the extension and the server is always encrypted (HTTPS).
• No unnecessary access: The extension doesn't run on the sites you visit and doesn't read your browsing history. Its only content script runs on Magnetosphere's own invite page (magnetosphere.helyosfer.me/join), just to pass the invite code to the extension.
• Channel events: Ban events from channels added to a team are received through Kick's official system for automatic cross-ban. Chat messages are not collected; see the privacy policy for details.
• Account deletion: You can delete your account and data from the panel at any time.
• Open source: Magnetosphere is released under the GPL-3.0 license. Source code: https://github.com/Helyosfer/magnetosphere

SUPPORT AND FEEDBACK
For questions, problems and suggestions: destek@helyosfer.me

Magnetosphere is an independent project; it is not affiliated with or endorsed by Kick.
```

## Notes to Reviewer

```text
No build step, minifier or bundler: every file in the package is the plain source from https://github.com/Helyosfer/magnetosphere (extension/ folder). The package is produced by tools/paketle.py --firefox, which only (1) writes the Firefox manifest (background.scripts, browser_specific_settings, host_permissions; removes the Chrome-only "key", "externally_connectable" and the development-only content script), (2) leaves out the development-only Kick page script files, (3) removes the importScripts line from background.js because Firefox loads i18n.js and server-url.js through background.scripts, and (4) cuts background.js at the "[sayfa-betigi]" marker comment: everything after it only serves the development-only Kick page script and is not shipped.

What it does: the panel talks only to our server, https://magnetosphere.helyosfer.me (source in server/ of the same repository). The server places bans through Kick's official public API with the OAuth permissions the user grants (scopes: user:read channel:read moderation:ban). Sign-in uses identity.launchWebAuthFlow; the extension never sees the Kick password.

Data sent to the server (declared as authenticationInfo and personallyIdentifyingInfo): the session token issued after Kick sign-in, the user's Kick username/ID, and the usernames, reasons and durations of bans the user submits. Privacy policy: https://magnetosphere.helyosfer.me/privacy

Testing: signing in requires a Kick account (free at kick.com). After signing in, click "Start on my own"; your own channel is added. You can then ban/unban a test username on your own channel from the Ban tab.
```

## 0.22.1 sürüm notları (Release notes)

```text
Invite links now work in Firefox: open a team invite link, click "Join team" and confirm in the extension.
```

## 0.22.1 inceleyici notu (Notes to Reviewer)

```text
Changes since 0.22.0: Firefox does not support externally_connectable, so the team invite page could not reach the extension. 0.22.1 adds one content script, davet-koprusu.js, that runs only on https://magnetosphere.helyosfer.me/join* (our own invite page). It listens for window.postMessage messages from that same origin, accepts only {type: "ping"} and {type: "invite", code} (code: letters, digits, _ and -, max 64 characters), forwards them to the background script and posts the reply back. It reads nothing else from the page. The background script checks again that the message comes from a tab of this extension on that origin before saving the invite; joining still needs the user's confirmation in the panel.

Build instructions: requires only Python 3.10+ (standard library, no dependencies). Unzip the source archive, then from its root run:
python3 tools/paketle.py --firefox
The package is written to dist/magnetosphere-0.22.1-firefox.zip. The script copies the files in extension/ unchanged, writes the Firefox manifest, leaves out the development-only Kick page scripts, removes the importScripts line from background.js and drops the part of background.js after the "[sayfa-betigi]" marker (development-only message handlers for that page script). No minifier, bundler or template engine is used.
```

## 0.22.2 sürüm notları (Release notes)

```text
A ban whose removal was cut short on a channel by Kick's rate limit now stays on the List marked "Unban incomplete" and can be retried with one click, instead of showing as removed in History. Only the team owner can delete the history.

Also in this version:
- Retrying an incomplete unban is available to the moderator who placed the ban and to team admins.
- Interrupted bans and unbans now resume after a server restart instead of getting stuck.
- Security and stability improvements in the extension and on the server.
```

## 0.22.2 inceleyici notu (Notes to Reviewer)

```text
Changes since 0.22.1: panel logic only (panel.js, i18n.js, notes.js). Bans whose removal failed on a channel for a temporary reason are shown on the List with a "Retry unban" button that calls the existing retry endpoint on our server; the "Delete history" button is shown only to the team owner.

background.js: the runtime message handler now accepts the "login" message only from this extension's own pages (sender.id equals runtime.id and sender.url starts with the extension's own URL); messages from content scripts or other origins are ignored. This only narrows what was already accepted.

No new permissions, no new content scripts, no new host access, no new data collection. The remaining changes in this release are on our server (source in server/ of the same repository) and do not change what the extension sends.

Build instructions: requires only Python 3.10+ (standard library, no dependencies). Unzip the source archive, then from its root run:
python3 tools/paketle.py --firefox
The package is written to dist/magnetosphere-0.22.2-firefox.zip.
```

## 0.22.3 sürüm notları (Release notes)

```text
Automatic cross-ban is no longer experimental. It is now on in every team; for bans to be carried over, a member has to turn on "My moderator permission can be used" in the Team tab, and the team owner can turn it off. Also includes 0.22.2: a ban whose removal was cut short by Kick's rate limit stays on the List and can be retried, and only the team owner can delete the history.
```

## 0.22.3 inceleyici notu (Notes to Reviewer)

```text
Changes since 0.22.2: text and layout only (panel.html, panel.css, i18n.js, notes.js): the "Experimental" label and note on the automatic cross-ban card are removed. No new permissions, no new content scripts, no new data collection.

Build instructions: requires only Python 3.10+ (standard library, no dependencies). Unzip the source archive, then from its root run:
python3 tools/paketle.py --firefox
The package is written to dist/magnetosphere-0.22.3-firefox.zip.
```
