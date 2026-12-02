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
check(["manuscript_packet_open", "manuscript_paragraph_audit"].allSatisfy(allowedMethods.contains), "Missing manuscript audit methods")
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
try input.fileHandleForWriting.close()
child.waitUntilExit(); try sink.close()
let lines = try String(contentsOf: messages, encoding: .utf8).split(separator: "\n")
let packetSent = try JSONSerialization.jsonObject(with: Data(lines.last!.utf8)) as! [String: Any]
let packetParams = packetSent["params"] as! [String: String]
let selectedBytes = try Data(contentsOf: fixtures.appendingPathComponent("study.ZIP"))
check(packetSent["method"] as? String == "manuscript_packet_open" && packetSent["id"] as? String == "packet", "Lost packet RPC")
check(packetParams == ["name": "study.ZIP", "archive_b64": selectedBytes.base64EncodedString()], "Incorrect packet payload or path leak")
check(lines.count == 3 && delegate.queued.isEmpty, "Expected two successful requests")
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
