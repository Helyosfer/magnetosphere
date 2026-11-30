# Chrome Web Store sayfası

Geliştirici panelindeki alanlara yapıştırılacak metinler ve yüklenecek görseller.
Paket: `python tools/paketle.py` → `dist/magnetosphere-<sürüm>.zip`

## Kısa açıklama (manifest `description`, en fazla 132 karakter)

Kick'te moderatörü olduğun tüm kanallarda bir kullanıcıyı tek seferde banla. Ban listeni istersen mod ekibinle paylaş.

## Ayrıntılı açıklama

Mağazadaki açıklama kutusu düz metin kabul eder; aşağıdaki metin olduğu gibi yapıştırılır.

```text
Magnetosphere, birden fazla Kick kanalında moderatörlük yapanlar için ortak bir ban listesidir.

Bir trolü ya da spam botunu her kanalda ayrı ayrı banlamana gerek yok. Kullanıcı adını bir kez yazman yeterli; Magnetosphere banı listendeki bütün kanallara uygular. Kimin kimi, ne zaman ve neden banladığı da kayda geçer.

Magnetosphere'i tek başına kullanabilir, kimseyi davet etmeden kendi ban listeni kurabilirsin. Ekiple kullandığında herkes aynı listeyi görür ve bir moderatörün attığı ban, ekibin bütün kanallarına uygulanır.

ÖZELLİKLER
• Çoklu kanalda ban: Tek işlemle bütün kanallarda kalıcı ban at ya da kullanıcıyı 10 dakika, 1 saat, 1 gün veya 7 gün uzaklaştır.
• Toplu ban: Kullanıcı adlarını yapıştır ya da .txt, .csv veya .json dosyasından yükle (tek seferde 6.000 ada kadar).
• Arka planda işlem: Uzun listeler sunucuda işlenmeye devam eder; paneli, hatta tarayıcıyı kapatsan bile.
• Liste ve geçmiş: Liste'de kalıcı banları ve süren uzaklaştırmaları, Geçmiş'te kaldırılan banları ve süresi dolan uzaklaştırmaları gör. Her banı kimin, ne zaman ve neden attığı, hangi kanallarda uygulandığı kayıtlıdır.
• Yeniden deneme: Bir kanalda uygulanamayan banı tek tıkla tekrar dene.
• Tüm kanallarda geri alma: Bir banı tek tıkla bütün kanallardan kaldır.
• Adıyla ban kaldırma: Kullanıcı adını yaz, banı bütün kanallardan kaldır. Kick'te elle ya da Magnetosphere'den önce atılmış banlar da kalkar.
• Sağ tıkla banla: kick.com'da sohbette kullanıcının kartını aç, adına sağ tıkla ve "Ekibin tüm kanallarında banla"yı seç. Panel o adla açılır.
• Ekip rolleri: Sahip, yönetici, moderatör ve izleyici rolleriyle kimin neyi yapabileceğini belirle.

NASIL BAŞLANIR?
1. Uzantıyı ekle ve Kick hesabınla giriş yap.
2. "Tek başıma başla"ya tıkla ya da seni davet eden ekibin kodunu gir.
3. Moderatörü olduğun kanalları ekle. Artık hepsindeki banları tek yerden yönetebilirsin.

GÜVENLİK VE GİZLİLİK
• Şifren sende kalır: Giriş Kick'in kendi sayfasında yapılır; uzantı Kick şifreni görmez.
• Resmî API: Banlar Kick'in resmî API'si üzerinden ve senin moderatör yetkinle atılır. Moderatörü olmadığın bir kanalda banın uygulanması için o kanalın yayıncısının yetkisini ekiple paylaşmış olması gerekir.
• Karar yayıncıda: Yayıncıysan ekibin senin yetkinle ban atıp atamayacağına yalnızca sen karar verirsin. Bu paylaşım herkes için kapalı başlar.
• Verilerin şifreli: Kick erişim anahtarların ve ekip davet kodları sunucuda şifreli saklanır; uzantıyla sunucu arasındaki bağlantı her zaman şifrelidir (HTTPS).
• Yapay zekâ destekli güvenlik: Sunucu altyapısı, veritabanı ve kod, siber güvenlik odaklı yapay zekâ modelleri desteğiyle denetlenir ve güncellenir; bulunan açıklar yeni sürümlerde kapatılır.
• Gereksiz erişim yok: Uzantı ziyaret ettiğin sitelere kod eklemez ve gezinme geçmişini okumaz.
• Spam'e karşı kanal olayları: Ekibe eklenen kanalların sohbet ve ban olayları, spam ve kötüye kullanımla mücadele için Kick'in resmî sistemi üzerinden alınır. Sohbet mesajları 14 gün sonra silinir; ayrıntılar gizlilik politikasında.
• Hesap silme: Hesabını ve verilerini istediğin an panelden silebilirsin.
• Açık kaynak: Magnetosphere GPL-3.0 lisansıyla yayımlanır. Kaynak kodu: https://github.com/Helyosfer/magnetosphere

YENİLİKLER (0.15.4)
• Gizlilik politikası güncellendi ve daha ayrıntılı hale getirildi.
• Ekip kanallarındaki spam ve bot saldırılarını daha iyi tanımak için altyapı iyileştirmeleri yapıldı.
• Hesap silme işlemi, kanal kayıtlarındaki moderatör bilgilerini de kapsayacak şekilde genişletildi.

DESTEK VE GERİ BİLDİRİM
Soru, sorun ve önerilerin için: destek@helyosfer.me

Magnetosphere bağımsız bir projedir; Kick ile bağlantılı değildir ve Kick tarafından onaylanmamıştır.
```

