// Appended to the production declarations by test_native_run_picker.py.
let fixtures = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let target: [String: Any] = ["task_id": "task-1", "brief_id": String(repeating: "a", count: 32), "version": 2]
let request: [String: Any] = ["id": "42", "method": "experiment_run_import", "params": target]
let delegate = AppDelegate()
func check(_ ok: @autoclosure () -> Bool, _ failure: String) {
    if !ok() { FileHandle.standardError.write(Data((failure + "\n").utf8)); exit(1) }
}
func awaitCompletion(_ done: () -> Bool) {
    let deadline = Date().addingTimeInterval(3)
    while !done() && Date() < deadline { RunLoop.current.run(until: Date().addingTimeInterval(0.01)) }
    check(done(), "Timed out waiting for picker response")
}
check(["experiment_run_export", "experiment_run_import", "experiment_run_list"].allSatisfy(allowedMethods.contains), "Missing run method")
check(["experiment_result_get", "experiment_result_save"].allSatisfy(allowedMethods.contains), "Result comparison is unavailable in the native window")
check(allowedMethods.contains("writing_packet_export"), "Writing packet export is unavailable in the native window")
check(["experiment_exhibit_list", "experiment_exhibit_add", "experiment_exhibit_update", "experiment_exhibit_remove"].allSatisfy(allowedMethods.contains), "Missing exhibit methods")
check(["manuscript_packet_open", "manuscript_paragraph_audit", "manuscript_draft_audit"].allSatisfy(allowedMethods.contains), "Missing manuscript audit methods")
check(["corpus_import_bibtex", "prisma_log_export"].allSatisfy(allowedMethods.contains), "Missing systematic-review library methods")
check(["corpus_pdf_attach", "corpus_pdf_remove"].allSatisfy(allowedMethods.contains), "Missing local PDF methods")
check(["corpus_screen", "corpus_carry_forward"].allSatisfy(allowedMethods.contains), "Missing screening and study continuity methods")
check(["manuscript_referee_start", "manuscript_rebuttal_save", "manuscript_rebuttal_delete", "manuscript_rebuttal_draft", "manuscript_rebuttal_export"].allSatisfy(allowedMethods.contains), "Missing peer-review and rebuttal methods")
let pdfSelId = String(repeating: "a", count: 64)
let pdfRequest: [String: Any] = ["id": "pdf", "method": "corpus_pdf_attach", "params": ["task_id": "task-1", "selection_id": pdfSelId]]
for bad in [[String: Any](), ["task_id": "task-1"], ["task_id": "../bad", "selection_id": pdfSelId],
            ["task_id": "task-1", "selection_id": "not-hex"],
            ["task_id": "task-1", "selection_id": pdfSelId, "pdf_text": "injected"],
            ["task_id": "task-1", "selection_id": pdfSelId, "path": "/etc/passwd"]] {
    var invalid = pdfRequest; invalid["params"] = bad
    delegate.attachCorpusPdf(invalid) { _ in check(false, "Invalid pdf request opened a picker") }
    check(delegate.queued.last?["error"] is String, "Invalid pdf request should be rejected")
    delegate.queued.removeAll()
}
delegate.attachCorpusPdf(pdfRequest) { $0(nil) }
check((delegate.queued.last?["result"] as? [String: Bool])?["cancelled"] == true, "PDF cancellation lost")
delegate.queued.removeAll()
for name in ["large.pdf", "linked.pdf", "notpdf.pdf", "blank.pdf", "wrong.txt"] {
    delegate.attachCorpusPdf(pdfRequest) { select in select(fixtures.appendingPathComponent(name)) }
    awaitCompletion { !delegate.queued.isEmpty }
    check(delegate.queued.last?["error"] is String, "Wrong pdf input was accepted: " + name)
    delegate.queued.removeAll()
}
let bibRequest: [String: Any] = ["id": "bib", "method": "corpus_import_bibtex", "params": ["task_id": "task-1"]]
for bad in [[String: Any](), ["task_id": "../bad"], ["task_id": "task-1", "bibtex_text": "injected"], ["task_id": "task-1", "path": "/etc/passwd"]] {
    var invalid = bibRequest; invalid["params"] = bad
    delegate.importBibtexCorpus(invalid) { _ in check(false, "Invalid bibtex request opened a picker") }
    check(delegate.queued.last?["error"] is String, "Invalid bibtex request should be rejected")
    delegate.queued.removeAll()
}
delegate.importBibtexCorpus(bibRequest) { $0(nil) }
check((delegate.queued.last?["result"] as? [String: Bool])?["cancelled"] == true, "BibTeX cancellation lost")
delegate.queued.removeAll()
for name in ["large.bib", "linked.bib", "bad.bib", "wrong.txt"] {
    delegate.importBibtexCorpus(bibRequest) { select in select(fixtures.appendingPathComponent(name)) }
    awaitCompletion { !delegate.queued.isEmpty }
    check(delegate.queued.last?["error"] is String, "Wrong bibtex input was accepted: " + name)
    delegate.queued.removeAll()
}
let draftRequest: [String: Any] = ["id": "draft", "method": "manuscript_draft_audit", "params": ["packet_json": "{}"]]
for bad in [[String: Any](), ["packet_json": ""], ["packet_json": "{}", "draft_text": "injected"], ["packet_json": "{}", "path": "/etc/passwd"]] {
    var invalid = draftRequest; invalid["params"] = bad
    delegate.auditManuscriptDraft(invalid) { _ in check(false, "Invalid draft request opened a picker") }
    check(delegate.queued.last?["error"] is String, "Invalid draft request should be rejected")
    delegate.queued.removeAll()
}
delegate.auditManuscriptDraft(draftRequest) { $0(nil) }
check((delegate.queued.last?["result"] as? [String: Bool])?["cancelled"] == true, "Draft cancellation lost")
delegate.queued.removeAll()
for name in ["large.tex", "linked.tex", "bad.md", "wrong.txt"] {
    delegate.auditManuscriptDraft(draftRequest) { select in select(fixtures.appendingPathComponent(name)) }
    awaitCompletion { !delegate.queued.isEmpty }
    check(delegate.queued.last?["error"] is String, "Wrong draft input was accepted: " + name)
    delegate.queued.removeAll()
}
let exhibitTarget: [String: Any] = ["task_id": "task-1", "brief_id": String(repeating: "a", count: 32), "version": 2,
                                    "run_id": String(repeating: "1", count: 12) + "4abc8123" + String(repeating: "9", count: 12),
                                    "caption": "Two deterministic schedulers on synthetic traffic.", "measurements": ["M1"]]
