// Sürüm notları: zilin altındaki Yenilikler sekmesinde görünür, panelin üstünde çıkmaz.
// En yeni sürüm en üstte. Her madde [başlık, açıklama]; beta: Deneysel etiketi alan maddelerin sırası.
// Yeni sürümde buraya bir kayıt eklenir; kullanıcı açana kadar zilde nokta yanar.
const RELEASE_NOTES = [
  {
    version: "0.22.3",
    date: "2026-12-09",
    items: {
      tr: [
        ["Otomatik çapraz ban artık deneysel değil", "Ekip sekmesindeki otomatik çapraz ban kalıcı bir özellik oldu. Artık her ekipte açık gelir; banların taşınması için bir üyenin Ekip sekmesinden “Benim moderatör yetkim kullanılabilir”i açması gerekir. İstemeyen ekip sahibi kapatabilir."],
      ],
      en: [
        ["Automatic cross-ban is no longer experimental", "Automatic cross-ban in the Team tab is now a regular feature. It is now on in every team; for bans to be carried over, a member has to turn on “My moderator permission can be used”. Team owners who don't want it can turn it off."],
      ],
      de: [
        ["Automatischer Kreuzbann nicht mehr experimentell", "Der automatische Kreuzbann im Tab Team ist jetzt eine reguläre Funktion. Er ist jetzt in jedem Team an; damit Banns übertragen werden, muss ein Mitglied “Meine Moderatorrechte dürfen genutzt werden” einschalten. Der Teambesitzer kann ihn ausschalten."],
      ],
      es: [
        ["El baneo cruzado automático ya no es experimental", "El baneo cruzado automático de la pestaña Equipo ya es una función estable. Ahora viene activado en todos los equipos; para que los bans se trasladen, un miembro tiene que activar “Se puede usar mi permiso de moderador”. El dueño del equipo puede desactivarlo."],
      ],
      fr: [
        ["Le ban croisé automatique n'est plus expérimental", "Le ban croisé automatique de l'onglet Équipe est désormais une fonctionnalité à part entière. Il est désormais activé dans chaque équipe ; pour que les bans soient reportés, un membre doit activer « Mes droits de modérateur peuvent être utilisés ». Le propriétaire de l'équipe peut le désactiver."],
      ],
      id: [
        ["Ban silang otomatis tidak lagi eksperimental", "Ban silang otomatis di tab Tim kini menjadi fitur tetap. Kini aktif di setiap tim; agar ban ikut diterapkan, seorang anggota harus mengaktifkan “Izin moderatorku boleh dipakai”. Pemilik tim bisa mematikannya."],
      ],
      pt: [
        ["O ban cruzado automático não é mais experimental", "O ban cruzado automático da aba Equipe agora é um recurso definitivo. Agora vem ligado em todas as equipes; para os bans serem levados aos outros canais, um membro precisa ativar “Minha permissão de moderador pode ser usada”. O dono da equipe pode desligar."],
      ],
      ru: [
        ["Автоматический кросс-бан больше не экспериментальный", "Автоматический кросс-бан на вкладке «Команда» стал обычной функцией. Теперь он включён в каждой команде; чтобы баны переносились, участник должен включить «Мои права модератора можно использовать». Владелец команды может его выключить."],
      ],
      ar: [
        ["الحظر المتبادل التلقائي لم يعد تجريبيًا", "أصبح الحظر المتبادل التلقائي في تبويب الفريق ميزة ثابتة. وأصبح مفعّلًا في كل فريق؛ ولكي يُنقل الحظر يجب أن يفعّل أحد الأعضاء “يمكن استخدام صلاحية الإشراف الخاصة بي”. ويمكن لمالك الفريق إيقافه."],
      ],
    },
  },
  {
    version: "0.22.2",
    date: "2026-12-08",
    items: {
      tr: [
        ["Yarım kalan ban kaldırmaları", "Kick'in istek sınırı yüzünden bir kanalda kaldırılamayan ban artık Geçmiş'e düşmez; Liste'de kalır ve tek tıkla yeniden denenir. Geçmişi yalnızca ekip sahibi silebilir."],
      ],
      en: [
        ["Stalled unbans", "A ban that couldn't be lifted on a channel because of Kick's rate limit no longer drops into History; it stays on the List and can be retried with one click. Only the team owner can delete the history."],
      ],
      de: [
        ["Hängengebliebene Entbannungen", "Ein Bann, der wegen Kicks Anfragelimit in einem Kanal nicht aufgehoben werden konnte, landet nicht mehr im Verlauf; er bleibt in der Liste und lässt sich mit einem Klick erneut versuchen. Den Verlauf kann nur der Teambesitzer löschen."],
      ],
      es: [
        ["Desbaneos a medias", "Un baneo que no se pudo quitar en un canal por el límite de solicitudes de Kick ya no pasa al Historial; queda en la Lista y se puede reintentar con un clic. Solo el dueño del equipo puede borrar el historial."],
      ],
      fr: [
        ["Débannissements incomplets", "Un ban qui n'a pas pu être levé sur une chaîne à cause de la limite de requêtes de Kick ne passe plus dans l'Historique ; il reste dans la Liste et peut être réessayé en un clic. Seul le propriétaire de l'équipe peut supprimer l'historique."],
      ],
      id: [
        ["Pencabutan ban yang tertunda", "Ban yang gagal dicabut di sebuah channel karena batas permintaan Kick tidak lagi pindah ke Riwayat; ban tetap di Daftar dan bisa dicoba lagi dengan sekali klik. Hanya pemilik tim yang bisa menghapus riwayat."],
      ],
      pt: [
        ["Desbanimentos pela metade", "Um ban que não pôde ser removido em um canal por causa do limite de requisições da Kick não vai mais para o Histórico; ele fica na Lista e pode ser tentado de novo com um clique. Só o dono da equipe pode apagar o histórico."],
      ],
      ru: [
        ["Незавершённые разбаны", "Бан, который не удалось снять на канале из-за лимита запросов Kick, больше не уходит в историю: он остаётся в списке, и снятие можно повторить одним нажатием. Удалять историю может только владелец команды."],
      ],
      ar: [
        ["رفع حظر لم يكتمل", "الحظر الذي تعذّر رفعه في إحدى القنوات بسبب حدّ الطلبات في Kick لم يعد ينتقل إلى السجل؛ بل يبقى في القائمة ويمكن إعادة محاولة رفعه بنقرة واحدة. ولا يحذف السجل إلا مالك الفريق."],
      ],
    },
  },
  {
    version: "0.22.0",
    date: "2026-12-03",
    items: {
      tr: [
        ["Yenilenen arayüz", "Panel sadeleşti: nötr yüzeyler, tek vurgu rengi ve düz sekmeler. Kanal ve kullanıcı adları daha okunaklı bir yazı tipiyle görünür."],
        ["Tema seçimi", "Ayarlar'dan Sade ya da Aurora temasını seçebilirsin."],
      ],
      en: [
        ["Refreshed interface", "The panel is simpler: neutral surfaces, a single accent color and flat tabs. Channel and user names use a more readable typeface."],
        ["Theme choice", "Pick the Plain or Aurora theme in Settings."],
      ],
      de: [
        ["Überarbeitete Oberfläche", "Das Panel ist schlichter: neutrale Flächen, eine einzige Akzentfarbe und flache Tabs. Kanal- und Nutzernamen erscheinen in einer besser lesbaren Schrift."],
        ["Design-Auswahl", "Wähle in den Einstellungen das Design Schlicht oder Aurora."],
      ],
      es: [
        ["Interfaz renovada", "El panel es más sencillo: superficies neutras, un solo color de acento y pestañas planas. Los nombres de canales y usuarios usan una tipografía más legible."],
        ["Elección de tema", "Elige el tema Sobrio o Aurora en Ajustes."],
      ],
      fr: [
        ["Interface repensée", "Le panneau est plus simple : surfaces neutres, une seule couleur d'accent et onglets plats. Les noms de chaînes et d'utilisateurs s'affichent dans une police plus lisible."],
        ["Choix du thème", "Choisissez le thème Sobre ou Aurora dans les Paramètres."],
      ],
      id: [
        ["Tampilan baru", "Panel jadi lebih sederhana: permukaan netral, satu warna aksen, dan tab datar. Nama channel dan pengguna memakai huruf yang lebih mudah dibaca."],
        ["Pilihan tema", "Pilih tema Polos atau Aurora di Pengaturan."],
      ],
      pt: [
        ["Interface renovada", "O painel ficou mais simples: superfícies neutras, uma única cor de destaque e abas planas. Nomes de canais e usuários usam uma fonte mais legível."],
        ["Escolha de tema", "Escolha o tema Simples ou Aurora nas Configurações."],
      ],
      ru: [
        ["Обновлённый интерфейс", "Панель стала проще: нейтральные поверхности, один акцентный цвет и плоские вкладки. Названия каналов и ники показаны более читаемым шрифтом."],
        ["Выбор темы", "Выберите тему «Простая» или «Аврора» в настройках."],
      ],
      ar: [
        ["واجهة مجدَّدة", "أصبحت اللوحة أبسط: أسطح محايدة ولون تمييز واحد وتبويبات مسطّحة. تظهر أسماء القنوات والمستخدمين بخط أوضح."],
        ["اختيار المظهر", "اختر مظهر «بسيط» أو «أورورا» من الإعدادات."],
      ],
    },
  },
  {
    version: "0.16.2",
    date: "2026-12-01",
    items: {
      tr: [
        ["Yenilikler temizlenebilir", "Okuduğun sürüm notlarını tek tek ya da topluca kaldırabilirsin; yeni sürümün notu yine görünür."],
      ],
      en: [
        ["Clearable release notes", "Remove release notes you've read, one by one or all at once; the next version's notes still show up."],
      ],
      de: [
        ["Neuigkeiten entfernbar", "Gelesene Versionshinweise lassen sich einzeln oder alle auf einmal entfernen; Hinweise zur nächsten Version erscheinen trotzdem."],
      ],
      es: [
        ["Novedades que se pueden borrar", "Quita las notas de versión que ya leíste, una por una o todas a la vez; las de la próxima versión seguirán apareciendo."],
      ],
      fr: [
        ["Nouveautés effaçables", "Retirez les notes de version déjà lues, une par une ou toutes d'un coup ; celles de la prochaine version s'afficheront quand même."],
      ],
      id: [
        ["Catatan rilis bisa dihapus", "Hapus catatan rilis yang sudah dibaca satu per satu atau sekaligus; catatan versi berikutnya tetap muncul."],
      ],
      pt: [
        ["Novidades que dá para limpar", "Remova as notas de versão já lidas, uma a uma ou todas de uma vez; as da próxima versão continuam aparecendo."],
      ],
      ru: [
        ["Новости можно убрать", "Прочитанные заметки о версиях можно убрать по одной или все сразу; заметки о следующей версии всё равно появятся."],
      ],
      ar: [
        ["يمكن مسح المستجدات", "أزل ملاحظات الإصدارات التي قرأتها واحدة تلو الأخرى أو كلها معًا؛ وستظهر ملاحظات الإصدار القادم كالمعتاد."],
      ],
    },
  },
  {
    version: "0.16.1",
    date: "2026-12-01",
    items: {
      tr: [
        ["Davet kodu gizli", "Davet kodu yayında görünmesin diye gizli başlar; göz düğmesiyle gösterilir. Kopyalamak için göstermek gerekmez."],
      ],
      en: [
        ["Hidden invite code", "The invite code starts hidden so it doesn't show on stream; reveal it with the eye button. You can copy it without revealing it."],
      ],
      de: [
        ["Verborgener Einladungscode", "Der Einladungscode ist zunächst verborgen, damit er nicht im Stream zu sehen ist; das Augen-Symbol zeigt ihn an. Kopieren geht auch verborgen."],
      ],
      es: [
        ["Código de invitación oculto", "El código de invitación empieza oculto para que no se vea en directo; muéstralo con el botón del ojo. Puedes copiarlo sin mostrarlo."],
      ],
      fr: [
        ["Code d'invitation masqué", "Le code d'invitation est masqué par défaut pour ne pas apparaître en live ; l'icône en forme d'œil l'affiche. Vous pouvez le copier sans l'afficher."],
      ],
      id: [
        ["Kode undangan tersembunyi", "Kode undangan awalnya tersembunyi agar tidak terlihat saat siaran; tampilkan dengan tombol mata. Kode bisa disalin tanpa ditampilkan."],
      ],
      pt: [
        ["Código de convite oculto", "O código de convite começa oculto para não aparecer na live; mostre-o com o botão do olho. Dá para copiar sem mostrar."],
      ],
      ru: [
        ["Скрытый код приглашения", "Код приглашения скрыт по умолчанию, чтобы не попасть в трансляцию; кнопка с глазом показывает его. Копировать можно и не показывая."],
      ],
      ar: [
        ["رمز دعوة مخفي", "يبدأ رمز الدعوة مخفيًا حتى لا يظهر في البث؛ اعرضه بزر العين. يمكنك نسخه دون إظهاره."],
      ],
    },
  },
  {
    version: "0.16.0",
    date: "2026-12-01",
    beta: [0],
    items: {
      tr: [
        ["Otomatik çapraz ban", "Ekip kanallarından birinde Kick'te atılan ban, ekibin diğer kanallarına da uygulanabilir. Ekip sekmesinden açılır; varsayılan olarak kapalıdır."],
        ["Bildirimler", "Önemli duyurular panelin üstünde, yenilikler bu ekranda. Çıkış düğmesi Ayarlar'a taşındı."],
        ["Daha güvenli ekip işlemleri", "Sahiplik devri, ayrılma ve hesap silme aynı anda yapılsa bile ekip tutarlı kalır."],
        ["Ban sebebi hatırlatması", "Sebep ortak listede görünür; kutu, kişisel bilgi yazmamanı hatırlatır."],
      ],
      en: [
        ["Automatic cross-ban", "A ban issued on Kick in one of the team's channels can also be applied to the team's other channels. Turn it on in the Team tab; it is off by default."],
        ["Notifications", "Important announcements appear at the top of the panel, what's new appears here. The log out button moved to Settings."],
        ["Safer team actions", "The team stays consistent even if an ownership transfer, leaving and account deletion happen at the same time."],
        ["Ban reason reminder", "The reason is visible in the shared list; the field reminds you not to write personal information."],
      ],
      de: [
        ["Automatischer Cross-Ban", "Ein Bann, der auf Kick in einem Kanal des Teams ausgesprochen wird, kann auch in den anderen Kanälen des Teams gelten. Im Tab Team einschalten; standardmäßig aus."],
        ["Benachrichtigungen", "Wichtige Ankündigungen erscheinen oben im Panel, Neuigkeiten hier. Der Abmelden-Knopf ist in die Einstellungen umgezogen."],
        ["Sicherere Team-Aktionen", "Das Team bleibt konsistent, auch wenn Besitzübertragung, Verlassen und Kontolöschung gleichzeitig passieren."],
        ["Hinweis zum Banngrund", "Der Grund ist in der gemeinsamen Liste sichtbar; das Feld erinnert daran, keine persönlichen Daten einzutragen."],
      ],
      es: [
        ["Ban cruzado automático", "Un ban aplicado en Kick en uno de los canales del equipo puede aplicarse también en los demás canales del equipo. Se activa en la pestaña Equipo; viene desactivado."],
        ["Notificaciones", "Los avisos importantes aparecen arriba del panel y las novedades, aquí. El botón para cerrar sesión pasó a Ajustes."],
        ["Acciones de equipo más seguras", "El equipo se mantiene coherente aunque la transferencia de propiedad, la salida y la eliminación de cuenta ocurran a la vez."],
        ["Recordatorio en el motivo", "El motivo se ve en la lista compartida; el campo te recuerda no escribir datos personales."],
      ],
      fr: [
        ["Ban croisé automatique", "Un ban prononcé sur Kick dans l'une des chaînes de l'équipe peut aussi s'appliquer aux autres chaînes de l'équipe. À activer dans l'onglet Équipe ; désactivé par défaut."],
        ["Notifications", "Les annonces importantes s'affichent en haut du panneau, les nouveautés ici. Le bouton de déconnexion est passé dans les Réglages."],
        ["Actions d'équipe plus sûres", "L'équipe reste cohérente même si un transfert de propriété, un départ et une suppression de compte ont lieu en même temps."],
        ["Rappel sur le motif", "Le motif est visible dans la liste partagée ; le champ rappelle de ne pas écrire d'informations personnelles."],
      ],
      id: [
        ["Ban silang otomatis", "Ban yang diberikan di Kick pada salah satu kanal tim bisa ikut diterapkan ke kanal tim lainnya. Aktifkan di tab Tim; bawaannya mati."],
        ["Notifikasi", "Pengumuman penting muncul di bagian atas panel, hal baru muncul di sini. Tombol keluar pindah ke Pengaturan."],
        ["Tindakan tim lebih aman", "Tim tetap konsisten meski pemindahan kepemilikan, keluar dari tim, dan penghapusan akun terjadi bersamaan."],
        ["Pengingat alasan ban", "Alasan terlihat di daftar bersama; kolomnya mengingatkan agar tidak menulis data pribadi."],
      ],
      pt: [
        ["Ban cruzado automático", "Um ban aplicado na Kick em um dos canais da equipe pode valer também nos outros canais da equipe. Ative na aba Equipe; vem desligado."],
        ["Notificações", "Avisos importantes aparecem no topo do painel e as novidades, aqui. O botão de sair foi para Configurações."],
        ["Ações de equipe mais seguras", "A equipe continua consistente mesmo se transferência de posse, saída e exclusão de conta acontecerem ao mesmo tempo."],
        ["Lembrete no motivo", "O motivo aparece na lista compartilhada; o campo lembra de não escrever dados pessoais."],
      ],
      ru: [
        ["Автоматический кросс-бан", "Бан, выданный в Kick на одном из каналов команды, может применяться и на остальных её каналах. Включается во вкладке «Команда»; по умолчанию выключен."],
        ["Уведомления", "Важные объявления показываются вверху панели, новое — здесь. Кнопка выхода переехала в Настройки."],
        ["Более надёжные действия в команде", "Команда остаётся согласованной, даже если передача владения, выход и удаление аккаунта происходят одновременно."],
        ["Напоминание в причине бана", "Причина видна в общем списке; поле напоминает не писать личные данные."],
      ],
      ar: [
        ["الحظر المتقاطع التلقائي", "الحظر الذي يُنفَّذ في Kick على إحدى قنوات الفريق يمكن تطبيقه أيضًا على باقي قنوات الفريق. يُفعَّل من تبويب الفريق، وهو متوقف افتراضيًا."],
        ["الإشعارات", "تظهر الإعلانات المهمة أعلى اللوحة، والجديد هنا. انتقل زر تسجيل الخروج إلى الإعدادات."],
        ["إجراءات فريق أكثر أمانًا", "يبقى الفريق متسقًا حتى لو حدث نقل الملكية والمغادرة وحذف الحساب في الوقت نفسه."],
        ["تذكير في سبب الحظر", "السبب ظاهر في القائمة المشتركة؛ والحقل يذكّرك بعدم كتابة بيانات شخصية."],
      ],
    },
  },
];

// Notun panel dilindeki maddeleri; yoksa İngilizce.
const noteItems = (note) => note.items[LANG] || note.items.en;