## Ayrıntılı açıklama, diğer diller

Her dilin açıklama kutusuna olduğu gibi yapıştırılır. Metinler Türkçedekiyle aynı iddiaları taşır; birinde
değişiklik yapılırsa hepsi birlikte güncellenmeli. Düğme ve menü adları uzantının o dildeki metinleriyle aynıdır.
Model ya da erişim programı adı bilerek geçmez.

### English

```text
Magnetosphere is a shared ban list for people who moderate more than one Kick channel.

No need to ban a troll or spam bot on every channel one by one. Type the username once and Magnetosphere applies the ban to every channel on your list. Who banned whom, when and why is recorded too.

You can use Magnetosphere on your own and set up your ban list without inviting anyone. With a team, everyone sees the same list, and a ban placed by one moderator is applied to all of the team's channels.

FEATURES
• Ban across channels: Ban permanently on every channel in one go, or time a user out for 10 minutes, 1 hour, 1 day or 7 days.
• Bulk ban: Paste usernames or upload them from a .txt, .csv or .json file (up to 6,000 names at once).
• Runs in the background: Long lists keep being processed on the server, even if you close the panel or the browser.
• List and history: See permanent bans and active timeouts under List, and removed bans and ended timeouts under History. Who placed each ban, when, why and on which channels is recorded.
• Retry: Retry a ban that couldn't be applied on a channel with one click.
• Undo everywhere: Remove a ban from every channel with one click.
• Unban by name: Type a username to lift the ban on every channel. Bans placed manually on Kick or before Magnetosphere are lifted too.
• Right-click to ban: On kick.com, open the user's card in chat, right-click their name and choose "Ban on all team channels". The panel opens with that name.
• Team roles: Decide who can do what with owner, admin, moderator and viewer roles.

HOW TO START
1. Add the extension and sign in with your Kick account.
2. Click "Start on my own", or enter the code of the team that invited you.
3. Add the channels you moderate. You can now manage bans on all of them from one place.

SECURITY AND PRIVACY
• Your password stays with you: You sign in on Kick's own page; the extension never sees your Kick password.
• Official API: Bans are placed through Kick's official API, with your own moderator permissions. For a ban to apply on a channel where you're not a moderator, that channel's streamer must have shared their permission with the team.
• The streamer decides: If you're a streamer, only you decide whether the team can ban with your permission. This sharing is off for everyone by default.
• Your data is encrypted: Your Kick access tokens and team invite codes are stored encrypted on the server, and the connection between the extension and the server is always encrypted (HTTPS).
• AI-assisted security: The server infrastructure, database and code are audited and updated with the help of cybersecurity-focused AI models; vulnerabilities that are found are fixed in new releases.
• No unnecessary access: The extension doesn't inject code into the sites you visit and doesn't read your browsing history.
• Channel events against spam: Chat and ban events from channels added to a team are received through Kick's official system to fight spam and abuse. Chat messages are deleted after 14 days; see the privacy policy for details.
• Account deletion: You can delete your account and data from the panel at any time.
• Open source: Magnetosphere is released under the GPL-3.0 license. Source code: https://github.com/Helyosfer/magnetosphere

WHAT'S NEW (0.15.4)
• The privacy policy has been updated and made more detailed.
• Infrastructure improvements to better recognise spam and bot attacks in team channels.
• Account deletion now also removes moderator details from channel records.

SUPPORT AND FEEDBACK
For questions, problems and suggestions: destek@helyosfer.me

Magnetosphere is an independent project; it is not affiliated with or endorsed by Kick.
```

### Español