let exhibitRequest: [String: Any] = ["id": "exhibit", "method": "experiment_exhibit_add", "params": exhibitTarget]
for bad in [exhibitTarget.merging(["content_b64": "e30="]) { _, v in v },
            exhibitTarget.merging(["path": "/unselected/fig.png"]) { _, v in v },
            exhibitTarget.merging(["caption": "   "]) { _, v in v },
            exhibitTarget.merging(["measurements": [String]()]) { _, v in v },
            exhibitTarget.merging(["measurements": ["E1"]]) { _, v in v }] {
    var invalid = exhibitRequest; invalid["params"] = bad
    delegate.addRunExhibit(invalid) { _ in check(false, "Invalid exhibit request opened a picker") }
    check(delegate.queued.last?["error"] is String, "Invalid exhibit request should be rejected")
    delegate.queued.removeAll()
}
delegate.addRunExhibit(exhibitRequest) { $0(nil) }
check((delegate.queued.last?["result"] as? [String: Bool])?["cancelled"] == true, "Exhibit cancellation lost")
delegate.queued.removeAll()
for name in ["large.png", "linked.png", "wrong.txt"] {
    delegate.addRunExhibit(exhibitRequest) { select in select(fixtures.appendingPathComponent(name)) }
    awaitCompletion { !delegate.queued.isEmpty }
    check(delegate.queued.last?["error"] is String, "Wrong exhibit input was accepted: " + name)
    delegate.queued.removeAll()
}
let packetRequest: [String: Any] = ["id": "packet", "method": "manuscript_packet_open", "params": [String: Any]()]
for params in [["path": "/unselected/study.zip"], ["archive_b64": "anything"]] {
    var bad = packetRequest; bad["params"] = params
    delegate.openWritingPacket(bad) { _ in check(false, "Unselected packet supplied by the page") }
    check(delegate.queued.last?["error"] is String, "Unselected packet should be rejected")
    delegate.queued.removeAll()
}
delegate.openWritingPacket(packetRequest) { $0(nil) }
check((delegate.queued.last?["result"] as? [String: Bool])?["cancelled"] == true, "Packet cancellation lost")
delegate.queued.removeAll()
for name in ["large.zip", "linked.zip", "valid.JSON"] {
    delegate.openWritingPacket(packetRequest) { select in select(fixtures.appendingPathComponent(name)) }
    awaitCompletion { !delegate.queued.isEmpty }
    check(delegate.queued.last?["error"] is String, "Wrong packet input was accepted")
    delegate.queued.removeAll()
}
for bad in [target.merging(["record_json": "{}"]) { _, v in v },
            target.merging(["path": "/unselected/record.json"]) { _, v in v },
            target.merging(["version": true]) { _, v in v },
            target.merging(["version": 0]) { _, v in v },
            target.filter { $0.key != "brief_id" }] {
    var invalid = request; invalid["params"] = bad
    delegate.importRunRecord(invalid) { _ in check(false, "Invalid request opened a picker") }
    check(delegate.queued.last?["error"] is String, "Invalid request should be rejected")
    delegate.queued.removeAll()
}
delegate.importRunRecord(request) { select in select(nil) }
check(delegate.queued.last?["id"] as? String == "42", "Cancellation lost request id")
check((delegate.queued.last?["result"] as? [String: Bool])?["cancelled"] == true, "Cancellation did not settle the request")
delegate.queued.removeAll()
for name in ["large.json", "wrong.txt", "invalid.json", "linked.json", "directory.json", "pipe.json"] {
    delegate.importRunRecord(request) { select in select(fixtures.appendingPathComponent(name)) }
    awaitCompletion { !delegate.queued.isEmpty }
    guard let error = delegate.queued.last?["error"] as? String else { check(false, "Expected read error for " + name); break }
    check(!error.contains(fixtures.path) && !error.contains(name), "Read error disclosed the selected file")
    delegate.queued.removeAll()
}

