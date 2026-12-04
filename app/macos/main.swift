import AppKit
import Darwin
import PDFKit
import Security
import UniformTypeIdentifiers
import WebKit

/// Methods the WebView may send to the backend. Everything else is refused here.
let allowedMethods: Set<String> = [
    "state", "select_task", "connection", "cancel", "sign_in",
    // Agentic tasks (scheduler.md, events.md, scope.md)
    "agent_create", "agent_message", "agent_answer", "agent_cancel", "task_events", "task_blob",
    "scope_get", "scope_update", "scope_approve", "scope_default", "scheduler_settings",
    // Multi-provider extensions (docs/design/specs/multi-provider): providers and teams
    "providers_list", "provider_models", "provider_sign_in", "provider_sign_out", "provider_status", "routing_update", "team_answer",
    // Research workspace (docs/design/specs/research): sources settings and task outputs
    "research_sources", "research_credential_set", "research_credential_delete", "research_test", "research_usage",
    "task_outputs", "task_output_save", "task_output_read", "task_corpus",
    // Conversation display preferences (2026-11-20-details-panel-and-display-design.md)
    "display_update",
    // Archive and delete tasks (2026-11-20-archive-delete-design.md)
    "task_archive", "task_delete_check", "task_delete",
    // Claim check (2026-11-20-claim-check-design.md)
    "claims_start", "task_claims",
    // Evidence table (2026-11-20-evidence-table-design.md)
    "table_start", "task_table", "table_resolve", "table_export",
    // User-owned idea briefs, saved from evidence in the current research task.
    "idea_briefs", "idea_brief_create", "idea_brief_get", "idea_brief_generate", "idea_brief_challenge", "idea_brief_save",
    "experiment_plan_get", "experiment_plan_save", "experiment_plan_suggest",
    "experiment_run_export", "experiment_run_import", "experiment_run_list",
    "experiment_result_get", "experiment_result_save",
    "experiment_exhibit_list", "experiment_exhibit_add", "experiment_exhibit_update", "experiment_exhibit_remove",
    "writing_packet_export", "manuscript_packet_open", "manuscript_paragraph_audit", "manuscript_draft_audit",
    "manuscript_get", "manuscript_bind", "manuscript_save", "manuscript_section_suggest", "manuscript_export_bundle",
    "manuscript_referee_start", "manuscript_rebuttal_save", "manuscript_rebuttal_delete",
    "manuscript_rebuttal_draft", "manuscript_rebuttal_export",
    "corpus_import_bibtex", "prisma_log_export", "corpus_pdf_attach", "corpus_pdf_remove",
    "corpus_screen", "corpus_carry_forward",
]

/// Lines only Swift and the backend exchange (research/credentials.md). They never reach or come from the WebView.
let bridgeTypes: Set<String> = ["bridge_hello", "keychain", "keychain_reply", "save_panel", "save_panel_reply",
                                  "pdf_text", "pdf_text_reply"]

/// Research API keys and contact emails in the login keychain (research/credentials.md). Only this type calls
/// Keychain APIs. One generic-password item per account: service `app.glossator.research`, this device only.
enum ResearchKeychain {
    static let service = "app.glossator.research"
    static let accounts: [String: String] = ["semantic_scholar": "Semantic Scholar", "openalex": "OpenAlex",
                                             "crossref_email": "Crossref email", "unpaywall_email": "Unpaywall email",
                                             "pubmed": "PubMed", "ieee_xplore": "IEEE Xplore"]
    static let maxSecretBytes = 64 * 1024