```text
Magnetosphere es una lista de baneos compartida para quienes moderan más de un canal de Kick.

No hace falta banear a un troll o a un bot de spam canal por canal. Escribe el nombre de usuario una vez y Magnetosphere aplica el baneo en todos los canales de tu lista. También queda registrado quién baneó a quién, cuándo y por qué.

Puedes usar Magnetosphere por tu cuenta y crear tu lista de baneos sin invitar a nadie. En equipo, todos ven la misma lista y el baneo que aplica un moderador se aplica en todos los canales del equipo.

FUNCIONES
• Baneo en varios canales: Banea de forma permanente en todos los canales con una sola acción, o suspende a un usuario 10 minutos, 1 hora, 1 día o 7 días.
• Baneo masivo: Pega nombres de usuario o súbelos desde un archivo .txt, .csv o .json (hasta 6000 nombres a la vez).
• En segundo plano: Las listas largas se siguen procesando en el servidor aunque cierres el panel o incluso el navegador.
• Lista e historial: En Lista ves los baneos permanentes y las suspensiones activas; en Historial, los baneos quitados y las suspensiones terminadas. Queda registrado quién aplicó cada baneo, cuándo, por qué y en qué canales.
• Reintentar: Vuelve a intentar con un clic un baneo que no se pudo aplicar en un canal.
• Deshacer en todos los canales: Quita un baneo de todos los canales con un clic.
• Desbanear por nombre: Escribe el nombre de usuario y quita el baneo en todos los canales. También se quitan los baneos aplicados a mano en Kick o antes de Magnetosphere.
• Banear con clic derecho: En kick.com, abre la tarjeta del usuario en el chat, haz clic derecho en su nombre y elige "Banear en todos los canales del equipo". El panel se abre con ese nombre.
• Roles del equipo: Define quién puede hacer qué con los roles de propietario, administrador, moderador y espectador.

CÓMO EMPEZAR
1. Agrega la extensión e inicia sesión con tu cuenta de Kick.
2. Haz clic en "Empezar por mi cuenta" o introduce el código del equipo que te invitó.
3. Agrega los canales que moderas. Ya puedes gestionar los baneos de todos desde un solo lugar.

SEGURIDAD Y PRIVACIDAD
• Tu contraseña es solo tuya: Inicias sesión en la propia página de Kick; la extensión nunca ve tu contraseña de Kick.
• API oficial: Los baneos se aplican a través de la API oficial de Kick y con tus propios permisos de moderador. Para que un baneo se aplique en un canal donde no eres moderador, el streamer de ese canal debe haber compartido su permiso con el equipo.
• Decide el streamer: Si eres streamer, solo tú decides si el equipo puede banear con tu permiso. Esta opción viene desactivada para todos.
• Tus datos, cifrados: Tus tokens de acceso de Kick y los códigos de invitación del equipo se guardan cifrados en el servidor, y la conexión entre la extensión y el servidor siempre está cifrada (HTTPS).
• Seguridad con apoyo de IA: La infraestructura del servidor, la base de datos y el código se auditan y actualizan con el apoyo de modelos de IA especializados en ciberseguridad; las vulnerabilidades encontradas se corrigen en nuevas versiones.
• Sin accesos innecesarios: La extensión no inserta código en los sitios que visitas ni lee tu historial de navegación.
• Eventos del canal contra el spam: Los eventos de chat y baneo de los canales añadidos a un equipo se reciben a través del sistema oficial de Kick para combatir el spam y el abuso. Los mensajes del chat se eliminan a los 14 días; más detalles en la política de privacidad.
• Eliminación de la cuenta: Puedes eliminar tu cuenta y tus datos desde el panel cuando quieras.
• Código abierto: Magnetosphere se publica bajo la licencia GPL-3.0. Código fuente: https://github.com/Helyosfer/magnetosphere

NOVEDADES (0.15.4)
• La política de privacidad se ha actualizado y ahora es más detallada.
• Mejoras de infraestructura para reconocer mejor los ataques de spam y bots en los canales del equipo.
• Al eliminar la cuenta, ahora también se eliminan los datos del moderador de los registros de los canales.

SOPORTE Y COMENTARIOS
Para preguntas, problemas y sugerencias: destek@helyosfer.me

Magnetosphere es un proyecto independiente; no está vinculado a Kick ni cuenta con su aprobación.
```

### Português (Brasil)

```text
O Magnetosphere é uma lista de bans compartilhada para quem modera mais de um canal na Kick.

Não precisa banir um troll ou bot de spam canal por canal. Digite o nome de usuário uma vez e o Magnetosphere aplica o ban em todos os canais da sua lista. Também fica registrado quem baniu quem, quando e por quê.

Você pode usar o Magnetosphere sozinho e montar sua lista de bans sem convidar ninguém. Em equipe, todos veem a mesma lista, e o ban aplicado por um moderador vale em todos os canais da equipe.

RECURSOS
• Ban em vários canais: Bana permanentemente em todos os canais de uma vez, ou dê timeout de 10 minutos, 1 hora, 1 dia ou 7 dias.
• Ban em massa: Cole nomes de usuário ou envie de um arquivo .txt, .csv ou .json (até 6.000 nomes de uma vez).
• Em segundo plano: Listas longas continuam sendo processadas no servidor, mesmo se você fechar o painel ou o navegador.
• Lista e histórico: Em Lista você vê os bans permanentes e os timeouts ativos; em Histórico, os bans removidos e os timeouts encerrados. Fica registrado quem aplicou cada ban, quando, por quê e em quais canais.
• Tentar de novo: Tente de novo com um clique um ban que não pôde ser aplicado em um canal.
• Desfazer em todos os canais: Remova um ban de todos os canais com um clique.
• Desbanir pelo nome: Digite o nome de usuário e remova o ban de todos os canais. Bans aplicados manualmente na Kick ou antes do Magnetosphere também são removidos.
• Banir com o botão direito: Na kick.com, abra o cartão do usuário no chat, clique com o botão direito no nome dele e escolha "Banir em todos os canais da equipe". O painel abre com esse nome.
• Funções da equipe: Defina quem pode fazer o quê com as funções de dono, administrador, moderador e espectador.

COMO COMEÇAR
1. Adicione a extensão e entre com sua conta da Kick.
2. Clique em "Começar sozinho" ou digite o código da equipe que te convidou.
3. Adicione os canais que você modera. Agora você gerencia os bans de todos em um só lugar.

SEGURANÇA E PRIVACIDADE
• Sua senha fica com você: O login é feito na própria página da Kick; a extensão nunca vê sua senha da Kick.
• API oficial: Os bans são aplicados pela API oficial da Kick, com as suas próprias permissões de moderador. Para que um ban valha em um canal onde você não é moderador, o streamer desse canal precisa ter compartilhado a permissão dele com a equipe.
• Quem decide é o streamer: Se você é streamer, só você decide se a equipe pode banir com a sua permissão. Esse compartilhamento vem desativado para todos.
• Seus dados criptografados: Seus tokens de acesso da Kick e os códigos de convite da equipe ficam criptografados no servidor, e a conexão entre a extensão e o servidor é sempre criptografada (HTTPS).
• Segurança com apoio de IA: A infraestrutura do servidor, o banco de dados e o código são auditados e atualizados com o apoio de modelos de IA focados em cibersegurança; as vulnerabilidades encontradas são corrigidas em novas versões.
• Sem acessos desnecessários: A extensão não insere código nos sites que você visita e não lê seu histórico de navegação.
• Eventos do canal contra spam: Os eventos de chat e de ban dos canais adicionados a uma equipe são recebidos pelo sistema oficial da Kick para combater spam e abuso. As mensagens do chat são excluídas após 14 dias; detalhes na política de privacidade.
• Exclusão da conta: Você pode excluir sua conta e seus dados pelo painel quando quiser.
• Código aberto: O Magnetosphere é publicado sob a licença GPL-3.0. Código-fonte: https://github.com/Helyosfer/magnetosphere

NOVIDADES (0.15.4)
• A política de privacidade foi atualizada e ficou mais detalhada.
• Melhorias de infraestrutura para reconhecer melhor ataques de spam e bots nos canais da equipe.
• A exclusão da conta agora também remove os dados do moderador dos registros dos canais.

SUPORTE E FEEDBACK
Para dúvidas, problemas e sugestões: destek@helyosfer.me

O Magnetosphere é um projeto independente; não tem vínculo com a Kick nem é aprovado por ela.
```

