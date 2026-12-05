/**
 * German messages, the source language. en.ts, fr.ts and it.ts have the same keys (the
 * Messages type checks it). {name} marks a placeholder that I18n.t() fills in.
 */
export const de = {
  'app.title': 'CSS · Salus Prototyp',
  'title.welcome': 'CSS · Willkommen',
  'title.assistant': 'CSS · Salus',
  'title.login': 'CSS · Login',
  'title.register': 'CSS · Registrieren',
  'title.account': 'CSS · Mein Konto',
  'title.documents': 'CSS · Meine Dokumente',
  'title.settings': 'CSS · Einstellungen',

  // Login screen
  'language.choose': 'Sprache wählen',
  'welcome.help': 'Hilfe und Kontakt',
  'welcome.title': 'Willkommen zurück',
  'welcome.login': 'Login',
  'welcome.register': 'Noch nicht registriert?',
  'welcome.privacy': 'Datenschutz',
  'welcome.cookies': 'Cookie Policy',

  // Help sheet
  'help.title': 'Wir sind für Sie da',
  'help.service': 'Kundenservice-Center',
  'help.serviceHours': '(Mo–Fr 8 bis 18 Uhr)',
  'help.medical': '24/7 medizinischer Rat',
  'help.medicalAvailability': 'Rund um die Uhr für Sie da',

  // Login
  'login.title': 'Login',
  'login.lead': 'Melden Sie sich mit Ihrer Versicherten-Nummer und Ihrem Passwort an.',
  'login.insuranceNumber': 'Versicherten-Nummer',
  'login.insuranceNumberRequired': 'Bitte geben Sie Ihre Versicherten-Nummer ein.',
  'login.password': 'Passwort',
  'login.passwordRequired': 'Bitte geben Sie Ihr Passwort ein.',
  'login.showPassword': 'Passwort anzeigen',
  'login.hidePassword': 'Passwort verbergen',
  'login.submit': 'Login',
  'login.toRegister': 'Noch nicht registriert?',
  'login.wrong': 'Versicherten-Nummer oder Passwort ist falsch.',
  'login.failed': 'Login ist im Moment nicht möglich. Bitte versuchen Sie es später noch einmal.',

  // Registration
  'register.title': 'Registrieren',
  'register.lead': 'Erstellen Sie Ihr Konto mit Ihrer CSS Versicherten-Nummer.',
  'register.firstName': 'Vorname',
  'register.firstNameRequired': 'Bitte geben Sie Ihren Vornamen ein.',
  'register.lastName': 'Nachname',
  'register.lastNameRequired': 'Bitte geben Sie Ihren Nachnamen ein.',
  'register.email': 'E-Mail',
  'register.emailInvalid': 'Bitte geben Sie eine gültige E-Mail-Adresse ein.',
  'register.insuranceNumberHint': 'Auf Ihrer Versichertenkarte, z. B. 123.456.789',
  'register.insuranceNumberInvalid': 'Bitte geben Sie Ihre Versicherten-Nummer ein (Ziffern und Punkte).',
  'register.passwordHint': 'Mindestens {min} Zeichen',
  'register.passwordTooShort': 'Mindestens {min} Zeichen.',
  'register.repeat': 'Passwort wiederholen',
  'register.repeatRequired': 'Bitte wiederholen Sie das Passwort.',
  'register.mismatch': 'Die Passwörter stimmen nicht überein.',
  'register.submit': 'Konto erstellen',
  'register.language': 'Ihre bevorzugte Sprache: {language}. Sie können sie später in den Einstellungen ändern.',
  'register.toLogin': 'Schon registriert? Zum Login',
  'register.taken': 'Für diese Versicherten-Nummer oder E-Mail-Adresse gibt es schon ein Konto.',
  'register.failed': 'Die Registrierung ist im Moment nicht möglich. Bitte prüfen Sie Ihre Angaben oder versuchen Sie es später noch einmal.',

  // Account
  'account.title': 'Mein Konto',
  'account.logout': 'Logout',
  'account.hello': 'Hallo {name}',
  'account.insuranceNumber': 'Versicherten-Nummer {number}',
  'account.newChat': 'Neuer Chat mit Salus',
  'account.documentsSub': 'Ihre Abrechnungen und weiteren Dokumente',
  'account.chats': 'Meine Chats',
  'account.noChats': 'Noch keine Chats. Ihre Fragen an Salus erscheinen hier.',
  'account.chatsFailed': 'Die Chats konnten nicht geladen werden.',
  'account.loading': 'Wird geladen …',
  'account.deleteChat': 'Chat «{title}» löschen',
  'account.confirmDelete': 'Chat «{title}» löschen? Dokumente daraus bleiben unter «Meine Dokumente».',
  'account.chatDeleted': 'Chat gelöscht',
  'account.deleteFailed': 'Der Chat konnte nicht gelöscht werden.',

  // Settings (account details, password)
  'settings.title': 'Einstellungen',
  'settings.details': 'Persönliche Angaben',
  'settings.name': 'Name',
  'settings.fixedHint': 'Name und Versicherten-Nummer ändert das Kundenservice-Center der CSS.',
  'settings.language': 'Bevorzugte Sprache',
  'settings.languageHint': 'Für die App, Briefe und E-Mails der CSS',
  'settings.save': 'Speichern',
  'settings.saved': 'Gespeichert',
  'settings.emailTaken': 'Für diese E-Mail-Adresse gibt es schon ein Konto.',
  'settings.saveFailed': 'Die Angaben konnten nicht gespeichert werden.',
  'settings.password': 'Passwort ändern',
  'settings.currentPassword': 'Aktuelles Passwort',
  'settings.newPassword': 'Neues Passwort',
  'settings.changePassword': 'Passwort ändern',
  'settings.passwordChanged': 'Passwort geändert',
  'settings.currentWrong': 'Das aktuelle Passwort ist falsch.',
  'settings.passwordFailed': 'Das Passwort konnte nicht geändert werden.',

  // My documents
  'documents.title': 'Meine Dokumente',
  'documents.empty':
    'Noch keine Dokumente. Ihre Abrechnungen und weiteren Dokumente erscheinen hier.',
  'documents.failed': 'Die Dokumente konnten nicht geladen werden.',
  'documents.toChat': 'Zum Chat',
  'documents.toChatLabel': 'Zum Chat «{title}»',
  'documents.fromInsurer': 'Von der CSS',
  'documents.fromYou': 'Von Ihnen gesendet',
  'documents.ask': 'Fragen',
  'documents.askLabel': 'Eine Frage zu {name} stellen',

  // Assistant: header and start screen
  'assistant.name': 'Salus',
  'assistant.tagline': 'Unser KI-Assistent für Fragen rund um Ihre Krankenkasse',
  'assistant.back': 'Zurück',
  'assistant.emptyText':
    'Halten Sie das Mikrofon unten gedrückt und sagen Sie, was Sie beschäftigt. Oder tippen Sie es einmal an und sprechen Sie freihändig.',
  'assistant.preferWriting': 'Lieber schreiben',
  'assistant.call': 'Gespräch',
  'assistant.file': 'Datei',
  'assistant.disclaimer': 'Allgemeine Informationen, keine persönliche Beratung.',
  'assistant.type': 'Schreiben',
  'assistant.input': 'Eingabe',

  // Assistant: chat
  'chat.today': 'Heute',
  'chat.play': 'Abspielen',
  'chat.pause': 'Pause',
  'chat.transcribing': 'Wird transkribiert',
  'chat.showText': 'Text anzeigen',
  'chat.hideText': 'Text ausblenden',
  'chat.sources': 'Quellen',
  'chat.nextStep': 'Nächster Schritt',
  'chat.note': 'Hinweis',
  'chat.greeting': 'Grüezi!',
  'chat.error': 'Entschuldigung, das hat nicht geklappt. Bitte versuchen Sie es noch einmal.',
  'chat.loadFailed': 'Der Chat konnte nicht geladen werden.',
  'chat.rate.label': 'Antwort bewerten',
  'chat.rate.up': 'Hilfreich',
  'chat.rate.down': 'Nicht hilfreich',
  'chat.rate.title': 'Was war nicht hilfreich?',
  'chat.rate.reason.wrong': 'Die Antwort ist falsch',
  'chat.rate.reason.not_understood': 'Meine Frage wurde nicht verstanden',
  'chat.rate.reason.unclear': 'Die Antwort ist unklar',
  'chat.rate.reason.no_answer': 'Ich habe keine Antwort erhalten',
  'chat.rate.reason.other': 'Etwas anderes',
  'chat.rate.comment': 'Möchten Sie etwas ergänzen? (freiwillig)',
  'chat.rate.hint':
    'Bitte keine persönlichen Angaben wie Name, Versicherten-Nummer oder Gesundheitsdaten.',
  'chat.rate.share': 'Diese Frage und die Antwort zur Verbesserung des Assistenten teilen',
  'chat.rate.shareHint':
    'Namen, Nummern und Adressen werden vor dem Speichern automatisch entfernt. Ihre Dokumente werden nicht mitgeschickt.',
  'chat.rate.send': 'Senden',
  'chat.rate.close': 'Schliessen',
  'chat.rate.thanks': 'Danke für Ihre Rückmeldung',
  'chat.rate.failed': 'Die Bewertung konnte nicht gesendet werden',

  // Assistant: microphone status (title, text)
  'status.idle.title': 'Wie kann ich helfen?',
  'status.idle.text': 'Gedrückt halten und sprechen, oder einmal tippen für freihändig.',
  'status.press.text': 'Ich höre zu. Loslassen, wenn Sie fertig sind.',
  'status.locked.text': 'Ich höre zu. Zum Beenden das Mikrofon antippen.',
  'status.review.text': 'Anhören, löschen, Datei hinzufügen oder senden.',

  // Assistant: recording
  'rec.hold': 'Zum Sprechen gedrückt halten oder tippen',
  'rec.end': 'Aufnahme beenden',
  'rec.listenRecording': 'Aufnahme anhören',
  'rec.delete': 'Aufnahme löschen',
  'rec.deleted': 'Aufnahme gelöscht',
  'rec.sendNow': 'Sofort senden',
  'rec.sendVoice': 'Sprachnachricht senden',
  'rec.deleteShort': 'Löschen',
  'rec.sendShort': 'Senden',
  'rec.swipeShort': 'Wischen',

  // Assistant: typing
  'text.toText': 'Zur Texteingabe wechseln',
  'text.toVoice': 'Zur Spracheingabe wechseln',
  'text.label': 'Nachricht',
  'text.placeholder': 'Frage eingeben …',
  'text.send': 'Nachricht senden',

  // Assistant: attachments
  'files.attach': 'Dokument oder Foto hinzufügen',
  'files.upload': 'Dokument hochladen',
  'files.send': 'Senden',
  'files.camera': 'Foto aufnehmen',
  'files.fromDocuments': 'Aus «Meine Dokumente»',
  'files.pickTitle': 'Dokumente wählen',
  'files.picked': 'Aus «Meine Dokumente»: {name}',
  'files.pickAdd': 'Hinzufügen ({count})',
  'files.pickMax': 'Höchstens {max} Dateien pro Nachricht.',
  'files.pending': 'Dateien zum Senden',
  'files.showAll': 'Alle {count} Dateien zeigen',
  'files.showLess': 'Weniger',
  'files.sent': 'Angehängte Dateien',
  'files.remove': '{name} entfernen',
  'files.close': 'Schliessen',
  'files.photo': 'Foto',
  'files.open': '{name} öffnen ({kind})',
  'files.download': '{name} herunterladen',
  'files.downloadFailed': 'Das Dokument konnte nicht geladen werden.',
  'files.kind.pdf': 'PDF',
  'files.kind.image': 'Bild',
  'files.rejected.type':
    '«{name}» wurde nicht hinzugefügt: Erlaubt sind PDF-Dokumente und Fotos (JPEG, PNG, HEIC, HEIF, DNG).',
  'files.rejected.size':
    '«{name}» ist zu gross ({mb} MB). Pro Datei sind höchstens {limit} MB erlaubt.',
  'files.rejected.count':
    '«{name}» wurde nicht hinzugefügt: Pro Nachricht sind höchstens {max} Dateien möglich.',
  'files.rejectedMany': '{count} Dateien nicht hinzugefügt: {list}.',
  'files.reason.type': 'Dateityp nicht erlaubt',
  'files.reason.size': 'grösser als {limit} MB',
  'files.reason.count': 'mehr als {max} Dateien',

  // Assistant: microphone access
  'mic.primer':
    'Damit ich Ihre Frage hören kann, braucht die App Zugriff auf das Mikrofon. Die Aufnahme dient nur der Antwort.',
  'mic.allow': 'Mikrofon erlauben',
  'mic.granted': 'Danke. Halten Sie jetzt das Mikrofon gedrückt, oder tippen Sie es einmal an.',
  'mic.denied': 'Das Mikrofon ist blockiert.',
  'mic.howTo.desktop':
    'Klicken Sie links in der Adresszeile auf das Symbol, stellen Sie «Mikrofon» auf «Zulassen» und laden Sie die Seite neu.',
  'mic.howTo.android':
    'Tippen Sie links in der Adresszeile auf das Symbol, dann «Berechtigungen» → «Mikrofon» → «Zulassen», und laden Sie die Seite neu.',
  'mic.howTo.iosApp':
    'Öffnen Sie «Einstellungen» → «Apps» → «myCSS» und schalten Sie «Mikrofon» ein.',
  'mic.howTo.androidApp':
    'Öffnen Sie «Einstellungen» → «Apps» → «myCSS» → «Berechtigungen» → «Mikrofon» → «Zulassen».',
  'mic.howTo.ios':
    'Tippen Sie in der Adresszeile auf «aA» → «Website-Einstellungen» → «Mikrofon» → «Erlauben», und laden Sie die Seite neu.',
  'mic.nodevice': 'Kein Mikrofon gefunden. Schliessen Sie eines an, oder schreiben Sie Ihre Frage.',
  'mic.busy':
    'Eine andere App verwendet das Mikrofon. Beenden Sie sie und versuchen Sie es noch einmal.',
  'mic.unsupported': 'Dieser Browser kann nicht aufnehmen. Bitte schreiben Sie Ihre Frage.',
  'mic.retry': 'Nochmals versuchen',

  // Assistant: problems with a recording
  'issue.short':
    'Die Aufnahme war zu kurz. Halten Sie das Mikrofon gedrückt, solange Sie sprechen.',
  'issue.silent':
    'Ich habe nichts gehört. Ist das Mikrofon stummgeschaltet? Sprechen Sie etwas näher am Telefon.',
  'issue.noisy': 'Hier ist es sehr laut. Hören Sie die Aufnahme an, bevor Sie sie senden.',

  // Assistant: while recording
  'live.silent': 'Ich höre noch nichts. Ist das Mikrofon stummgeschaltet?',
  'live.noisy': 'Hier ist es sehr laut. Sprechen Sie nah am Telefon.',

  // Assistant: while an answer is prepared (general, nothing about the question)
  'progress.working': 'Wir bearbeiten Ihre Anfrage …',
  'progress.checking': 'Wir prüfen die passenden Gesundheitsinformationen …',
  'progress.almost': 'Einen Moment, Ihre Antwort ist gleich da …',

  // Reading an answer aloud (src/tts)
  'read.aloud': 'Vorlesen',
  'read.stop': 'Vorlesen stoppen',
  'read.loading': 'Wird geladen …',
  'read.unavailable': 'Vorlesen ist gerade nicht möglich.',
  'read.unreachable': 'Vorlesen ist gerade nicht erreichbar.',
  'read.warming': 'Die Stimme startet gerade. Bitte in einer Minute nochmals versuchen.',

  // Hands-free conversation (call)
  'call.title': 'Gespräch',
  'call.intro':
    'Sprechen Sie einfach los. Ich antworte, sobald Sie eine kurze Pause machen, und Sie können mich jederzeit unterbrechen. Am besten mit Kopfhörern.',
  'call.start': 'Gespräch starten',
  'call.mute': 'Stummschalten',
  'call.unmute': 'Stummschaltung aufheben',
  'call.hangUp': 'Gespräch beenden',
  'call.done': 'Fertig',
  'call.noMic': 'Kein Zugriff auf das Mikrofon',
  'call.failed': 'Das Gespräch konnte nicht starten.',
  'call.starting': 'Verbinde …',
  'call.starting.sub': 'Das Mikrofon wird eingeschaltet.',
  'call.listening': 'Ich höre zu',
  'call.listening.sub': 'Sprechen Sie einfach los.',
  'call.userSpeaking': 'Ich höre zu …',
  'call.userSpeaking.sub': 'Machen Sie eine kurze Pause, wenn Sie fertig sind.',
  'call.thinking': 'Einen Moment',
  'call.thinking.sub': 'Ich suche die Antwort.',
  'call.botSpeaking': 'Ich antworte',
  'call.botSpeaking.sub': 'Sie können mich jederzeit unterbrechen.',
  'call.muted': 'Mikrofon aus',
  'call.muted.sub': 'Tippen Sie auf das Mikrofon, um weiterzusprechen.',
  // Said while the answer is still being written, and when it cannot be read aloud
  'call.filler1': 'Einen Moment, bitte.',
  'call.filler2': 'Ich schaue kurz nach.',
  'call.filler3': 'Ich prüfe das in meinen Quellen.',
  // Said when the checked answer differs from what was already read aloud
  'call.correction': 'Ich korrigiere mich.',
  'call.continuing': 'Wird ergänzt…',
  'call.cannotSpeak': 'Ich kann die Antwort gerade nicht vorlesen. Sie steht im Chat.',
};

export type Messages = Record<keyof typeof de, string>;