// A fixture pipe captures precisely what the selected-file handler sends to the backend.
let child = Process(), input = Pipe()
let messages = fixtures.appendingPathComponent("sent.jsonl")
FileManager.default.createFile(atPath: messages.path, contents: nil)
let sink = try FileHandle(forWritingTo: messages)
child.executableURL = URL(fileURLWithPath: "/bin/cat")
child.standardInput = input; child.standardOutput = sink
try child.run()
delegate.backend = child; delegate.input = input.fileHandleForWriting
for name in ["valid.JSON", "boundary.json"] {
    let previous = (try Data(contentsOf: messages)).count
    delegate.importRunRecord(request) { select in select(fixtures.appendingPathComponent(name)) }
    awaitCompletion { (try? Data(contentsOf: messages).dropFirst(previous).last) == 10 }
}
let previous = (try Data(contentsOf: messages)).count
delegate.openWritingPacket(packetRequest) { select in select(fixtures.appendingPathComponent("study.ZIP")) }
awaitCompletion { (try? Data(contentsOf: messages).dropFirst(previous).last) == 10 }
let beforeExhibit = (try Data(contentsOf: messages)).count
delegate.addRunExhibit(exhibitRequest) { select in select(fixtures.appendingPathComponent("figure.PNG")) }
awaitCompletion { (try? Data(contentsOf: messages).dropFirst(beforeExhibit).last) == 10 }
let beforeDraft = (try Data(contentsOf: messages)).count
delegate.auditManuscriptDraft(draftRequest) { select in select(fixtures.appendingPathComponent("paper.TEX")) }
awaitCompletion { (try? Data(contentsOf: messages).dropFirst(beforeDraft).last) == 10 }
let beforeBib = (try Data(contentsOf: messages)).count
delegate.importBibtexCorpus(bibRequest) { select in select(fixtures.appendingPathComponent("reading.BIB")) }
awaitCompletion { (try? Data(contentsOf: messages).dropFirst(beforeBib).last) == 10 }
let beforePdf = (try Data(contentsOf: messages)).count
delegate.attachCorpusPdf(pdfRequest) { select in select(fixtures.appendingPathComponent("paywalled.PDF")) }
awaitCompletion { (try? Data(contentsOf: messages).dropFirst(beforePdf).last) == 10 }
try input.fileHandleForWriting.close()
child.waitUntilExit(); try sink.close()
let lines = try String(contentsOf: messages, encoding: .utf8).split(separator: "\n")
let pdfSent = try JSONSerialization.jsonObject(with: Data(lines.last!.utf8)) as! [String: Any]
let pdfParams = pdfSent["params"] as! [String: String]
check(pdfSent["method"] as? String == "corpus_pdf_attach" && pdfSent["id"] as? String == "pdf", "Lost pdf RPC")
check(pdfParams["task_id"] == "task-1" && pdfParams["selection_id"] == pdfSelId && pdfParams["name"] == "paywalled.PDF", "Incorrect pdf metadata")
check((pdfParams["pdf_text"] ?? "").contains("Hello paywalled study"), "PDFKit text extraction failed")
check(!String(lines.last!).contains(fixtures.path), "PDF path disclosed")
let bibSent = try JSONSerialization.jsonObject(with: Data(lines[lines.count - 2].utf8)) as! [String: Any]
let bibParams = bibSent["params"] as! [String: String]
let bibText = try String(contentsOf: fixtures.appendingPathComponent("reading.BIB"), encoding: .utf8)
check(bibSent["method"] as? String == "corpus_import_bibtex" && bibSent["id"] as? String == "bib", "Lost bibtex RPC")
check(bibParams == ["task_id": "task-1", "name": "reading.BIB", "bibtex_text": bibText], "Incorrect bibtex payload")
check(!String(lines[lines.count - 2]).contains(fixtures.path), "BibTeX path disclosed")
let draftSent = try JSONSerialization.jsonObject(with: Data(lines[lines.count - 3].utf8)) as! [String: Any]
let draftParams = draftSent["params"] as! [String: String]
let draftText = try String(contentsOf: fixtures.appendingPathComponent("paper.TEX"), encoding: .utf8)
check(draftSent["method"] as? String == "manuscript_draft_audit" && draftSent["id"] as? String == "draft", "Lost draft RPC")
check(draftParams == ["packet_json": "{}", "name": "paper.TEX", "draft_text": draftText], "Incorrect draft payload")
check(!String(lines[lines.count - 3]).contains(fixtures.path), "Draft path disclosed")
let exhibitSent = try JSONSerialization.jsonObject(with: Data(lines[lines.count - 4].utf8)) as! [String: Any]
let exhibitParams = exhibitSent["params"] as! [String: Any]
let figureBytes = try Data(contentsOf: fixtures.appendingPathComponent("figure.PNG"))
check(exhibitSent["method"] as? String == "experiment_exhibit_add" && exhibitSent["id"] as? String == "exhibit", "Lost exhibit RPC")
check(exhibitParams["name"] as? String == "figure.PNG" && exhibitParams["content_b64"] as? String == figureBytes.base64EncodedString(), "Incorrect exhibit payload")
check(!String(lines[lines.count - 4]).contains(fixtures.path), "Exhibit path disclosed")
let packetSent = try JSONSerialization.jsonObject(with: Data(lines[lines.count - 5].utf8)) as! [String: Any]
let packetParams = packetSent["params"] as! [String: String]
let selectedBytes = try Data(contentsOf: fixtures.appendingPathComponent("study.ZIP"))
check(packetSent["method"] as? String == "manuscript_packet_open" && packetSent["id"] as? String == "packet", "Lost packet RPC")
check(packetParams == ["name": "study.ZIP", "archive_b64": selectedBytes.base64EncodedString()], "Incorrect packet payload or path leak")
check(lines.count == 7 && delegate.queued.isEmpty, "Expected seven successful requests")
for (line, name) in zip(lines, ["valid.JSON", "boundary.json"]) {
    let sent = try JSONSerialization.jsonObject(with: Data(line.utf8)) as! [String: Any]
    let params = sent["params"] as! [String: Any]
    let expected = try String(contentsOf: fixtures.appendingPathComponent(name), encoding: .utf8)
    check(sent["id"] as? String == "42" && sent["method"] as? String == "experiment_run_import", "Lost original RPC")
    check(Set(params.keys) == Set(target.keys).union(["record_json"]), "Unexpected fields in backend request")
    check(params["task_id"] as? String == "task-1" && params["brief_id"] as? String == target["brief_id"] as? String &&
          params["version"] as? Int == 2, "Lost selected protocol target")
    check(params["record_json"] as? String == expected && !line.contains(fixtures.path), "File contents lost or path disclosed")
}
print("Picker checks passed")