### العربية

```text
Magnetosphere قائمة حظر مشتركة لمن يشرف على أكثر من قناة في Kick.

لا حاجة لحظر المتصيّد أو روبوت الرسائل المزعجة في كل قناة على حدة. اكتب اسم المستخدم مرة واحدة، وسيطبّق Magnetosphere الحظر على كل القنوات في قائمتك. ويُسجَّل أيضًا من حظر من، ومتى، ولماذا.

يمكنك استخدام Magnetosphere بمفردك وإنشاء قائمة الحظر الخاصة بك دون دعوة أحد. وعند العمل ضمن فريق، يرى الجميع القائمة نفسها، ويُطبَّق الحظر الذي يضعه أي مشرف على كل قنوات الفريق.

الميزات
• الحظر في عدة قنوات: احظر بشكل دائم في كل القنوات بخطوة واحدة، أو أوقف المستخدم مؤقتًا لمدة 10 دقائق أو ساعة أو يوم أو 7 أيام.
• الحظر الجماعي: الصق أسماء المستخدمين أو ارفعها من ملف ‎.txt أو ‎.csv أو ‎.json (حتى 6000 اسم دفعة واحدة).
• المعالجة في الخلفية: تستمر معالجة القوائم الطويلة على الخادم حتى لو أغلقت اللوحة أو المتصفح.
• القائمة والسجل: في "القائمة" ترى الحظر الدائم والإيقافات الجارية، وفي "السجل" الحظر المرفوع والإيقافات المنتهية. ويُسجَّل من وضع كل حظر ومتى ولماذا وفي أي القنوات.
• إعادة المحاولة: أعد بنقرة واحدة محاولة حظر تعذّر تطبيقه في قناة.
• الإلغاء في كل القنوات: ارفع الحظر من كل القنوات بنقرة واحدة.
• رفع الحظر بالاسم: اكتب اسم المستخدم لرفع الحظر من كل القنوات، بما في ذلك الحظر الذي وُضع يدويًا في Kick أو قبل Magnetosphere.
• الحظر بالنقر الأيمن: في kick.com افتح بطاقة المستخدم في الدردشة، وانقر بزر الفأرة الأيمن على اسمه واختر "حظر في كل قنوات الفريق". تُفتح اللوحة بهذا الاسم.
• أدوار الفريق: حدّد من يستطيع فعل ماذا عبر أدوار المالك والمسؤول والمشرف والمشاهد.

كيف تبدأ
1. أضف الإضافة وسجّل الدخول بحساب Kick.
2. انقر على "ابدأ بمفردي" أو أدخل رمز الفريق الذي دعاك.
3. أضف القنوات التي تشرف عليها، وأدِر الحظر فيها كلها من مكان واحد.

الأمان والخصوصية
• كلمة مرورك تبقى لك: يتم تسجيل الدخول في صفحة Kick نفسها، ولا ترى الإضافة كلمة مرور Kick الخاصة بك أبدًا.
• واجهة برمجية رسمية: يُطبَّق الحظر عبر واجهة Kick البرمجية الرسمية وبصلاحيات الإشراف الخاصة بك. ولكي يُطبَّق الحظر في قناة لست مشرفًا فيها، يجب أن يكون صاحب تلك القناة قد شارك صلاحيته مع الفريق.
• القرار لصاحب القناة: إذا كنت صاحب قناة، فأنت وحدك من يقرر ما إذا كان الفريق يستطيع الحظر بصلاحيتك. هذه المشاركة معطّلة افتراضيًا للجميع.
• بياناتك مشفّرة: تُخزَّن رموز الوصول إلى Kick ورموز دعوة الفريق مشفّرةً على الخادم، والاتصال بين الإضافة والخادم مشفّر دائمًا (HTTPS).
• أمان بمساعدة الذكاء الاصطناعي: تُدقَّق البنية التحتية للخادم وقاعدة البيانات والشيفرة وتُحدَّث بمساعدة نماذج ذكاء اصطناعي متخصصة في الأمن السيبراني، وتُصلَح الثغرات المكتشفة في الإصدارات الجديدة.
• لا وصول غير ضروري: لا تضيف الإضافة شيفرة إلى المواقع التي تزورها ولا تقرأ سجل التصفح.
• أحداث القنوات لمكافحة الرسائل المزعجة: تُستقبَل أحداث الدردشة والحظر في القنوات المضافة إلى الفريق عبر نظام Kick الرسمي لمكافحة الرسائل المزعجة وإساءة الاستخدام. تُحذف رسائل الدردشة بعد 14 يومًا، والتفاصيل في سياسة الخصوصية.
• حذف الحساب: يمكنك حذف حسابك وبياناتك من اللوحة في أي وقت.
• مفتوح المصدر: يُنشر Magnetosphere بترخيص GPL-3.0. الشيفرة المصدرية: https://github.com/Helyosfer/magnetosphere

الجديد (0.15.4)
• تم تحديث سياسة الخصوصية وأصبحت أكثر تفصيلًا.
• تحسينات في البنية التحتية للتعرّف بشكل أفضل على هجمات الرسائل المزعجة والروبوتات في قنوات الفريق.
• حذف الحساب يزيل الآن أيضًا بيانات المشرف من سجلات القنوات.

الدعم والملاحظات
للأسئلة والمشكلات والاقتراحات: destek@helyosfer.me

Magnetosphere مشروع مستقل، وليس مرتبطًا بـ Kick ولا معتمدًا منها.
```

