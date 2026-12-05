import { Messages } from './de';

/** Italian messages (Swiss usage), keys as in de.ts. */
export const it: Messages = {
  'app.title': 'CSS · Prototipo di Salus',
  'title.welcome': 'CSS · Benvenuti',
  'title.assistant': 'CSS · Salus',
  'title.login': 'CSS · Login',
  'title.register': 'CSS · Registrazione',
  'title.account': 'CSS · Il mio conto',
  'title.documents': 'CSS · I miei documenti',
  'title.settings': 'CSS · Impostazioni',

  // Login screen
  'language.choose': 'Scegliere la lingua',
  'welcome.help': 'Aiuto e contatto',
  'welcome.title': 'Bentornati',
  'welcome.login': 'Login',
  'welcome.register': 'Non ancora registrati?',
  'welcome.privacy': 'Protezione dei dati',
  'welcome.cookies': 'Cookie Policy',

  // Help sheet
  'help.title': 'Siamo qui per voi',
  'help.service': 'Centro servizio clienti',
  'help.serviceHours': '(lu–ve dalle 8 alle 18)',
  'help.medical': 'Consulenza medica 24/7',
  'help.medicalAvailability': 'Per voi giorno e notte',

  // Login
  'login.title': 'Login',
  'login.lead': 'Accedete con il vostro numero d’assicurato e la vostra password.',
  'login.insuranceNumber': 'Numero d’assicurato',
  'login.insuranceNumberRequired': 'Inserite il vostro numero d’assicurato.',
  'login.password': 'Password',
  'login.passwordRequired': 'Inserite la vostra password.',
  'login.showPassword': 'Mostra password',
  'login.hidePassword': 'Nascondi password',
  'login.submit': 'Login',
  'login.toRegister': 'Non ancora registrati?',
  'login.wrong': 'Il numero d’assicurato o la password non sono corretti.',
  'login.failed': 'Al momento il login non è possibile. Riprovate più tardi.',

  // Registration
  'register.title': 'Registrazione',
  'register.lead': 'Create il vostro conto con il vostro numero d’assicurato CSS.',
  'register.firstName': 'Nome',
  'register.firstNameRequired': 'Inserite il vostro nome.',
  'register.lastName': 'Cognome',
  'register.lastNameRequired': 'Inserite il vostro cognome.',
  'register.email': 'E-mail',
  'register.emailInvalid': 'Inserite un indirizzo e-mail valido.',
  'register.insuranceNumberHint': 'Sulla vostra tessera d’assicurato, p. es. 123.456.789',
  'register.insuranceNumberInvalid': 'Inserite il vostro numero d’assicurato (cifre e punti).',
  'register.passwordHint': 'Almeno {min} caratteri',
  'register.passwordTooShort': 'Almeno {min} caratteri.',
  'register.repeat': 'Ripetere la password',
  'register.repeatRequired': 'Ripetete la password.',
  'register.mismatch': 'Le password non corrispondono.',
  'register.submit': 'Creare il conto',
  'register.language': 'La vostra lingua preferita: {language}. Potrete cambiarla più tardi nelle impostazioni.',
  'register.toLogin': 'Già registrati? Al login',
  'register.taken': 'Esiste già un conto per questo numero d’assicurato o indirizzo e-mail.',
  'register.failed':
    'Al momento la registrazione non è possibile. Verificate i vostri dati o riprovate più tardi.',

  // Account
  'account.title': 'Il mio conto',
  'account.logout': 'Logout',
  'account.hello': 'Buongiorno {name}',
  'account.insuranceNumber': 'Numero d’assicurato {number}',
  'account.newChat': 'Nuova chat con Salus',
  'account.documentsSub': 'I vostri conteggi e altri documenti',
  'account.chats': 'Le mie chat',
  'account.noChats': 'Ancora nessuna chat. Le vostre domande a Salus appaiono qui.',
  'account.chatsFailed': 'Non è stato possibile caricare le chat.',
  'account.loading': 'Caricamento …',
  'account.deleteChat': 'Eliminare la chat «{title}»',
  'account.confirmDelete':
    'Eliminare la chat «{title}»? I suoi documenti restano sotto «I miei documenti».',
  'account.chatDeleted': 'Chat eliminata',
  'account.deleteFailed': 'Non è stato possibile eliminare la chat.',

  // Settings (account details, password)
  'settings.title': 'Impostazioni',
  'settings.details': 'Dati personali',
  'settings.name': 'Nome',
  'settings.fixedHint': 'Il nome e il numero d’assicurato sono modificati dal centro servizio clienti della CSS.',
  'settings.language': 'Lingua preferita',
  'settings.languageHint': 'Per l’app, lettere ed e-mail della CSS',
  'settings.save': 'Salvare',
  'settings.saved': 'Salvato',
  'settings.emailTaken': 'Esiste già un conto per questo indirizzo e-mail.',
  'settings.saveFailed': 'Non è stato possibile salvare i dati.',
  'settings.password': 'Cambiare la password',
  'settings.currentPassword': 'Password attuale',
  'settings.newPassword': 'Nuova password',
  'settings.changePassword': 'Cambiare la password',
  'settings.passwordChanged': 'Password cambiata',
  'settings.currentWrong': 'La password attuale è sbagliata.',
  'settings.passwordFailed': 'Non è stato possibile cambiare la password.',

  // My documents
  'documents.title': 'I miei documenti',
  'documents.empty':
    'Ancora nessun documento. I vostri conteggi e altri documenti appaiono qui.',
  'documents.failed': 'Non è stato possibile caricare i documenti.',
  'documents.toChat': 'Alla chat',
  'documents.toChatLabel': 'Alla chat «{title}»',
  'documents.fromInsurer': 'Dalla CSS',
  'documents.fromYou': 'Inviati da voi',
  'documents.ask': 'Chiedere',
  'documents.askLabel': 'Fare una domanda su {name}',

  // Assistant: header and start screen
  'assistant.name': 'Salus',
  'assistant.tagline': 'Il nostro assistente IA per domande sulla vostra cassa malati',
  'assistant.back': 'Indietro',
  'assistant.emptyText':
    'Tenete premuto il microfono qui sotto e dite cosa vi preoccupa. Oppure toccatelo una volta e parlate a mani libere.',
  'assistant.preferWriting': 'Preferisco scrivere',
  'assistant.call': 'Chiamata',
  'assistant.file': 'File',
  'assistant.disclaimer': 'Informazioni generali, nessuna diagnosi. In caso d’emergenza: 144.',
  'assistant.type': 'Scrivere',
  'assistant.input': 'Inserimento',

  // Assistant: chat
  'chat.today': 'Oggi',
  'chat.play': 'Riprodurre',
  'chat.pause': 'Pausa',
  'chat.transcribing': 'Trascrizione in corso',
  'chat.showText': 'Mostrare il testo',
  'chat.hideText': 'Nascondere il testo',
  'chat.nextStep': 'Prossimo passo',
  'chat.note': 'Nota',
  'chat.greeting': 'Buongiorno!',
  'chat.error': 'Ci scusiamo, qualcosa non ha funzionato. Riprovate.',
  'chat.loadFailed': 'Non è stato possibile caricare la chat.',
  'chat.sources': 'Fonti',
  'chat.rate.label': 'Valutare la risposta',
  'chat.rate.up': 'Utile',
  'chat.rate.down': 'Non utile',
  'chat.rate.title': 'Che cosa non è stato utile?',
  'chat.rate.reason.wrong': 'La risposta è sbagliata',
  'chat.rate.reason.not_understood': 'La mia domanda non è stata capita',
  'chat.rate.reason.unclear': 'La risposta non è chiara',
  'chat.rate.reason.no_answer': 'Non ho ricevuto una risposta',
  'chat.rate.reason.other': 'Altro',
  'chat.rate.comment': 'Volete aggiungere qualcosa? (facoltativo)',
  'chat.rate.hint':
    'Per favore niente dati personali come nome, numero d’assicurato o dati sulla salute.',
  'chat.rate.share': 'Condividere questa domanda e la risposta per migliorare l’assistente',
  'chat.rate.shareHint':
    'Nomi, numeri e indirizzi vengono rimossi automaticamente prima del salvataggio. I vostri documenti non vengono trasmessi.',
  'chat.rate.send': 'Inviare',
  'chat.rate.close': 'Chiudere',
  'chat.rate.thanks': 'Grazie per il vostro riscontro',
  'chat.rate.failed': 'Non è stato possibile inviare la valutazione',

  // Assistant: microphone status (title, text)
  'status.idle.title': 'Come posso aiutarvi?',
  'status.idle.text': 'Tenete premuto e parlate, oppure toccate una volta per parlare a mani libere.',
  'status.press.text': 'Vi ascolto. Rilasciate quando avete finito.',
  'status.locked.text': 'Vi ascolto. Toccate il microfono per terminare.',
  'status.review.text': 'Ascoltare, eliminare, aggiungere un file o inviare.',

  // Assistant: recording
  'rec.hold': 'Tenete premuto o toccate per parlare',
  'rec.end': 'Terminare la registrazione',
  'rec.listenRecording': 'Ascoltare la registrazione',
  'rec.delete': 'Eliminare la registrazione',
  'rec.deleted': 'Registrazione eliminata',
  'rec.sendNow': 'Inviare subito',
  'rec.sendVoice': 'Inviare il messaggio vocale',
  'rec.deleteShort': 'Eliminare',
  'rec.sendShort': 'Inviare',
  'rec.swipeShort': 'Scorrere',

  // Assistant: typing
  'text.toText': 'Passare all’inserimento di testo',
  'text.toVoice': 'Passare all’inserimento vocale',
  'text.label': 'Messaggio',
  'text.placeholder': 'Scrivete la domanda …',
  'text.send': 'Inviare il messaggio',

  // Assistant: attachments
  'files.attach': 'Aggiungere un documento o una foto',
  'files.upload': 'Caricare un documento',
  'files.send': 'Invia',
  'files.camera': 'Scattare una foto',
  'files.fromDocuments': 'Da «I miei documenti»',
  'files.pickTitle': 'Scegliere i documenti',
  'files.picked': 'Da «I miei documenti»: {name}',
  'files.pickAdd': 'Aggiungere ({count})',
  'files.pickMax': 'Al massimo {max} file per messaggio.',
  'files.pending': 'File da inviare',
  'files.showAll': 'Mostra tutti i {count} file',
  'files.showLess': 'Meno',
  'files.sent': 'File allegati',
  'files.remove': 'Rimuovere {name}',
  'files.close': 'Chiudere',
  'files.photo': 'Foto',
  'files.open': 'Aprire {name} ({kind})',
  'files.download': 'Scaricare {name}',
  'files.downloadFailed': 'Non è stato possibile caricare il documento.',
  'files.kind.pdf': 'PDF',
  'files.kind.image': 'Immagine',
  'files.rejected.type':
    '«{name}» non è stato aggiunto: sono ammessi documenti PDF e foto (JPEG, PNG, HEIC, HEIF, DNG).',
  'files.rejected.size':
    '«{name}» è troppo grande ({mb} MB). Per file sono ammessi al massimo {limit} MB.',
  'files.rejected.count':
    '«{name}» non è stato aggiunto: per messaggio sono possibili al massimo {max} file.',
  'files.rejectedMany': '{count} file non aggiunti: {list}.',
  'files.reason.type': 'tipo di file non ammesso',
  'files.reason.size': 'più grande di {limit} MB',
  'files.reason.count': 'più di {max} file',

  // Assistant: microphone access
  'mic.primer':
    'Per sentire la vostra domanda, l’app ha bisogno di accedere al microfono. La registrazione serve solo per la risposta.',
  'mic.allow': 'Consentire il microfono',
  'mic.granted': 'Grazie. Ora tenete premuto il microfono, oppure toccatelo una volta.',
  'mic.denied': 'Il microfono è bloccato.',
  'mic.howTo.desktop':
    'Cliccate sul simbolo a sinistra nella barra degli indirizzi, impostate «Microfono» su «Consenti» e ricaricate la pagina.',
  'mic.howTo.android':
    'Toccate il simbolo a sinistra nella barra degli indirizzi, poi «Autorizzazioni» → «Microfono» → «Consenti», e ricaricate la pagina.',
  'mic.howTo.iosApp':
    'Aprite «Impostazioni» → «App» → «myCSS» e attivate «Microfono».',
  'mic.howTo.androidApp':
    'Aprite «Impostazioni» → «App» → «myCSS» → «Autorizzazioni» → «Microfono» → «Consenti».',
  'mic.howTo.ios':
    'Toccate «aA» nella barra degli indirizzi → «Impostazioni sito web» → «Microfono» → «Consenti», e ricaricate la pagina.',
  'mic.nodevice': 'Nessun microfono trovato. Collegatene uno, oppure scrivete la vostra domanda.',
  'mic.busy': 'Un’altra app sta usando il microfono. Chiudetela e riprovate.',
  'mic.unsupported': 'Questo browser non può registrare. Scrivete la vostra domanda.',
  'mic.retry': 'Riprovare',

  // Assistant: problems with a recording
  'issue.short':
    'La registrazione era troppo breve. Tenete premuto il microfono mentre parlate.',
  'issue.silent':
    'Non ho sentito nulla. Il microfono è disattivato? Parlate un po’ più vicino al telefono.',
  'issue.noisy': 'Qui c’è molto rumore. Ascoltate la registrazione prima di inviarla.',

  // Assistant: while recording
  'live.silent': 'Non sento ancora nulla. Il microfono è disattivato?',
  'live.noisy': 'Qui c’è molto rumore. Parlate vicino al telefono.',

  // Assistant: while an answer is prepared (general, nothing about the question)
  'progress.working': 'Stiamo elaborando la vostra richiesta …',
  'progress.checking': 'Stiamo verificando le informazioni sanitarie adatte …',
  'progress.almost': 'Un momento, la vostra risposta arriva subito …',

  // Reading an answer aloud (src/tts)
  'read.aloud': 'Leggere ad alta voce',
  'read.stop': 'Interrompere la lettura',
  'read.loading': 'Caricamento …',
  'read.unavailable': 'Al momento la lettura ad alta voce non è possibile.',
  'read.unreachable': 'Al momento la lettura ad alta voce non è raggiungibile.',
  'read.warming': 'La voce si sta avviando. Riprovate tra un minuto.',

  // Hands-free conversation (call)
  'call.title': 'Conversazione',
  'call.intro':
    'Iniziate semplicemente a parlare. Rispondo appena fate una breve pausa, e potete interrompermi in qualsiasi momento. Meglio con le cuffie.',
  'call.start': 'Iniziare una conversazione',
  'call.mute': 'Disattivare il microfono',
  'call.unmute': 'Riattivare il microfono',
  'call.hangUp': 'Terminare la conversazione',
  'call.done': 'Fine',
  'call.noMic': 'Nessun accesso al microfono',
  'call.failed': 'Non è stato possibile avviare la conversazione.',
  'call.starting': 'Connessione …',
  'call.starting.sub': 'Accendo il microfono.',
  'call.listening': 'Vi ascolto',
  'call.listening.sub': 'Iniziate pure a parlare.',
  'call.userSpeaking': 'Vi ascolto …',
  'call.userSpeaking.sub': 'Fate una breve pausa quando avete finito.',
  'call.thinking': 'Un momento',
  'call.thinking.sub': 'Cerco la risposta.',
  'call.botSpeaking': 'Rispondo',
  'call.botSpeaking.sub': 'Potete interrompermi in qualsiasi momento.',
  'call.muted': 'Microfono spento',
  'call.muted.sub': 'Toccate il microfono per riprendere a parlare.',
  'call.filler1': 'Un momento, per favore.',
  'call.filler2': 'Verifico subito.',
  'call.filler3': 'Controllo le mie fonti.',
  // Said when the checked answer differs from what was already read aloud
  'call.correction': 'Mi correggo.',
  'call.continuing': 'Completamento in corso…',
  'call.cannotSpeak': 'Al momento non posso leggere la risposta ad alta voce. La trovate nella chat.',
};
