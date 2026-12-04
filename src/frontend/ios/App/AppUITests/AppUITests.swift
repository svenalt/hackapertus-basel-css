import XCTest

/**
 * Walks through the app as a user would, on a simulator or a phone, in German.
 * Run with ⌘U in Xcode, or: xcodebuild test -project App.xcodeproj -scheme App
 *   -destination 'platform=iOS Simulator,name=iPhone 17 Pro'
 */
final class AppUITests: XCTestCase {
  private var app: XCUIApplication!

  override func setUp() {
    continueAfterFailure = false
    app = XCUIApplication()
    app.launchArguments += ["-AppleLanguages", "(de)", "-AppleLocale", "de_CH"]
    app.launch()
    XCTAssertTrue(app.buttons["Login"].waitForExistence(timeout: 15), "Welcome screen did not load")
  }

  // MARK: - Helpers

  private func shot(_ name: String) {
    let attachment = XCTAttachment(screenshot: app.screenshot())
    attachment.name = name
    attachment.lifetime = .keepAlways
    add(attachment)
  }

  private func waitGone(_ element: XCUIElement, timeout: TimeInterval = 5) -> Bool {
    let gone = expectation(for: NSPredicate(format: "exists == false"), evaluatedWith: element)
    return XCTWaiter.wait(for: [gone], timeout: timeout) == .completed
  }

  private func openAssistant() {
    app.buttons["Hilfe und Kontakt"].tap()
    let row = app.buttons.matching(NSPredicate(format: "label CONTAINS 'Für generelle Gesundheitsfragen'")).firstMatch
    XCTAssertTrue(row.waitForExistence(timeout: 5), "Help sheet did not open")
    row.tap()
    XCTAssertTrue(
      app.staticTexts["Wie kann ich helfen?"].waitForExistence(timeout: 5), "Assistant did not open")
  }

  /**
   * Tippen, then wait until the web view has shrunk to the space above the keyboard.
   * The Keyboard plugin resizes it once the keyboard has slid in (about half a second).
   */
  private func startTyping() {
    typeButton.tap()
    XCTAssertTrue(field.waitForExistence(timeout: 3), "Tippen did not show the field")
    let keyboard = app.keyboards.firstMatch
    XCTAssertTrue(keyboard.waitForExistence(timeout: 3), "Keyboard did not open")
    let deadline = Date().addingTimeInterval(3)
    while field.frame.maxY > keyboard.frame.minY + 1 && Date() < deadline {
      usleep(100_000)
    }
    XCTAssertLessThanOrEqual(
      field.frame.maxY, keyboard.frame.minY + 1, "Field is behind the keyboard")
  }

  private func menuItem(_ label: String) -> XCUIElement {
    app.descendants(matching: .any)[label].firstMatch
  }

  private var typeButton: XCUIElement { app.buttons["Zur Texteingabe wechseln"] }
  private var field: XCUIElement { app.textFields["Nachricht"] }
  private var bigMic: XCUIElement { app.buttons["Zum Sprechen gedrückt halten oder tippen"] }
  /** A menu trigger: WebKit reports it as a plain element, not a button. */
  private var attach: XCUIElement {
    app.descendants(matching: .any)["Dokument oder Foto hinzufügen"].firstMatch
  }

  // MARK: - Tests

  func testWelcomeScreen() {
    XCTAssertTrue(app.staticTexts["Willkommen zurück"].exists)
    XCTAssertTrue(app.links["Noch nicht registriert?"].exists)
    XCTAssertTrue(app.links["Datenschutz"].exists)
    XCTAssertTrue(app.links["Cookie Policy"].exists)
    app.buttons["Login"].tap()
    XCTAssertTrue(
      app.staticTexts["Login ist im Prototyp nicht verfügbar"].waitForExistence(timeout: 3),
      "Login toast missing")
    shot("welcome-login-toast")
  }