### Deutsch

```text
Magnetosphere ist eine gemeinsame Bannliste für alle, die mehr als einen Kick-Kanal moderieren.

Du musst einen Troll oder Spam-Bot nicht in jedem Kanal einzeln bannen. Gib den Nutzernamen einmal ein, und Magnetosphere wendet den Bann in allen Kanälen deiner Liste an. Wer wen wann und warum gebannt hat, wird ebenfalls festgehalten.

Du kannst Magnetosphere allein nutzen und deine Bannliste anlegen, ohne jemanden einzuladen. Im Team sehen alle dieselbe Liste, und der Bann eines Moderators gilt in allen Kanälen des Teams.

FUNKTIONEN
• Bann in mehreren Kanälen: Banne mit einem Schritt dauerhaft in allen Kanälen oder schließe einen Nutzer für 10 Minuten, 1 Stunde, 1 Tag oder 7 Tage aus.
• Massenbann: Füge Nutzernamen ein oder lade sie aus einer .txt-, .csv- oder .json-Datei hoch (bis zu 6.000 Namen auf einmal).
• Im Hintergrund: Lange Listen werden auf dem Server weiterverarbeitet, auch wenn du das Panel oder sogar den Browser schließt.
• Liste und Verlauf: Unter Liste siehst du dauerhafte Banns und laufende Timeouts, unter Verlauf aufgehobene Banns und abgelaufene Timeouts. Wer jeden Bann wann, warum und in welchen Kanälen vergeben hat, ist festgehalten.
• Erneut versuchen: Versuche einen Bann, der in einem Kanal nicht angewendet werden konnte, mit einem Klick erneut.
• Überall rückgängig machen: Hebe einen Bann mit einem Klick in allen Kanälen auf.
• Entbannen per Name: Gib den Nutzernamen ein, um den Bann in allen Kanälen aufzuheben. Auch Banns, die manuell auf Kick oder vor Magnetosphere vergeben wurden, werden aufgehoben.
• Per Rechtsklick bannen: Öffne auf kick.com die Nutzerkarte im Chat, klicke mit der rechten Maustaste auf den Namen und wähle "In allen Teamkanälen bannen". Das Panel öffnet sich mit diesem Namen.
• Teamrollen: Lege mit den Rollen Inhaber, Admin, Moderator und Zuschauer fest, wer was darf.

SO GEHT'S LOS
1. Füge die Erweiterung hinzu und melde dich mit deinem Kick-Konto an.
2. Klicke auf "Allein starten" oder gib den Code des Teams ein, das dich eingeladen hat.
3. Füge die Kanäle hinzu, die du moderierst. Jetzt verwaltest du die Banns aller Kanäle an einem Ort.

SICHERHEIT UND DATENSCHUTZ
• Dein Passwort bleibt bei dir: Die Anmeldung erfolgt auf Kicks eigener Seite; die Erweiterung sieht dein Kick-Passwort nie.
• Offizielle API: Banns werden über Kicks offizielle API und mit deinen eigenen Moderatorrechten vergeben. Damit ein Bann in einem Kanal greift, in dem du kein Moderator bist, muss der Streamer dieses Kanals seine Berechtigung mit dem Team geteilt haben.
• Der Streamer entscheidet: Wenn du Streamer bist, entscheidest nur du, ob das Team mit deiner Berechtigung bannen darf. Diese Freigabe ist für alle standardmäßig aus.
• Deine Daten sind verschlüsselt: Deine Kick-Zugriffstoken und die Einladungscodes des Teams werden verschlüsselt auf dem Server gespeichert, und die Verbindung zwischen Erweiterung und Server ist immer verschlüsselt (HTTPS).
• KI-gestützte Sicherheit: Serverinfrastruktur, Datenbank und Code werden mit Unterstützung von auf Cybersicherheit spezialisierten KI-Modellen geprüft und aktualisiert; gefundene Schwachstellen werden in neuen Versionen behoben.
• Kein unnötiger Zugriff: Die Erweiterung fügt keinen Code in besuchte Websites ein und liest deinen Browserverlauf nicht.
• Kanalereignisse gegen Spam: Chat- und Bann-Ereignisse aus Kanälen, die einem Team hinzugefügt wurden, werden über Kicks offizielles System empfangen, um Spam und Missbrauch zu bekämpfen. Chatnachrichten werden nach 14 Tagen gelöscht; Details in der Datenschutzerklärung.
• Konto löschen: Du kannst dein Konto und deine Daten jederzeit im Panel löschen.
• Open Source: Magnetosphere steht unter der GPL-3.0-Lizenz. Quellcode: https://github.com/Helyosfer/magnetosphere

NEU IN 0.15.4
• Die Datenschutzerklärung wurde aktualisiert und ausführlicher gestaltet.
• Verbesserungen der Infrastruktur, um Spam- und Bot-Angriffe in Teamkanälen besser zu erkennen.
• Beim Löschen des Kontos werden jetzt auch Moderatorangaben aus Kanaldatensätzen entfernt.

SUPPORT UND FEEDBACK
Für Fragen, Probleme und Vorschläge: destek@helyosfer.me

Magnetosphere ist ein unabhängiges Projekt; es steht in keiner Verbindung zu Kick und wird nicht von Kick unterstützt.
```