    static func query(_ account: String, service: String = service) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: account,
         kSecAttrSynchronizable as String: kCFBooleanFalse!]
    }

    static func failure(_ status: OSStatus) -> String {
        switch status {
        case errSecItemNotFound: return "not_found"
        case errSecUserCanceled, errSecAuthFailed, errSecInteractionNotAllowed: return "denied"
        default: return "unavailable"
        }
    }

    static func reply(_ id: String, _ ok: Bool, error: String? = nil, secret: String? = nil) -> [String: Any] {
        var message: [String: Any] = ["type": "keychain_reply", "id": id, "ok": ok]
        if let error { message["error"] = error }
        if let secret { message["secret"] = secret }
        return message
    }

    static func copy(_ account: String, service: String) -> (OSStatus, Data?) {
        var item = query(account, service: service)
        item[kSecReturnData as String] = kCFBooleanTrue
        item[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(item as CFDictionary, &result)
        return (status, result as? Data)
    }

    /// Checks whether a Keychain item exists via metadata only (no `kSecReturnData`),
    /// avoiding macOS Keychain authorization dialogs when checking source status on launch.
    static func exists(_ account: String, service: String) -> OSStatus {
        var item = query(account, service: service)
        item[kSecReturnAttributes as String] = kCFBooleanTrue
        item[kSecMatchLimit as String] = kSecMatchLimitOne
        return SecItemCopyMatching(item as CFDictionary, nil)
    }

    static func add(_ account: String, title: String, data: Data) -> OSStatus {
        var item = query(account)
        item[kSecValueData as String] = data
        item[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        item[kSecAttrLabel as String] = "Glossator: \(title)"
        return SecItemAdd(item as CFDictionary, nil)
    }

    /// Handles one `keychain` line and returns the reply. Secrets never leave this function except in the reply.
    static func handle(_ message: [String: Any]) -> [String: Any]? {
        guard let id = message["id"] as? String, id.hasPrefix("kc-"), id.count <= 64 else { return nil }
        guard let op = message["op"] as? String, let account = message["account"] as? String, let title = accounts[account] else {
            return reply(id, false, error: "denied")
        }
        switch op {
        case "exists":
            let status = exists(account, service: service)
            return status == errSecSuccess ? reply(id, true) : reply(id, false, error: failure(status))
        case "read":
            let (status, data) = copy(account, service: service)
            guard status == errSecSuccess, let data, let secret = String(data: data, encoding: .utf8) else {
                return reply(id, false, error: status == errSecSuccess ? "unavailable" : failure(status))
            }
            return reply(id, true, secret: secret)
        case "write":
            guard let secret = message["secret"] as? String, let data = secret.data(using: .utf8), data.count <= maxSecretBytes else {
                return reply(id, false, error: "unavailable")
            }
            // Update first, so a replaced key is never briefly missing; add the item when there is none.
            var status = SecItemUpdate(query(account) as CFDictionary, [kSecValueData as String: data] as CFDictionary)
            if status == errSecItemNotFound { status = add(account, title: title, data: data) }
            return status == errSecSuccess ? reply(id, true) : reply(id, false, error: failure(status))
        case "delete":
            let status = SecItemDelete(query(account) as CFDictionary)
            return status == errSecSuccess ? reply(id, true) : reply(id, false, error: failure(status))
        default:
            return reply(id, false, error: "unavailable")
        }
    }
}

enum StudyFile {
    case run, packet, exhibit, draft, bibtex, pdf
    var allowedExtensions: Set<String> {
        switch self {
        case .run: return ["json"]
        case .packet: return ["zip"]
        case .exhibit: return ["png", "pdf", "svg", "jpg", "jpeg", "csv", "tsv", "tex", "md"]
        case .draft: return ["tex", "md"]
        case .bibtex: return ["bib"]
        case .pdf: return ["pdf"]
        }
    }
    var limit: Int {
        switch self {
        case .run: return 256 * 1024
        case .packet: return 24 * 1024 * 1024
        case .exhibit: return 4 * 1024 * 1024
        case .draft: return 512 * 1024
        case .bibtex: return 2 * 1024 * 1024
        case .pdf: return 16 * 1024 * 1024
        }
    }
    var panelTitle: String {
        switch self {
        case .run: return "Import run record"
        case .packet: return "Choose a writing packet"
        case .exhibit: return "Choose a figure or table"
        case .draft: return "Choose a manuscript draft"
        case .bibtex: return "Import BibTeX reading list"
        case .pdf: return "Attach paper PDF"
        }
    }
    var panelPrompt: String {
        switch self {
        case .run: return "Import"
        case .packet: return "Open"
        case .exhibit: return "Attach"
        case .draft: return "Audit"
        case .bibtex: return "Import"
        case .pdf: return "Attach"
        }
    }
    var contentTypes: [UTType] {
        switch self {
        case .run: return [.json]
        case .packet: return [.zip]
        case .exhibit:
            return [.png, .pdf, .svg, .jpeg, .commaSeparatedText, .tabSeparatedText]
                + ["tex", "md"].compactMap { UTType(filenameExtension: $0) }
        case .draft:
            return [.plainText] + ["tex", "md"].compactMap { UTType(filenameExtension: $0) }
        case .bibtex:
            return [.plainText] + ["bib"].compactMap { UTType(filenameExtension: $0) }
        case .pdf:
            return [.pdf]
        }
    }
}

enum SelectedFileError: Error {
    case unreadable, oversized, encoding

    func message(for kind: StudyFile) -> String {
        switch (self, kind) {
        case (.unreadable, .run): return "Choose a readable JSON run file."
        case (.unreadable, .packet): return "Choose a readable writing packet ZIP."
        case (.unreadable, .exhibit): return "Choose a readable PNG, PDF, SVG, JPEG, CSV, TSV, TeX or Markdown file."
        case (.unreadable, .draft): return "Choose a readable .tex or .md manuscript draft."
        case (.unreadable, .bibtex): return "Choose a readable BibTeX (.bib) file."
        case (.unreadable, .pdf): return "Choose a readable PDF file."
        case (.oversized, .run): return "Choose a run file no larger than 256 KiB."
        case (.oversized, .packet): return "Choose a writing packet no larger than 24 MiB."
        case (.oversized, .exhibit): return "Choose a figure or table file no larger than 4 MiB."
        case (.oversized, .draft): return "Choose a manuscript draft no larger than 512 KiB."
        case (.oversized, .bibtex): return "Choose a BibTeX file no larger than 2 MiB."
        case (.oversized, .pdf): return "Choose a PDF file no larger than 16 MiB."
        case (.encoding, .draft): return "The manuscript draft must use UTF-8 text."
        case (.encoding, .bibtex): return "The BibTeX file must use UTF-8 text."
        case (.encoding, .pdf): return "This PDF has no extractable text layer. Run OCR first or choose another PDF."
        case (.encoding, _): return "The run file must use UTF-8 text."
        }
    }
}

/// Inspect and read the same descriptor. A changed file, symlink or named pipe must not bypass the size/type limits.
func readSelectedFile(_ file: URL, kind: StudyFile) throws -> Data {
    guard file.isFileURL, kind.allowedExtensions.contains(file.pathExtension.lowercased()) else { throw SelectedFileError.unreadable }
    let descriptor = Darwin.open(file.path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)
    guard descriptor >= 0 else { throw SelectedFileError.unreadable }
    let handle = FileHandle(fileDescriptor: descriptor, closeOnDealloc: true)
    defer { try? handle.close() }
    var metadata = stat()
    guard fstat(descriptor, &metadata) == 0, metadata.st_mode & S_IFMT == S_IFREG else {
        throw SelectedFileError.unreadable
    }
    let limit = kind.limit
    guard metadata.st_size <= limit else { throw SelectedFileError.oversized }
    var bytes = Data()
    while let chunk = try handle.read(upToCount: limit + 1 - bytes.count), !chunk.isEmpty {
        bytes.append(chunk)
        guard bytes.count <= limit else { throw SelectedFileError.oversized }
    }
    return bytes
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, NSWindowDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var backend: Process?
    var input: FileHandle?
    var output: Pipe?
    var pending = Data()
    let readQueue = DispatchQueue(label: "glossator.backend.read")
    let writeLock = NSLock()
    let keychainQueue = DispatchQueue(label: "glossator.keychain")
    var ready = false
    var queued: [[String: Any]] = []
    var resourceRoot: URL { Bundle.main.resourceURL! }
    var dataRoot: URL {
        if let index = CommandLine.arguments.firstIndex(of: "--data-root"), CommandLine.arguments.count > index + 1 {
            return URL(fileURLWithPath: CommandLine.arguments[index + 1], isDirectory: true)
        }
        return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Glossator", isDirectory: true)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let configuration = WKWebViewConfiguration()
        configuration.userContentController.add(self, name: "glossator")
        configuration.userContentController.addUserScript(WKUserScript(
            source: "document.documentElement.classList.add('macos-app');",
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        ))
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = false
        web = WKWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1220, height: 840),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                          backing: .buffered, defer: false)
        window.title = "Glossator"
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        window.isMovableByWindowBackground = true
        window.backgroundColor = NSColor.windowBackgroundColor
        window.minSize = NSSize(width: 760, height: 580)
        window.delegate = self
        window.contentView = web
        window.center()
        let menu = NSMenu()
        let appItem = NSMenuItem()
        menu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About Glossator", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Quit Glossator", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        let editItem = NSMenuItem()
        menu.addItem(editItem)
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(NSMenuItem.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        NSApp.mainMenu = menu
        web.loadFileURL(resourceRoot.appendingPathComponent("app/ui/index.html"), allowingReadAccessTo: resourceRoot.appendingPathComponent("app/ui"))
        startBackend()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func startBackend() {
        let python = ["/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"].first { FileManager.default.isExecutableFile(atPath: $0) }
        guard let python else { deliver(["type": "fatal", "error": "Python 3.9 or newer is required. Install Python and reopen Glossator."]); return }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: python)
        process.arguments = ["-B", "-u", resourceRoot.appendingPathComponent("app/backend/service.py").path, "--data-root", dataRoot.path]
        process.currentDirectoryURL = resourceRoot
        let stdin = Pipe(), stdout = Pipe(), stderr = Pipe()
        process.standardInput = stdin; process.standardOutput = stdout; process.standardError = stderr
        input = stdin.fileHandleForWriting
        output = stdout
        stdout.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let bytes = handle.availableData
            guard !bytes.isEmpty else { return }
            self?.readQueue.async { [weak self] in self?.receive(bytes) }
        }
        // Drain diagnostics without exposing raw provider output or storing it in the chat.
        stderr.fileHandleForReading.readabilityHandler = { handle in _ = handle.availableData }
        process.terminationHandler = { [weak self] process in
            DispatchQueue.main.async {
                self?.deliver(["type": "fatal", "error": "Local backend stopped (\(process.terminationStatus)). Reopen Glossator to restore saved work."])
            }
        }
        do {
            try process.run(); backend = process
            // The handshake is the first stdin line: the backend sends Keychain and save-panel lines only after it.
            writeLine(["type": "bridge_hello", "keychain": 1, "save_panel": 1, "pdf_text": 1])
        } catch { deliver(["type": "fatal", "error": "Could not start the local backend. Check Python installation and reopen Glossator."]) }
    }

    func receive(_ bytes: Data) {
        pending.append(bytes)
        while let newline = pending.firstIndex(of: 10) {
            let line = pending.prefix(upTo: newline)
            pending.removeSubrange(...newline)
            if let message = try? JSONSerialization.jsonObject(with: Data(line)) as? [String: Any] {
                // Bridge lines are consumed here, before deliver, and never reach the WebView.
                if let type = message["type"] as? String, bridgeTypes.contains(type) {
                    handleBridge(type, message)
                    continue
                }
                DispatchQueue.main.async { [weak self] in self?.deliver(message) }
            }
        }
    }

    func handleBridge(_ type: String, _ message: [String: Any]) {
        if type == "keychain" {
            keychainQueue.async { [weak self] in
                if let reply = ResearchKeychain.handle(message) { self?.writeLine(reply) }
            }
        } else if type == "save_panel" {
            DispatchQueue.main.async { [weak self] in self?.savePanel(message) }
        } else if type == "pdf_text" {
            DispatchQueue.global(qos: .utility).async { [weak self] in self?.pdfText(message) }
        }
        // Replies and the handshake only ever go to the backend; one coming from it is dropped.
    }

    /// The file `path` as a URL when it is a regular file inside the app data folder (symlinks resolved), else nil.
    func appDataFile(_ path: String) -> URL? {
        guard path.hasPrefix("/") else { return nil }
        let root = dataRoot.standardizedFileURL.resolvingSymlinksInPath().path
        let file = URL(fileURLWithPath: path).standardizedFileURL.resolvingSymlinksInPath()
        guard file.path.hasPrefix(root + "/"),
              (try? file.resourceValues(forKeys: [.isRegularFileKey]))?.isRegularFile == true else { return nil }
        return file
    }

    /// The text of one downloaded open-access PDF, read by PDFKit for the claim check
    /// (docs/design/specs/2026-11-20-claim-fulltext-design.md). Only files inside app data are read; at most 2 MB.
    func pdfText(_ message: [String: Any]) {
        guard let id = message["id"] as? String, id.hasPrefix("pt-"), id.count <= 64 else { return }
        var reply: [String: Any] = ["type": "pdf_text_reply", "id": id, "ok": false]
        if let path = message["path"] as? String, let file = appDataFile(path), let document = PDFDocument(url: file),
           let text = document.string {
            reply["ok"] = true
            reply["text"] = String(text.prefix(2_000_000))
        }
        writeLine(reply)
    }

    /// Lets the user save a copy of one task output (research/tasks.md). Only files inside app data can be copied.
    func savePanel(_ message: [String: Any]) {
        guard let id = message["id"] as? String, id.hasPrefix("sp-"), id.count <= 64 else { return }
        let answer = { [weak self] (ok: Bool, error: String?) in
            var reply: [String: Any] = ["type": "save_panel_reply", "id": id, "ok": ok]
            if let error { reply["error"] = error }
            self?.writeLine(reply)
        }
        let name = ((message["suggested_name"] as? String) ?? "").replacingOccurrences(of: "/", with: "-")
        guard let path = message["path"] as? String, let source = appDataFile(path), !name.isEmpty, name.count <= 255,
              let window else { answer(false, "failed"); return }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = name
        panel.canCreateDirectories = true
        panel.beginSheetModal(for: window) { result in
            guard result == .OK, let destination = panel.url else { answer(false, "cancelled"); return }
            do {
                let manager = FileManager.default
                if manager.fileExists(atPath: destination.path) {
                    // The panel already asked before replacing; swap in a full copy so a failure leaves the old file.
                    let staging = try manager.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: destination, create: true)
                    let copy = staging.appendingPathComponent(destination.lastPathComponent)
                    try manager.copyItem(at: source, to: copy)
                    _ = try manager.replaceItemAt(destination, withItemAt: copy)
                    try? manager.removeItem(at: staging)
                } else {
                    try manager.copyItem(at: source, to: destination)
                }
                answer(true, nil)
            } catch { answer(false, "failed") }
        }
    }

    /// Writes one JSON line to the backend. Serialised, because requests can come from different threads.
    @discardableResult
    func writeLine(_ message: [String: Any]) -> Bool {
        guard let backend, backend.isRunning, let input, var bytes = try? JSONSerialization.data(withJSONObject: message) else { return false }
        bytes.append(10)
        writeLock.lock(); defer { writeLock.unlock() }
        do { try input.write(contentsOf: bytes); return true } catch { return false }
    }

    func deliver(_ message: [String: Any]) {
        guard ready else { queued.append(message); return }
        guard let bytes = try? JSONSerialization.data(withJSONObject: message), let json = String(data: bytes, encoding: .utf8) else { return }
        web.evaluateJavaScript("window.glossatorReceive(\(json));", completionHandler: nil)
    }

    func send(_ message: [String: Any]) {
        guard let backend, backend.isRunning, input != nil else {
            deliver(["id": message["id"] ?? NSNull(), "error": "Local backend is unavailable. Reopen Glossator."]); return
        }
        if !writeLine(message) { deliver(["id": message["id"] ?? NSNull(), "error": "Connection to local backend closed."]) }
    }

    func chooseStudyFile(_ kind: StudyFile, finish: @escaping (URL?) -> Void) {
        let panel = NSOpenPanel()
        panel.title = kind.panelTitle
        panel.prompt = kind.panelPrompt
        panel.allowedContentTypes = kind.contentTypes
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.allowsMultipleSelection = false
        panel.resolvesAliases = false
        panel.beginSheetModal(for: window) { result in finish(result == .OK ? panel.url : nil) }
    }

    func chooseRunFile(_ finish: @escaping (URL?) -> Void) { chooseStudyFile(.run, finish: finish) }

    func chooseWritingPacket(_ finish: @escaping (URL?) -> Void) { chooseStudyFile(.packet, finish: finish) }

    func chooseExhibitFile(_ finish: @escaping (URL?) -> Void) { chooseStudyFile(.exhibit, finish: finish) }

    func chooseDraftFile(_ finish: @escaping (URL?) -> Void) { chooseStudyFile(.draft, finish: finish) }

    func chooseBibtexFile(_ finish: @escaping (URL?) -> Void) { chooseStudyFile(.bibtex, finish: finish) }

    func choosePdfFile(_ finish: @escaping (URL?) -> Void) { chooseStudyFile(.pdf, finish: finish) }

    func sendSelectedFile(id: Any, method: String, kind: StudyFile, chooseFile: (@escaping (URL?) -> Void) -> Void,
                          parameters: @escaping (URL, Data) throws -> [String: Any]) {
        chooseFile { file in
            guard let file else { self.deliver(["id": id, "result": ["cancelled": true]]); return }
            DispatchQueue.global(qos: .userInitiated).async {
                do {
                    let bytes = try readSelectedFile(file, kind: kind)
                    let params = try parameters(file, bytes)
                    DispatchQueue.main.async { self.send(["id": id, "method": method, "params": params]) }
                } catch {
                    let message = (error as? SelectedFileError ?? .unreadable).message(for: kind)
                    DispatchQueue.main.async { self.deliver(["id": id, "error": message]) }
                }
            }
        }
    }

    func importRunRecord(_ request: [String: Any], chooseFile: (@escaping (URL?) -> Void) -> Void) {
        let id = request["id"] ?? NSNull()
        guard let target = request["params"] as? [String: Any],
              Set(target.keys) == ["task_id", "brief_id", "version"],
              let task = target["task_id"] as? String, task.range(of: #"\A[A-Za-z0-9_-]{1,128}\z"#, options: .regularExpression) != nil,
              let brief = target["brief_id"] as? String, brief.range(of: #"\A[0-9a-f]{32}\z"#, options: .regularExpression) != nil,
              let number = target["version"] as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID(),
              let version = number as? Int, version > 0 else {
            deliver(["id": id, "error": "Choose a frozen protocol version to import a run."]); return
        }
        sendSelectedFile(id: id, method: "experiment_run_import", kind: .run, chooseFile: chooseFile) { _, bytes in
            guard let text = String(data: bytes, encoding: .utf8) else { throw SelectedFileError.encoding }
            return ["task_id": task, "brief_id": brief, "version": version, "record_json": text]
        }
    }

    func openWritingPacket(_ request: [String: Any], chooseFile: (@escaping (URL?) -> Void) -> Void) {
        let id = request["id"] ?? NSNull()
        guard let target = request["params"] as? [String: Any], target.isEmpty else {
            deliver(["id": id, "error": "Choose a writing packet from the file picker."]); return
        }
        sendSelectedFile(id: id, method: "manuscript_packet_open", kind: .packet, chooseFile: chooseFile) { file, bytes in
            return ["name": file.lastPathComponent, "archive_b64": bytes.base64EncodedString()]
        }
    }

    func addRunExhibit(_ request: [String: Any], chooseFile: (@escaping (URL?) -> Void) -> Void) {
        let id = request["id"] ?? NSNull()
        guard let target = request["params"] as? [String: Any],
              Set(target.keys) == ["task_id", "brief_id", "version", "run_id", "caption", "measurements"],
              let task = target["task_id"] as? String, task.range(of: #"\A[A-Za-z0-9_-]{1,128}\z"#, options: .regularExpression) != nil,
              let brief = target["brief_id"] as? String, brief.range(of: #"\A[0-9a-f]{32}\z"#, options: .regularExpression) != nil,
              let number = target["version"] as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID(),
              let version = number as? Int, version > 0,
              let runId = target["run_id"] as? String, runId.range(of: #"\A[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}\z"#, options: .regularExpression) != nil,
              let caption = target["caption"] as? String, !caption.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty, caption.count <= 4000,
              let measurements = target["measurements"] as? [String], !measurements.isEmpty,
              measurements.allSatisfy({ $0.range(of: #"\AM[1-9][0-9]*\z"#, options: .regularExpression) != nil }) else {
            deliver(["id": id, "error": "Enter a caption and select at least one measurement before choosing a figure or table."]); return
        }
        sendSelectedFile(id: id, method: "experiment_exhibit_add", kind: .exhibit, chooseFile: chooseFile) { file, bytes in
            return ["task_id": task, "brief_id": brief, "version": version, "run_id": runId,
                    "caption": caption, "measurements": measurements,
                    "name": file.lastPathComponent, "content_b64": bytes.base64EncodedString()]
        }
    }

    func auditManuscriptDraft(_ request: [String: Any], chooseFile: (@escaping (URL?) -> Void) -> Void) {
        let id = request["id"] ?? NSNull()
        guard let target = request["params"] as? [String: Any],
              Set(target.keys) == ["packet_json"],
              let packetJson = target["packet_json"] as? String, !packetJson.isEmpty, packetJson.utf8.count <= 8 * 1024 * 1024 else {
            deliver(["id": id, "error": "Select a writing packet before choosing a manuscript draft."]); return
        }
        sendSelectedFile(id: id, method: "manuscript_draft_audit", kind: .draft, chooseFile: chooseFile) { file, bytes in
            guard let text = String(data: bytes, encoding: .utf8) else { throw SelectedFileError.encoding }
            return ["packet_json": packetJson, "name": file.lastPathComponent, "draft_text": text]
        }
    }

    func importBibtexCorpus(_ request: [String: Any], chooseFile: (@escaping (URL?) -> Void) -> Void) {
        let id = request["id"] ?? NSNull()
        guard let target = request["params"] as? [String: Any],
              Set(target.keys) == ["task_id"],
              let task = target["task_id"] as? String, task.range(of: #"\A[A-Za-z0-9_-]{1,128}\z"#, options: .regularExpression) != nil else {
            deliver(["id": id, "error": "Select a research task to import a BibTeX reading list."]); return
        }
        sendSelectedFile(id: id, method: "corpus_import_bibtex", kind: .bibtex, chooseFile: chooseFile) { file, bytes in
            guard let text = String(data: bytes, encoding: .utf8) else { throw SelectedFileError.encoding }
            return ["task_id": task, "name": file.lastPathComponent, "bibtex_text": text]
        }
    }

    func attachCorpusPdf(_ request: [String: Any], chooseFile: (@escaping (URL?) -> Void) -> Void) {
        let id = request["id"] ?? NSNull()
        guard let target = request["params"] as? [String: Any],
              Set(target.keys) == ["task_id", "selection_id"],
              let task = target["task_id"] as? String, task.range(of: #"\A[A-Za-z0-9_-]{1,128}\z"#, options: .regularExpression) != nil,
              let selectionId = target["selection_id"] as? String, selectionId.range(of: #"\A[0-9a-f]{64}\z"#, options: .regularExpression) != nil else {
            deliver(["id": id, "error": "Select a Corpus paper before attaching a PDF."]); return
        }
        sendSelectedFile(id: id, method: "corpus_pdf_attach", kind: .pdf, chooseFile: chooseFile) { file, bytes in
            guard bytes.starts(with: Data("%PDF-".utf8)) else { throw SelectedFileError.unreadable }
            guard let document = PDFDocument(data: bytes),
                  let rawText = document.string,
                  !rawText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                throw SelectedFileError.encoding
            }
            return ["task_id": task, "selection_id": selectionId, "name": file.lastPathComponent,
                    "pdf_text": String(rawText.prefix(2_000_000))]
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let url = message.frameInfo.request.url,
              url.isFileURL, url.standardizedFileURL == resourceRoot.appendingPathComponent("app/ui/index.html").standardizedFileURL,
              let request = message.body as? [String: Any], let method = request["method"] as? String else { return }
        // The WebView can never take part in the Keychain or save-panel bridge.
        if let type = request["type"] as? String, bridgeTypes.contains(type) { return }
        guard allowedMethods.contains(method) else {
            deliver(["id": request["id"] ?? NSNull(), "error": "Unsupported app action."]); return
        }
        if method == "experiment_run_import" {
            importRunRecord(request, chooseFile: chooseRunFile)
            return
        }
        if method == "manuscript_packet_open" {
            openWritingPacket(request, chooseFile: chooseWritingPacket)
            return
        }
        if method == "experiment_exhibit_add" {
            addRunExhibit(request, chooseFile: chooseExhibitFile)
            return
        }
        if method == "manuscript_draft_audit" {
            auditManuscriptDraft(request, chooseFile: chooseDraftFile)
            return
        }
        if method == "corpus_import_bibtex" {
            importBibtexCorpus(request, chooseFile: chooseBibtexFile)
            return
        }
        if method == "corpus_pdf_attach" {
            attachCorpusPdf(request, chooseFile: choosePdfFile)
            return
        }
        // Forward only id, method and params, so the WebView can never add other fields to a backend line.
        send(["id": request["id"] ?? NSNull(), "method": method, "params": request["params"] ?? [String: Any]()])
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        ready = true
        let messages = queued; queued.removeAll()
        for message in messages { deliver(message) }
        web.evaluateJavaScript("window.glossatorBoot();", completionHandler: nil)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else { decisionHandler(.cancel); return }
        if url.isFileURL && url.standardizedFileURL == resourceRoot.appendingPathComponent("app/ui/index.html").standardizedFileURL {
            decisionHandler(.allow)
        } else {
            if navigationAction.navigationType == .linkActivated && ["https", "http"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
            decisionHandler(.cancel)
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) {
        send(["id": "quit", "method": "cancel", "params": [:]])
        try? input?.close()
        // EOF lets the backend stop its provider process group and persist interrupted state.
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = AppDelegate()
app.delegate = delegate
app.run()
