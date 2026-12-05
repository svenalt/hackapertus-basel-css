import { Messages } from './de';

/** English messages, keys as in de.ts. */
export const en: Messages = {
  'app.title': 'CSS · Salus prototype',
  'title.welcome': 'CSS · Welcome',
  'title.assistant': 'CSS · Salus',
  'title.login': 'CSS · Log in',
  'title.register': 'CSS · Register',
  'title.account': 'CSS · My account',
  'title.documents': 'CSS · My documents',
  'title.settings': 'CSS · Settings',

  // Login screen
  'language.choose': 'Choose language',
  'welcome.help': 'Help and contact',
  'welcome.title': 'Welcome back',
  'welcome.login': 'Log in',
  'welcome.register': 'Not registered yet?',
  'welcome.privacy': 'Privacy',
  'welcome.cookies': 'Cookie Policy',

  // Help sheet
  'help.title': 'We are here for you',
  'help.service': 'Customer service centre',
  'help.serviceHours': '(Mon–Fri 8 am to 6 pm)',
  'help.medical': '24/7 medical advice',
  'help.medicalAvailability': 'Here for you around the clock',

  // Login
  'login.title': 'Log in',
  'login.lead': 'Log in with your insurance number and your password.',
  'login.insuranceNumber': 'Insurance number',
  'login.insuranceNumberRequired': 'Please enter your insurance number.',
  'login.password': 'Password',
  'login.passwordRequired': 'Please enter your password.',
  'login.showPassword': 'Show password',
  'login.hidePassword': 'Hide password',
  'login.submit': 'Log in',
  'login.toRegister': 'Not registered yet?',
  'login.wrong': 'The insurance number or the password is wrong.',
  'login.failed': 'Logging in is not possible right now. Please try again later.',

  // Registration
  'register.title': 'Register',
  'register.lead': 'Create your account with your CSS insurance number.',
  'register.firstName': 'First name',
  'register.firstNameRequired': 'Please enter your first name.',
  'register.lastName': 'Last name',
  'register.lastNameRequired': 'Please enter your last name.',
  'register.email': 'Email',
  'register.emailInvalid': 'Please enter a valid email address.',
  'register.insuranceNumberHint': 'On your insurance card, e.g. 123.456.789',
  'register.insuranceNumberInvalid': 'Please enter your insurance number (digits and dots).',
  'register.passwordHint': 'At least {min} characters',
  'register.passwordTooShort': 'At least {min} characters.',
  'register.repeat': 'Repeat password',
  'register.repeatRequired': 'Please repeat the password.',
  'register.mismatch': 'The passwords do not match.',
  'register.submit': 'Create account',
  'register.language': 'Your preferred language: {language}. You can change it later in Settings.',
  'register.toLogin': 'Already registered? Log in',
  'register.taken': 'There is already an account for this insurance number or email address.',
  'register.failed': 'Registering is not possible right now. Please check your details or try again later.',

  // Account
  'account.title': 'My account',
  'account.logout': 'Log out',
  'account.hello': 'Hello {name}',
  'account.insuranceNumber': 'Insurance number {number}',
  'account.newChat': 'New chat with Salus',
  'account.documentsSub': 'Your statements and other documents',
  'account.chats': 'My chats',
  'account.noChats': 'No chats yet. Your questions to Salus appear here.',
  'account.chatsFailed': 'The chats could not be loaded.',
  'account.loading': 'Loading …',
  'account.deleteChat': 'Delete chat «{title}»',
  'account.confirmDelete': 'Delete chat «{title}»? Its documents stay under «My documents».',
  'account.chatDeleted': 'Chat deleted',
  'account.deleteFailed': 'The chat could not be deleted.',

  // Settings (account details, password)
  'settings.title': 'Settings',
  'settings.details': 'Personal details',
  'settings.name': 'Name',
  'settings.fixedHint': 'Name and insurance number are changed by the CSS customer service centre.',
  'settings.language': 'Preferred language',
  'settings.languageHint': 'For the app, letters and emails from CSS',
  'settings.save': 'Save',
  'settings.saved': 'Saved',
  'settings.emailTaken': 'There is already an account for this email address.',
  'settings.saveFailed': 'Your details could not be saved.',
  'settings.password': 'Change password',
  'settings.currentPassword': 'Current password',
  'settings.newPassword': 'New password',
  'settings.changePassword': 'Change password',
  'settings.passwordChanged': 'Password changed',
  'settings.currentWrong': 'The current password is wrong.',
  'settings.passwordFailed': 'The password could not be changed.',

  // My documents
  'documents.title': 'My documents',
  'documents.empty':
    'No documents yet. Your statements and other documents appear here.',
  'documents.failed': 'The documents could not be loaded.',
  'documents.toChat': 'Open chat',
  'documents.toChatLabel': 'Open chat «{title}»',
  'documents.fromInsurer': 'From CSS',
  'documents.fromYou': 'Sent by you',
  'documents.ask': 'Ask',
  'documents.askLabel': 'Ask a question about {name}',

  // Assistant: header and start screen
  'assistant.name': 'Salus',
  'assistant.tagline': 'Our AI assistant for questions about your health insurance',
  'assistant.back': 'Back',
  'assistant.emptyText':
    'Hold the microphone below and say what’s on your mind. Or tap it once to speak hands-free.',
  'assistant.preferWriting': 'Type instead',
  'assistant.call': 'Call',
  'assistant.file': 'File',
  'assistant.disclaimer': 'General information, not personal advice.',
  'assistant.type': 'Type',
  'assistant.input': 'Input',

  // Assistant: chat
  'chat.today': 'Today',
  'chat.play': 'Play',
  'chat.pause': 'Pause',
  'chat.transcribing': 'Transcribing',
  'chat.showText': 'Show text',
  'chat.hideText': 'Hide text',
  'chat.sources': 'Sources',
  'chat.nextStep': 'Next step',
  'chat.note': 'Note',
  'chat.greeting': 'Hello!',
  'chat.error': 'Sorry, that did not work. Please try again.',
  'chat.loadFailed': 'The chat could not be loaded.',
  'chat.rate.label': 'Rate this answer',
  'chat.rate.up': 'Helpful',
  'chat.rate.down': 'Not helpful',
  'chat.rate.title': 'What was not helpful?',
  'chat.rate.reason.wrong': 'The answer is wrong',
  'chat.rate.reason.not_understood': 'My question was not understood',
  'chat.rate.reason.unclear': 'The answer is unclear',
  'chat.rate.reason.no_answer': 'I did not get an answer',
  'chat.rate.reason.other': 'Something else',
  'chat.rate.comment': 'Anything you would like to add? (optional)',
  'chat.rate.hint':
    'Please leave out personal details such as your name, insurance number or health data.',
  'chat.rate.share': 'Share this question and the answer to improve the assistant',
  'chat.rate.shareHint':
    'Names, numbers and addresses are removed automatically before anything is stored. Your documents are not sent.',
  'chat.rate.send': 'Send',
  'chat.rate.close': 'Close',
  'chat.rate.thanks': 'Thank you for your feedback',
  'chat.rate.failed': 'The rating could not be sent',

  // Assistant: microphone status (title, text)
  'status.idle.title': 'How can I help?',
  'status.idle.text': 'Hold and speak, or tap once for hands-free.',
  'status.press.text': 'I’m listening. Let go when you’re done.',
  'status.locked.text': 'I’m listening. Tap the microphone to finish.',
  'status.review.text': 'Listen back, delete, add a file or send.',

  // Assistant: recording
  'rec.hold': 'Hold or tap to speak',
  'rec.end': 'Finish recording',
  'rec.listenRecording': 'Listen to recording',
  'rec.delete': 'Delete recording',
  'rec.deleted': 'Recording deleted',
  'rec.sendNow': 'Send now',
  'rec.sendVoice': 'Send voice message',
  'rec.deleteShort': 'Delete',
  'rec.sendShort': 'Send',
  'rec.swipeShort': 'Swipe',

  // Assistant: typing
  'text.toText': 'Switch to typing',
  'text.toVoice': 'Switch to voice input',
  'text.label': 'Message',
  'text.placeholder': 'Type a question …',
  'text.send': 'Send message',

  // Assistant: attachments
  'files.attach': 'Add a document or photo',
  'files.upload': 'Upload document',
  'files.send': 'Send',
  'files.camera': 'Take photo',
  'files.fromDocuments': 'From «My documents»',
  'files.pickTitle': 'Choose documents',
  'files.picked': 'From «My documents»: {name}',
  'files.pickAdd': 'Add ({count})',
  'files.pickMax': 'At most {max} files per message.',
  'files.pending': 'Files to send',
  'files.showAll': 'Show all {count} files',
  'files.showLess': 'Less',
  'files.sent': 'Attached files',
  'files.remove': 'Remove {name}',
  'files.close': 'Close',
  'files.photo': 'Photo',
  'files.open': 'Open {name} ({kind})',
  'files.download': 'Download {name}',
  'files.downloadFailed': 'The document could not be loaded.',
  'files.kind.pdf': 'PDF',
  'files.kind.image': 'Image',
  'files.rejected.type':
    '“{name}” was not added: only PDF documents and photos (JPEG, PNG, HEIC, HEIF, DNG) are allowed.',
  'files.rejected.size': '“{name}” is too large ({mb} MB). Each file can be at most {limit} MB.',
  'files.rejected.count': '“{name}” was not added: a message can have at most {max} files.',
  'files.rejectedMany': '{count} files not added: {list}.',
  'files.reason.type': 'file type not allowed',
  'files.reason.size': 'larger than {limit} MB',
  'files.reason.count': 'more than {max} files',

  // Assistant: microphone access
  'mic.primer':
    'To hear your question, the app needs access to your microphone. The recording is only used to answer you.',
  'mic.allow': 'Allow microphone',
  'mic.granted': 'Thank you. Now hold the microphone, or tap it once.',
  'mic.denied': 'The microphone is blocked.',
  'mic.howTo.desktop':
    'Click the icon on the left of the address bar, set “Microphone” to “Allow”, and reload the page.',
  'mic.howTo.android':
    'Tap the icon on the left of the address bar, then “Permissions” → “Microphone” → “Allow”, and reload the page.',
  'mic.howTo.iosApp':
    'Open “Settings” → “Apps” → “myCSS” and turn on “Microphone”.',
  'mic.howTo.androidApp':
    'Open “Settings” → “Apps” → “myCSS” → “Permissions” → “Microphone” → “Allow”.',
  'mic.howTo.ios':
    'Tap “aA” in the address bar → “Website Settings” → “Microphone” → “Allow”, and reload the page.',
  'mic.nodevice': 'No microphone found. Connect one, or type your question.',
  'mic.busy': 'Another app is using the microphone. Close it and try again.',
  'mic.unsupported': 'This browser cannot record. Please type your question.',
  'mic.retry': 'Try again',

  // Assistant: problems with a recording
  'issue.short': 'The recording was too short. Keep holding the microphone while you speak.',
  'issue.silent':
    'I didn’t hear anything. Is the microphone muted? Speak a little closer to the phone.',
  'issue.noisy': 'It’s very noisy here. Listen back before you send it.',

  // Assistant: while recording
  'live.silent': 'I can’t hear anything yet. Is the microphone muted?',
  'live.noisy': 'It’s very noisy here. Speak close to the phone.',

  // Assistant: while an answer is prepared (general, nothing about the question)
  'progress.working': 'We’re working on your request …',
  'progress.checking': 'We’re checking the relevant health information …',
  'progress.almost': 'One moment, your answer is almost ready …',

  // Reading an answer aloud (src/tts)
  'read.aloud': 'Read aloud',
  'read.stop': 'Stop reading',
  'read.loading': 'Loading …',
  'read.unavailable': 'Reading aloud is not possible right now.',
  'read.unreachable': 'Reading aloud cannot be reached right now.',
  'read.warming': 'The voice is starting up. Please try again in a minute.',

  // Hands-free conversation (call)
  'call.title': 'Conversation',
  'call.intro':
    'Just start talking. I answer as soon as you pause briefly, and you can interrupt me at any time. Best with headphones.',
  'call.start': 'Start a conversation',
  'call.mute': 'Mute',
  'call.unmute': 'Unmute',
  'call.hangUp': 'End conversation',
  'call.done': 'Done',
  'call.noMic': 'No access to the microphone',
  'call.failed': 'The conversation could not start.',
  'call.starting': 'Connecting …',
  'call.starting.sub': 'Turning on the microphone.',
  'call.listening': 'I’m listening',
  'call.listening.sub': 'Just start speaking.',
  'call.userSpeaking': 'I’m listening …',
  'call.userSpeaking.sub': 'Pause briefly when you’re done.',
  'call.thinking': 'One moment',
  'call.thinking.sub': 'I’m looking for the answer.',
  'call.botSpeaking': 'I’m answering',
  'call.botSpeaking.sub': 'You can interrupt me at any time.',
  'call.muted': 'Microphone off',
  'call.muted.sub': 'Tap the microphone to speak again.',
  // Said while the answer is still being written, and when it cannot be read aloud
  'call.filler1': 'One moment, please.',
  'call.filler2': 'Let me check.',
  'call.filler3': 'I’m checking my sources.',
  // Said when the checked answer differs from what was already read aloud
  'call.correction': 'Let me correct that.',
  'call.continuing': 'Adding to this…',
  'call.cannotSpeak': 'I can’t read the answer aloud right now. It’s in the chat.',
};