### Français

```text
Magnetosphere est une liste de bans partagée pour celles et ceux qui modèrent plus d'une chaîne Kick.

Plus besoin de bannir un troll ou un bot de spam chaîne par chaîne. Saisis le nom d'utilisateur une seule fois et Magnetosphere applique le ban sur toutes les chaînes de ta liste. Qui a banni qui, quand et pourquoi est aussi enregistré.

Tu peux utiliser Magnetosphere seul et créer ta liste de bans sans inviter personne. En équipe, tout le monde voit la même liste et le ban posé par un modérateur s'applique sur toutes les chaînes de l'équipe.

FONCTIONNALITÉS
• Ban sur plusieurs chaînes : bannis définitivement sur toutes les chaînes en une seule action, ou exclus un utilisateur pendant 10 minutes, 1 heure, 1 jour ou 7 jours.
• Ban en masse : colle des noms d'utilisateur ou importe-les depuis un fichier .txt, .csv ou .json (jusqu'à 6 000 noms à la fois).
• En arrière-plan : les longues listes continuent d'être traitées sur le serveur, même si tu fermes le panneau ou le navigateur.
• Liste et historique : dans Liste, vois les bans définitifs et les exclusions en cours ; dans Historique, les bans levés et les exclusions terminées. Qui a posé chaque ban, quand, pourquoi et sur quelles chaînes est enregistré.
• Réessayer : relance en un clic un ban qui n'a pas pu être appliqué sur une chaîne.
• Annuler partout : lève un ban sur toutes les chaînes en un clic.
• Débannir par nom : saisis le nom d'utilisateur pour lever le ban sur toutes les chaînes. Les bans posés à la main sur Kick ou avant Magnetosphere sont aussi levés.
• Bannir d'un clic droit : sur kick.com, ouvre la carte de l'utilisateur dans le chat, fais un clic droit sur son nom et choisis « Bannir sur toutes les chaînes de l'équipe ». Le panneau s'ouvre avec ce nom.
• Rôles d'équipe : définis qui peut faire quoi avec les rôles propriétaire, administrateur, modérateur et spectateur.

POUR COMMENCER
1. Ajoute l'extension et connecte-toi avec ton compte Kick.
2. Clique sur « Commencer seul » ou saisis le code de l'équipe qui t'a invité.
3. Ajoute les chaînes que tu modères. Tu gères désormais leurs bans depuis un seul endroit.

SÉCURITÉ ET CONFIDENTIALITÉ
• Ton mot de passe reste à toi : la connexion se fait sur la page de Kick elle-même ; l'extension ne voit jamais ton mot de passe Kick.
• API officielle : les bans passent par l'API officielle de Kick, avec tes propres droits de modérateur. Pour qu'un ban s'applique sur une chaîne où tu n'es pas modérateur, le streamer de cette chaîne doit avoir partagé son autorisation avec l'équipe.
• Le streamer décide : si tu es streamer, toi seul décides si l'équipe peut bannir avec ton autorisation. Ce partage est désactivé par défaut pour tout le monde.
• Tes données sont chiffrées : tes jetons d'accès Kick et les codes d'invitation de l'équipe sont stockés chiffrés sur le serveur, et la connexion entre l'extension et le serveur est toujours chiffrée (HTTPS).
• Sécurité assistée par IA : l'infrastructure du serveur, la base de données et le code sont audités et mis à jour avec l'aide de modèles d'IA spécialisés en cybersécurité ; les failles trouvées sont corrigées dans les nouvelles versions.
• Aucun accès superflu : l'extension n'injecte pas de code dans les sites que tu visites et ne lit pas ton historique de navigation.
• Événements de chaîne contre le spam : les événements de chat et de ban des chaînes ajoutées à une équipe sont reçus via le système officiel de Kick pour lutter contre le spam et les abus. Les messages du chat sont supprimés après 14 jours ; détails dans la politique de confidentialité.
• Suppression du compte : tu peux supprimer ton compte et tes données depuis le panneau à tout moment.
• Open source : Magnetosphere est publié sous licence GPL-3.0. Code source : https://github.com/Helyosfer/magnetosphere

NOUVEAUTÉS (0.15.4)
• La politique de confidentialité a été mise à jour et rendue plus détaillée.
• Améliorations de l'infrastructure pour mieux reconnaître les attaques de spam et de bots dans les chaînes de l'équipe.
• La suppression du compte retire désormais aussi les informations du modérateur des registres des chaînes.

SUPPORT ET RETOURS
Pour toute question, tout problème ou toute suggestion : destek@helyosfer.me

Magnetosphere est un projet indépendant ; il n'est ni affilié à Kick ni approuvé par Kick.
```

### Русский

