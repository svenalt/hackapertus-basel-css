import { Messages } from './de';

/** French messages (Swiss usage), keys as in de.ts. */
export const fr: Messages = {
  'app.title': 'CSS · Prototype de Salus',
  'title.welcome': 'CSS · Bienvenue',
  'title.assistant': 'CSS · Salus',
  'title.login': 'CSS · Connexion',
  'title.register': 'CSS · Inscription',
  'title.account': 'CSS · Mon compte',
  'title.documents': 'CSS · Mes documents',
  'title.settings': 'CSS · Paramètres',

  // Login screen
  'language.choose': 'Choisir la langue',
  'welcome.help': 'Aide et contact',
  'welcome.title': 'Bienvenue',
  'welcome.login': 'Connexion',
  'welcome.register': 'Pas encore enregistré ?',
  'welcome.privacy': 'Protection des données',
  'welcome.cookies': 'Politique en matière de cookies',

  // Help sheet
  'help.title': 'Nous sommes là pour vous',
  'help.service': 'Centre de service clientèle',
  'help.serviceHours': '(lu–ve de 8 h à 18 h)',
  'help.medical': 'Conseil médical 24h/24',
  'help.medicalAvailability': 'À votre écoute jour et nuit',

  // Login
  'login.title': 'Connexion',
  'login.lead': 'Connectez-vous avec votre numéro d’assuré et votre mot de passe.',
  'login.insuranceNumber': 'Numéro d’assuré',
  'login.insuranceNumberRequired': 'Veuillez saisir votre numéro d’assuré.',
  'login.password': 'Mot de passe',
  'login.passwordRequired': 'Veuillez saisir votre mot de passe.',
  'login.showPassword': 'Afficher le mot de passe',
  'login.hidePassword': 'Masquer le mot de passe',
  'login.submit': 'Connexion',
  'login.toRegister': 'Pas encore enregistré ?',
  'login.wrong': 'Le numéro d’assuré ou le mot de passe est incorrect.',
  'login.failed': 'La connexion n’est pas possible pour le moment. Veuillez réessayer plus tard.',

  // Registration
  'register.title': 'Inscription',
  'register.lead': 'Créez votre compte avec votre numéro d’assuré CSS.',
  'register.firstName': 'Prénom',
  'register.firstNameRequired': 'Veuillez saisir votre prénom.',
  'register.lastName': 'Nom',
  'register.lastNameRequired': 'Veuillez saisir votre nom.',
  'register.email': 'E-mail',
  'register.emailInvalid': 'Veuillez saisir une adresse e-mail valable.',
  'register.insuranceNumberHint': 'Sur votre carte d’assuré, p. ex. 123.456.789',
  'register.insuranceNumberInvalid': 'Veuillez saisir votre numéro d’assuré (chiffres et points).',
  'register.passwordHint': 'Au moins {min} caractères',
  'register.passwordTooShort': 'Au moins {min} caractères.',
  'register.repeat': 'Répéter le mot de passe',
  'register.repeatRequired': 'Veuillez répéter le mot de passe.',
  'register.mismatch': 'Les mots de passe ne correspondent pas.',
  'register.submit': 'Créer le compte',
  'register.language': 'Votre langue préférée : {language}. Vous pourrez la modifier plus tard dans les paramètres.',
  'register.toLogin': 'Déjà enregistré ? Connexion',
  'register.taken': 'Il existe déjà un compte pour ce numéro d’assuré ou cette adresse e-mail.',
  'register.failed': 'L’inscription n’est pas possible pour le moment. Veuillez vérifier vos données ou réessayer plus tard.',

  // Account
  'account.title': 'Mon compte',
  'account.logout': 'Déconnexion',
  'account.hello': 'Bonjour {name}',
  'account.insuranceNumber': 'Numéro d’assuré {number}',
  'account.newChat': 'Nouvelle conversation avec Salus',
  'account.documentsSub': 'Vos décomptes et autres documents',
  'account.chats': 'Mes conversations',
  'account.noChats': 'Pas encore de conversations. Vos questions à Salus apparaissent ici.',
  'account.chatsFailed': 'Les conversations n’ont pas pu être chargées.',
  'account.loading': 'Chargement …',
  'account.deleteChat': 'Supprimer la conversation «{title}»',
  'account.confirmDelete': 'Supprimer la conversation «{title}» ? Ses documents restent sous «Mes documents».',
  'account.chatDeleted': 'Conversation supprimée',
  'account.deleteFailed': 'La conversation n’a pas pu être supprimée.',

  // Settings (account details, password)
  'settings.title': 'Paramètres',
  'settings.details': 'Données personnelles',
  'settings.name': 'Nom',
  'settings.fixedHint': 'Le nom et le numéro d’assuré sont modifiés par le centre de service clientèle de la CSS.',
  'settings.language': 'Langue préférée',
  'settings.languageHint': 'Pour l’app, les lettres et e-mails de la CSS',
  'settings.save': 'Enregistrer',
  'settings.saved': 'Enregistré',
  'settings.emailTaken': 'Un compte existe déjà pour cette adresse e-mail.',
  'settings.saveFailed': 'Les données n’ont pas pu être enregistrées.',
  'settings.password': 'Modifier le mot de passe',
  'settings.currentPassword': 'Mot de passe actuel',
  'settings.newPassword': 'Nouveau mot de passe',
  'settings.changePassword': 'Modifier le mot de passe',
  'settings.passwordChanged': 'Mot de passe modifié',
  'settings.currentWrong': 'Le mot de passe actuel est incorrect.',
  'settings.passwordFailed': 'Le mot de passe n’a pas pu être modifié.',

  // My documents
  'documents.title': 'Mes documents',
  'documents.empty':
    'Pas encore de documents. Vos décomptes et autres documents apparaissent ici.',
  'documents.failed': 'Les documents n’ont pas pu être chargés.',
  'documents.toChat': 'Ouvrir la conversation',
  'documents.toChatLabel': 'Ouvrir la conversation «{title}»',
  'documents.fromInsurer': 'De la CSS',
  'documents.fromYou': 'Envoyés par vous',
  'documents.ask': 'Poser une question',
  'documents.askLabel': 'Poser une question sur {name}',

  // Assistant: header and start screen
  'assistant.name': 'Salus',
  'assistant.tagline': 'Notre assistant IA pour vos questions sur votre caisse-maladie',
  'assistant.back': 'Retour',
  'assistant.emptyText':
    'Maintenez le micro ci-dessous appuyé et dites ce qui vous préoccupe. Ou touchez-le une fois pour parler en mains libres.',
  'assistant.preferWriting': 'Plutôt écrire',
  'assistant.call': 'Appel',
  'assistant.file': 'Fichier',
  'assistant.disclaimer': 'Informations générales, pas de conseil personnalisé.',
  'assistant.type': 'Écrire',
  'assistant.input': 'Saisie',

  // Assistant: chat
  'chat.today': 'Aujourd’hui',
  'chat.play': 'Lire',
  'chat.pause': 'Pause',
  'chat.transcribing': 'Transcription en cours',
  'chat.showText': 'Afficher le texte',
  'chat.hideText': 'Masquer le texte',
  'chat.sources': 'Sources',
  'chat.nextStep': 'Prochaine étape',
  'chat.note': 'Remarque',
  'chat.greeting': 'Bonjour!',
  'chat.error': 'Désolé, cela n’a pas fonctionné. Veuillez réessayer.',
  'chat.loadFailed': 'La conversation n’a pas pu être chargée.',
  'chat.rate.label': 'Évaluer la réponse',
  'chat.rate.up': 'Utile',
  'chat.rate.down': 'Pas utile',
  'chat.rate.title': 'Qu’est-ce qui n’était pas utile ?',
  'chat.rate.reason.wrong': 'La réponse est fausse',
  'chat.rate.reason.not_understood': 'Ma question n’a pas été comprise',
  'chat.rate.reason.unclear': 'La réponse n’est pas claire',
  'chat.rate.reason.no_answer': 'Je n’ai pas reçu de réponse',
  'chat.rate.reason.other': 'Autre chose',
  'chat.rate.comment': 'Souhaitez-vous ajouter quelque chose ? (facultatif)',
  'chat.rate.hint':
    'Veuillez ne pas indiquer de données personnelles telles que votre nom, votre numéro d’assuré ou des données de santé.',
  'chat.rate.share': 'Partager cette question et la réponse pour améliorer l’assistant',
  'chat.rate.shareHint':
    'Les noms, numéros et adresses sont supprimés automatiquement avant l’enregistrement. Vos documents ne sont pas transmis.',
  'chat.rate.send': 'Envoyer',
  'chat.rate.close': 'Fermer',
  'chat.rate.thanks': 'Merci pour votre retour',
  'chat.rate.failed': 'L’évaluation n’a pas pu être envoyée',

  // Assistant: microphone status (title, text)
  'status.idle.title': 'Comment puis-je vous aider ?',
  'status.idle.text': 'Maintenez appuyé et parlez, ou touchez une fois pour les mains libres.',
  'status.press.text': 'Je vous écoute. Relâchez quand vous avez terminé.',
  'status.locked.text': 'Je vous écoute. Touchez le micro pour terminer.',
  'status.review.text': 'Écouter, supprimer, ajouter un fichier ou envoyer.',

  // Assistant: recording
  'rec.hold': 'Maintenir appuyé ou toucher pour parler',
  'rec.end': 'Terminer l’enregistrement',
  'rec.listenRecording': 'Écouter l’enregistrement',
  'rec.delete': 'Supprimer l’enregistrement',
  'rec.deleted': 'Enregistrement supprimé',
  'rec.sendNow': 'Envoyer tout de suite',
  'rec.sendVoice': 'Envoyer le message vocal',
  'rec.deleteShort': 'Supprimer',
  'rec.sendShort': 'Envoyer',
  'rec.swipeShort': 'Glisser',

  // Assistant: typing
  'text.toText': 'Passer à la saisie de texte',
  'text.toVoice': 'Passer à la saisie vocale',
  'text.label': 'Message',
  'text.placeholder': 'Saisir une question …',
  'text.send': 'Envoyer le message',

  // Assistant: attachments
  'files.attach': 'Ajouter un document ou une photo',
  'files.upload': 'Téléverser un document',
  'files.send': 'Envoyer',
  'files.camera': 'Prendre une photo',
  'files.fromDocuments': 'Depuis «Mes documents»',
  'files.pickTitle': 'Choisir des documents',
  'files.picked': 'Depuis «Mes documents»: {name}',
  'files.pickAdd': 'Ajouter ({count})',
  'files.pickMax': 'Au plus {max} fichiers par message.',
  'files.pending': 'Fichiers à envoyer',
  'files.showAll': 'Afficher les {count} fichiers',
  'files.showLess': 'Moins',
  'files.sent': 'Fichiers joints',
  'files.remove': 'Retirer {name}',
  'files.close': 'Fermer',
  'files.photo': 'Photo',
  'files.open': 'Ouvrir {name} ({kind})',
  'files.download': 'Télécharger {name}',
  'files.downloadFailed': 'Le document n’a pas pu être chargé.',
  'files.kind.pdf': 'PDF',
  'files.kind.image': 'Image',
  'files.rejected.type':
    '« {name} » n’a pas été ajouté : seuls les documents PDF et les photos (JPEG, PNG, HEIC, HEIF, DNG) sont acceptés.',
  'files.rejected.size':
    '« {name} » est trop volumineux ({mb} Mo). Chaque fichier peut faire au maximum {limit} Mo.',
  'files.rejected.count':
    '« {name} » n’a pas été ajouté : un message peut contenir au maximum {max} fichiers.',
  'files.rejectedMany': '{count} fichiers non ajoutés : {list}.',
  'files.reason.type': 'type de fichier non accepté',
  'files.reason.size': 'plus de {limit} Mo',
  'files.reason.count': 'plus de {max} fichiers',

  // Assistant: microphone access
  'mic.primer':
    'Pour entendre votre question, l’app a besoin d’accéder au micro. L’enregistrement sert uniquement à vous répondre.',
  'mic.allow': 'Autoriser le micro',
  'mic.granted': 'Merci. Maintenez maintenant le micro appuyé, ou touchez-le une fois.',
  'mic.denied': 'Le micro est bloqué.',
  'mic.howTo.desktop':
    'Cliquez sur l’icône à gauche de la barre d’adresse, réglez « Micro » sur « Autoriser » et rechargez la page.',
  'mic.howTo.android':
    'Touchez l’icône à gauche de la barre d’adresse, puis « Autorisations » → « Micro » → « Autoriser », et rechargez la page.',
  'mic.howTo.iosApp':
    'Ouvrez « Réglages » → « Apps » → « myCSS » et activez « Micro ».',
  'mic.howTo.androidApp':
    'Ouvrez « Paramètres » → « Applications » → « myCSS » → « Autorisations » → « Micro » → « Autoriser ».',
  'mic.howTo.ios':
    'Touchez « aA » dans la barre d’adresse → « Réglages du site web » → « Micro » → « Autoriser », et rechargez la page.',
  'mic.nodevice': 'Aucun micro trouvé. Branchez-en un, ou écrivez votre question.',
  'mic.busy': 'Une autre app utilise le micro. Fermez-la et réessayez.',
  'mic.unsupported': 'Ce navigateur ne peut pas enregistrer. Veuillez écrire votre question.',
  'mic.retry': 'Réessayer',

  // Assistant: problems with a recording
  'issue.short':
    'L’enregistrement était trop court. Maintenez le micro appuyé pendant que vous parlez.',
  'issue.silent':
    'Je n’ai rien entendu. Le micro est-il coupé ? Parlez un peu plus près du téléphone.',
  'issue.noisy': 'Il y a beaucoup de bruit ici. Écoutez l’enregistrement avant de l’envoyer.',

  // Assistant: while recording
  'live.silent': 'Je n’entends encore rien. Le micro est-il coupé ?',
  'live.noisy': 'Il y a beaucoup de bruit ici. Parlez près du téléphone.',

  // Assistant: while an answer is prepared (general, nothing about the question)
  'progress.working': 'Nous traitons votre demande …',
  'progress.checking': 'Nous vérifions les informations de santé utiles …',
  'progress.almost': 'Un instant, votre réponse arrive …',

  // Reading an answer aloud (src/tts)
  'read.aloud': 'Lire à voix haute',
  'read.stop': 'Arrêter la lecture',
  'read.loading': 'Chargement …',
  'read.unavailable': 'La lecture à voix haute n’est pas possible pour le moment.',
  'read.unreachable': 'La lecture à voix haute est injoignable pour le moment.',
  'read.warming': 'La voix démarre. Veuillez réessayer dans une minute.',

  // Hands-free conversation (call)
  'call.title': 'Conversation',
  'call.intro':
    'Parlez simplement. Je réponds dès que vous faites une courte pause, et vous pouvez m’interrompre à tout moment. Idéalement avec des écouteurs.',
  'call.start': 'Démarrer une conversation',
  'call.mute': 'Couper le micro',
  'call.unmute': 'Réactiver le micro',
  'call.hangUp': 'Terminer la conversation',
  'call.done': 'Terminé',
  'call.noMic': 'Pas d’accès au microphone',
  'call.failed': 'La conversation n’a pas pu démarrer.',
  'call.starting': 'Connexion …',
  'call.starting.sub': 'Le microphone s’allume.',
  'call.listening': 'Je vous écoute',
  'call.listening.sub': 'Parlez simplement.',
  'call.userSpeaking': 'Je vous écoute …',
  'call.userSpeaking.sub': 'Faites une courte pause quand vous avez terminé.',
  'call.thinking': 'Un instant',
  'call.thinking.sub': 'Je cherche la réponse.',
  'call.botSpeaking': 'Je réponds',
  'call.botSpeaking.sub': 'Vous pouvez m’interrompre à tout moment.',
  'call.muted': 'Micro coupé',
  'call.muted.sub': 'Touchez le micro pour reprendre la parole.',
  // Said while the answer is still being written, and when it cannot be read aloud
  'call.filler1': 'Un instant, s’il vous plaît.',
  'call.filler2': 'Je vérifie.',
  'call.filler3': 'Je consulte mes sources.',
  // Said when the checked answer differs from what was already read aloud
  'call.correction': 'Je me corrige.',
  'call.continuing': 'Complément en cours…',
  'call.cannotSpeak': 'Je ne peux pas lire la réponse pour le moment. Elle se trouve dans le chat.',
};