  func testHelpSheetAndBack() {
    app.buttons["Hilfe und Kontakt"].tap()
    XCTAssertTrue(app.staticTexts["Wir sind für Sie da"].waitForExistence(timeout: 5))
    XCTAssertTrue(app.links.matching(NSPredicate(format: "label CONTAINS '0844 277 277'")).firstMatch.exists)
    XCTAssertTrue(
      app.links.matching(NSPredicate(format: "label CONTAINS '+41 58 277 77 77'")).firstMatch.exists)
    shot("help-sheet")
    app.buttons.matching(NSPredicate(format: "label CONTAINS 'Für generelle Gesundheitsfragen'")).firstMatch.tap()
    XCTAssertTrue(app.staticTexts["Wie kann ich helfen?"].waitForExistence(timeout: 5))
    shot("assistant-start")
    app.buttons["Zurück"].tap()
    // Back from the assistant: the sheet it was opened from is there again.
    XCTAssertTrue(app.staticTexts["Wir sind für Sie da"].waitForExistence(timeout: 5))
    shot("back-to-sheet")
  }

  func testDockHasNoFieldUntilTippen() {
    openAssistant()
    XCTAssertFalse(field.exists, "Text field shown before Tippen")
    XCTAssertTrue(bigMic.exists)
    XCTAssertTrue(attach.exists)
    shot("dock-voice")
  }

  func testTippenOpensKeyboardAndSends() {
    openAssistant()
    startTyping()
    XCTAssertTrue(app.buttons["Zur Spracheingabe wechseln"].isHittable)
    // No bar with arrows and a check mark above the keyboard.
    XCTAssertFalse(app.buttons["Done"].exists || app.buttons["Fertig"].exists, "Accessory bar shown")
    shot("typing-keyboard")
    field.typeText("Was ist eine Franchise?")
    app.buttons["Nachricht senden"].tap()
    XCTAssertTrue(
      app.staticTexts["Was ist eine Franchise?"].waitForExistence(timeout: 3), "Question not in chat")
    // The keyboard stays up for a follow-up question.
    XCTAssertTrue(field.exists)
    let answer = app.staticTexts.matching(
      NSPredicate(format: "label CONTAINS 'Danke für Ihre Frage.'")
    ).firstMatch
    XCTAssertTrue(answer.waitForExistence(timeout: 20), "No answer arrived")
    shot("typing-answer")
  }

  func testClosingKeyboardHidesField() {
    openAssistant()
    startTyping()
    field.typeText("Entwurf")
    // A tap in the chat: the keyboard closes and the dock goes back to voice.
    app.staticTexts["Wie kann ich helfen?"].tap()
    XCTAssertTrue(waitGone(field), "Field still shown after the keyboard closed")
    XCTAssertTrue(waitGone(app.keyboards.firstMatch), "Keyboard still open")
    XCTAssertTrue(bigMic.exists)
    shot("after-keyboard-closed")
    // The draft is kept for the next Tippen.
    typeButton.tap()
    XCTAssertTrue(field.waitForExistence(timeout: 3))
    XCTAssertEqual(field.value as? String, "Entwurf")
  }

  func testSwitchFromTypingToVoice() {
    openAssistant()
    startTyping()
    app.buttons["Zur Spracheingabe wechseln"].tap()
    XCTAssertTrue(waitGone(field), "Field still shown after switching to voice")
    XCTAssertTrue(bigMic.waitForExistence(timeout: 3))
    shot("back-to-voice")
  }

  func testSoundToggle() {
    openAssistant()
    // aria-pressed: a switch for iOS.
    let on = app.switches["Töne beim Aufnehmen einschalten"]
    let off = app.switches["Töne beim Aufnehmen ausschalten"]
    let first = on.exists ? on : off
    let other = on.exists ? off : on
    first.tap()
    XCTAssertTrue(other.waitForExistence(timeout: 3), "Sound toggle did not switch")
    other.tap()
  }