```text
Magnetosphere — общий бан-лист для тех, кто модерирует больше одного канала на Kick.

Не нужно банить тролля или спам-бота на каждом канале по отдельности. Введи никнейм один раз, и Magnetosphere применит бан на всех каналах из твоего списка. Кто, кого, когда и за что забанил — тоже сохраняется.

Magnetosphere можно использовать одному и вести свой бан-лист, никого не приглашая. В команде все видят один и тот же список, а бан, выданный одним модератором, действует на всех каналах команды.

ВОЗМОЖНОСТИ
• Бан на нескольких каналах: выдай перманентный бан на всех каналах одним действием или тайм-аут на 10 минут, 1 час, 1 день или 7 дней.
• Массовый бан: вставь никнеймы или загрузи их из файла .txt, .csv или .json (до 6000 имён за раз).
• В фоновом режиме: длинные списки продолжают обрабатываться на сервере, даже если закрыть панель или браузер.
• Список и история: в «Списке» — перманентные баны и действующие тайм-ауты, в «Истории» — снятые баны и истёкшие тайм-ауты. Сохраняется, кто выдал каждый бан, когда, за что и на каких каналах.
• Повтор: одним кликом повтори бан, который не удалось применить на каком-то канале.
• Отмена везде: сними бан со всех каналов одним кликом.
• Разбан по нику: введи никнейм и сними бан на всех каналах. Снимаются и баны, выданные вручную в Kick или до Magnetosphere.
• Бан через правый клик: на kick.com открой карточку пользователя в чате, кликни правой кнопкой по нику и выбери «Забанить на всех каналах команды». Панель откроется с этим ником.
• Роли в команде: определи, кто что может, с помощью ролей владельца, администратора, модератора и зрителя.

КАК НАЧАТЬ
1. Установи расширение и войди через аккаунт Kick.
2. Нажми «Начать одному» или введи код команды, которая тебя пригласила.
3. Добавь каналы, где ты модератор. Теперь баны на всех них управляются из одного места.

БЕЗОПАСНОСТЬ И КОНФИДЕНЦИАЛЬНОСТЬ
• Пароль остаётся у тебя: вход выполняется на странице самого Kick; расширение никогда не видит твой пароль от Kick.
• Официальный API: баны выдаются через официальный API Kick и с твоими собственными правами модератора. Чтобы бан сработал на канале, где ты не модератор, стример этого канала должен открыть команде доступ к своим правам.
• Решает стример: если ты стример, только ты решаешь, может ли команда банить с твоими правами. По умолчанию этот доступ выключен у всех.
• Данные зашифрованы: твои токены доступа Kick и коды приглашения команды хранятся на сервере в зашифрованном виде, а соединение между расширением и сервером всегда зашифровано (HTTPS).
• Безопасность с помощью ИИ: серверная инфраструктура, база данных и код проверяются и обновляются с помощью ИИ-моделей, специализирующихся на кибербезопасности; найденные уязвимости исправляются в новых версиях.
• Никакого лишнего доступа: расширение не внедряет код на посещаемые сайты и не читает историю браузера.
• События каналов против спама: события чата и банов на каналах, добавленных в команду, поступают через официальную систему Kick для борьбы со спамом и злоупотреблениями. Сообщения чата удаляются через 14 дней; подробности в политике конфиденциальности.
• Удаление аккаунта: ты можешь в любой момент удалить свой аккаунт и данные из панели.
• Открытый исходный код: Magnetosphere распространяется по лицензии GPL-3.0. Исходный код: https://github.com/Helyosfer/magnetosphere

ЧТО НОВОГО (0.15.4)
• Политика конфиденциальности обновлена и стала подробнее.
• Улучшения инфраструктуры для лучшего распознавания спама и атак ботов на каналах команды.
• При удалении аккаунта теперь также удаляются данные модератора из записей каналов.

ПОДДЕРЖКА И ОБРАТНАЯ СВЯЗЬ
Вопросы, проблемы и предложения: destek@helyosfer.me

Magnetosphere — независимый проект; он не связан с Kick и не одобрен Kick.
```

### Bahasa Indonesia

