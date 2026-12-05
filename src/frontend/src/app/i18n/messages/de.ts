/**
 * German messages, the source language. en.ts and fr.ts have the same keys (the
 * Messages type checks it). {name} marks a placeholder that I18n.t() fills in.
 */
export const de = {
  'app.title': 'CSS · Salus Prototyp',
  'title.welcome': 'CSS · Willkommen',
  'title.assistant': 'CSS · Salus',

  // Login screen
  'welcome.help': 'Hilfe und Kontakt',
  'welcome.title': 'Willkommen zurück',
  'welcome.login': 'Login',
  'welcome.register': 'Noch nicht registriert?',
  'welcome.privacy': 'Datenschutz',
  'welcome.cookies': 'Cookie Policy',
  'welcome.loginUnavailable': 'Login ist im Prototyp nicht verfügbar',

  // Help sheet
  'help.title': 'Wir sind für Sie da',
  'help.service': 'Kundenservice-Center',
  'help.serviceHours': '(Mo–Fr 8 bis 18 Uhr)',
  'help.medical': '24/7 medizinischer Rat',
  'help.assistant': 'KI-Assistent',

  // Assistant: header and start screen
  'assistant.name': 'Salus',
  'assistant.tagline': 'Für Fragen rund um Ihre Krankenversicherung',
  'assistant.back': 'Zurück',
  'assistant.emptyText':
    'Halten Sie das Mikrofon unten gedrückt und sagen Sie, was Sie beschäftigt. Oder tippen Sie es einmal an und sprechen Sie freihändig.',
  'assistant.preferWriting': 'Lieber schreiben',
  'assistant.file': 'Datei',
  'assistant.disclaimer': 'Allgemeine Informationen, keine persönliche Beratung.',
  'assistant.type': 'Tippen',
  'assistant.soundOn': 'Töne beim Aufnehmen einschalten',
  'assistant.soundOff': 'Töne beim Aufnehmen ausschalten',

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
  'chat.error': 'Entschuldigung, das hat nicht geklappt. Bitte versuchen Sie es noch einmal.',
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
    'Bitte keine persönlichen Angaben wie Name, Versichertennummer oder Gesundheitsdaten.',
  'chat.rate.send': 'Senden',
  'chat.rate.close': 'Schliessen',
  'chat.rate.thanks': 'Danke für Ihre Rückmeldung',
  'chat.rate.failed': 'Die Bewertung konnte nicht gesendet werden',

  // Assistant: microphone status (title, text)
  'status.idle.title': 'Wie kann ich helfen?',
  'status.idle.text': 'Gedrückt halten und sprechen, oder einmal tippen für freihändig.',
  'status.press.text': 'Ich höre zu. Loslassen, wenn Sie fertig sind.',
  'status.locked.text': 'Ich höre zu. Zum Beenden das Mikrofon antippen.',
  'status.review.text': 'Anhören, löschen oder senden.',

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
  'files.camera': 'Foto aufnehmen',
  'files.pending': 'Dateien zum Senden',
  'files.sent': 'Angehängte Dateien',
  'files.remove': '{name} entfernen',
  'files.close': 'Schliessen',
  'files.photo': 'Foto',
  'files.open': '{name} öffnen ({kind})',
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
  // Said while the answer is still being written, and when it cannot be read aloud
  'call.filler1': 'Einen Moment, bitte.',
  'call.filler2': 'Ich schaue kurz nach.',
  'call.filler3': 'Ich prüfe das in meinen Quellen.',
  // Said when the checked answer differs from what was already read aloud
  'call.correction': 'Ich korrigiere mich.',
  'call.cannotSpeak': 'Ich kann die Antwort gerade nicht vorlesen. Sie steht im Chat.',
};

export type Messages = Record<keyof typeof de, string>;