  func testMicrophoneRecordAndSend() {
    app.resetAuthorizationStatus(for: .microphone)
    app.launch()
    XCTAssertTrue(app.buttons["Login"].waitForExistence(timeout: 15))
    openAssistant()

    // Answer the system prompt whenever it shows.
    let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
    func allowIfAsked() {
      let alert = springboard.alerts.firstMatch
      if alert.waitForExistence(timeout: 4) {
        for label in ["Erlauben", "OK", "Allow"] where alert.buttons[label].exists {
          alert.buttons[label].tap()
          return
        }
      }
    }

    bigMic.tap()
    let allow = app.buttons["Mikrofon erlauben"]
    if allow.waitForExistence(timeout: 3) {
      shot("mic-primer")
      allow.tap()
      allowIfAsked()
      XCTAssertTrue(
        app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Danke.'")).firstMatch
          .waitForExistence(timeout: 5), "No confirmation after allowing the microphone")
      shot("mic-granted")
    }

    // Tap once: hands-free recording, then stop.
    bigMic.tap()
    let stop = app.buttons["Aufnahme beenden"]
    XCTAssertTrue(stop.waitForExistence(timeout: 5), "Recording did not start")
    sleep(2)
    shot("recording")
    stop.tap()
    // Either review (send/delete) or a note that nothing was heard: both are valid in a silent room.
    let send = app.buttons["Sprachnachricht senden"]
    let silent = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Ich habe nichts gehört'")).firstMatch
    XCTAssertTrue(
      send.waitForExistence(timeout: 5) || silent.exists, "Neither review nor a silence note")
    shot("after-recording")
    if send.exists {
      send.tap()
      XCTAssertTrue(app.buttons["Text anzeigen"].waitForExistence(timeout: 5), "Voice message not in chat")
      shot("voice-sent")
    }
  }

  func testAttachMenuAndPickerCancel() {
    openAssistant()
    attach.tap()
    let upload = menuItem("Dokument hochladen")
    XCTAssertTrue(upload.waitForExistence(timeout: 3), "Attach menu did not open")
    XCTAssertTrue(menuItem("Foto aufnehmen").exists)
    shot("attach-menu")
    upload.tap()
    sleep(2)
    shot("document-picker")
    // Close the system picker, whichever form it takes.
    for label in ["Abbrechen", "Cancel", "Schliessen", "Close"] {
      let button = app.buttons[label]
      if button.exists { button.tap(); break }
    }
    XCTAssertTrue(bigMic.waitForExistence(timeout: 5), "Did not come back from the picker")
  }

  /** Needs a photo in the simulator's library: xcrun simctl addmedia booted photo.jpg */
  func testPhotoSentAndOpened() {
    openAssistant()
    attach.tap()
    menuItem("Dokument hochladen").tap()
    // iOS asks where from (in German: the app declares its languages): the photo library.
    let library = app.buttons["Fotomediathek"]
    XCTAssertTrue(library.waitForExistence(timeout: 5), "No photo library option (or not in German)")
    shot("picker-source")
    library.tap()
    let photo = app.images.matching(NSPredicate(format: "label BEGINSWITH 'Foto'")).firstMatch
    XCTAssertTrue(photo.waitForExistence(timeout: 10), "No photo in the library")
    // The picker's grid reports its cells as not hittable: tap the spot instead.
    photo.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
    let done = app.buttons["Fertig"]
    if done.waitForExistence(timeout: 2) && done.isEnabled { done.tap() }

    // The photo waits above the dock; send it from the text row.
    let chip = app.descendants(matching: .any).matching(
      NSPredicate(format: "label == 'Dateien zum Senden'")).firstMatch
    XCTAssertTrue(chip.waitForExistence(timeout: 10), "Photo not added")
    shot("photo-pending")
    startTyping()
    app.buttons["Nachricht senden"].tap()

    // Sent: open it from the chat, in the app's own viewer, and close it again.
    let sent = app.links.matching(NSPredicate(format: "label CONTAINS 'öffnen (Bild)'")).firstMatch
    XCTAssertTrue(sent.waitForExistence(timeout: 5), "Sent photo not in the chat")
    app.staticTexts["Heute"].tap()  // close the keyboard first
    sent.tap()
    let close = app.buttons["Schliessen"]
    XCTAssertTrue(close.waitForExistence(timeout: 5), "Viewer did not open")
    sleep(1)
    shot("photo-viewer")
    close.tap()
    XCTAssertTrue(waitGone(close), "Viewer did not close")
    XCTAssertTrue(bigMic.exists)
  }
}