```text
Magnetosphere adalah daftar ban bersama untuk kamu yang memoderasi lebih dari satu channel Kick.

Tidak perlu memberi ban ke troll atau bot spam di tiap channel satu per satu. Tulis username sekali, dan Magnetosphere menerapkan ban di semua channel dalam daftarmu. Siapa memberi ban ke siapa, kapan, dan kenapa juga tercatat.

Kamu bisa memakai Magnetosphere sendiri dan membuat daftar ban tanpa mengundang siapa pun. Bersama tim, semua orang melihat daftar yang sama, dan ban dari satu moderator berlaku di semua channel tim.

FITUR
• Ban di banyak channel: Beri ban permanen di semua channel dalam satu langkah, atau timeout pengguna selama 10 menit, 1 jam, 1 hari, atau 7 hari.
• Ban massal: Tempel username atau unggah dari file .txt, .csv, atau .json (hingga 6.000 nama sekaligus).
• Berjalan di latar belakang: Daftar panjang tetap diproses di server meskipun kamu menutup panel, bahkan browser.
• Daftar dan riwayat: Di Daftar, lihat ban permanen dan timeout yang berjalan; di Riwayat, ban yang dicabut dan timeout yang berakhir. Siapa yang memberi tiap ban, kapan, kenapa, dan di channel mana tercatat.
• Coba lagi: Coba lagi dengan satu klik ban yang gagal diterapkan di suatu channel.
• Batalkan di semua channel: Cabut ban dari semua channel dengan satu klik.
• Cabut ban lewat nama: Tulis username untuk mencabut ban di semua channel. Ban yang diberikan manual di Kick atau sebelum Magnetosphere juga dicabut.
• Ban dengan klik kanan: Di kick.com, buka kartu pengguna di chat, klik kanan namanya, lalu pilih "Ban di semua channel tim". Panel terbuka dengan nama itu.
• Peran tim: Atur siapa boleh melakukan apa dengan peran pemilik, admin, moderator, dan penonton.

CARA MULAI
1. Tambahkan ekstensi dan masuk dengan akun Kick-mu.
2. Klik "Mulai sendiri" atau masukkan kode tim yang mengundangmu.
3. Tambahkan channel yang kamu moderasi. Sekarang kamu bisa mengelola ban di semuanya dari satu tempat.

KEAMANAN DAN PRIVASI
• Kata sandimu tetap milikmu: Login dilakukan di halaman Kick sendiri; ekstensi tidak pernah melihat kata sandi Kick-mu.
• API resmi: Ban diberikan lewat API resmi Kick dengan izin moderatormu sendiri. Agar ban berlaku di channel tempat kamu bukan moderator, streamer channel itu harus sudah membagikan izinnya ke tim.
• Streamer yang memutuskan: Kalau kamu streamer, hanya kamu yang memutuskan apakah tim boleh memberi ban dengan izinmu. Berbagi izin ini nonaktif untuk semua orang secara bawaan.
• Datamu terenkripsi: Token akses Kick-mu dan kode undangan tim disimpan terenkripsi di server, dan koneksi antara ekstensi dan server selalu terenkripsi (HTTPS).
• Keamanan berbantuan AI: Infrastruktur server, database, dan kode diaudit dan diperbarui dengan bantuan model AI yang berfokus pada keamanan siber; celah yang ditemukan diperbaiki di versi baru.
• Tanpa akses berlebih: Ekstensi tidak menyisipkan kode ke situs yang kamu kunjungi dan tidak membaca riwayat penjelajahanmu.
• Event channel melawan spam: Event chat dan ban dari channel yang ditambahkan ke tim diterima lewat sistem resmi Kick untuk melawan spam dan penyalahgunaan. Pesan chat dihapus setelah 14 hari; detailnya ada di kebijakan privasi.
• Hapus akun: Kamu bisa menghapus akun dan datamu dari panel kapan saja.
• Sumber terbuka: Magnetosphere dirilis dengan lisensi GPL-3.0. Kode sumber: https://github.com/Helyosfer/magnetosphere

YANG BARU (0.15.4)
• Kebijakan privasi diperbarui dan dibuat lebih rinci.
• Peningkatan infrastruktur untuk lebih mengenali serangan spam dan bot di channel tim.
• Penghapusan akun kini juga menghapus data moderator dari catatan channel.

DUKUNGAN DAN MASUKAN
Untuk pertanyaan, masalah, dan saran: destek@helyosfer.me

Magnetosphere adalah proyek independen; tidak berafiliasi dengan Kick dan tidak didukung oleh Kick.
```

## Görseller

| Alan | Dosya | Boyut |
| --- | --- | --- |
| Ekran görüntüsü 1 | `ekran-1-banla.png` | 1280×800 |
| Ekran görüntüsü 2 | `ekran-2-liste.png` | 1280×800 |
| Ekran görüntüsü 3 | `ekran-3-sira.png` | 1280×800 |
| Ekran görüntüsü 4 | `ekran-4-ekip.png` | 1280×800 |
| Ekran görüntüsü 5 | `ekran-5-sagtik.png` | 1280×800 |
| Küçük tanıtım kutusu | `tanitim-kucuk-440x280.png` | 440×280 |
| Büyük tanıtım kutusu (isteğe bağlı) | `tanitim-buyuk-1400x560.png` | 1400×560 |

### Diğer dillerin görselleri (`en/`, `es/`, `pt/`, `ar/`)

Geliştirici panelinde dil seçilip o dilin klasöründeki görseller yüklenir: English → `en/`, Español → `es/`,
Português (Brasil) → `pt/`, العربية → `ar/`. Panel o dilin arayüzüyle, örnek veriyle çekilir; Arapça
görsellerde sahne aynalanır (metin sağda, panel solda).

Yeniden üretmek için: `python tools/magaza_gorselleri.py` (Chromium gerekir). Varsayılan olarak dört dili
birden üretir; tek dil için `python tools/magaza_gorselleri.py es`, Türkçeler için `tr` verilir.

Her klasörde aynı adlı yedi dosya var:

| Alan | Dosya | Boyut |
| --- | --- | --- |
| Ekran görüntüsü 1 | `screenshot-1-ban.png` | 1280×800 |
| Ekran görüntüsü 2 | `screenshot-2-list.png` | 1280×800 |
| Ekran görüntüsü 3 | `screenshot-3-queue.png` | 1280×800 |
| Ekran görüntüsü 4 | `screenshot-4-team.png` | 1280×800 |
| Ekran görüntüsü 5 | `screenshot-5-right-click.png` | 1280×800 |
| Küçük tanıtım kutusu | `promo-small-440x280.png` | 440×280 |
| Büyük tanıtım kutusu (isteğe bağlı) | `promo-marquee-1400x560.png` | 1400×560 |

## Paneldeki diğer alanlar

- Web sitesi: https://github.com/Helyosfer/magnetosphere
- Destek URL'si: https://github.com/Helyosfer/magnetosphere/issues
- Gizlilik politikası: https://magnetosphere.helyosfer.me/privacy
