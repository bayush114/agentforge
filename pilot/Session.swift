import Darwin
import SwiftUI

struct Turn: Identifiable, Codable {
  var id = UUID()
  var question: String
  var answer = ""
  var model = ""
  var role = ""
  var note = ""
  var verification: String?
  var sources: String?
  var routing: String?
  var complete = false
}
struct Conversation: Identifiable, Codable {
  var id = UUID()
  var updated = Date()
  var turns: [Turn] = []
  var filename = ""
  var document = ""
  var title: String { String((turns.first?.question ?? "New conversation").prefix(65)) }
}
private struct ChatResponseChoices: Codable, Equatable {
  var model: String?
  var autoDocs: Bool?
}

private struct ResponseDefaults: Codable, Equatable {
  var autoDocs = false
  var chats: [String: ChatResponseChoices] = [:]
}

struct Request: Encodable {
  let question, role: String
  var model: String
  let document, style: String
  let history: [[String]]
  let referenceNotes: Bool
  let repository: [String: String]?
  let learning: String
  let dailyContext: Bool
  var deepRouting: Bool

  enum CodingKeys: String, CodingKey {
    case question, role, model, document, style, history
    case referenceNotes = "reference_notes"
    case dailyContext = "daily_context"
    case deepRouting = "deep_routing"
    case repository, learning
  }
}

func pressureOK() -> Bool {
  var level: Int32 = 0
  var size = MemoryLayout.size(ofValue: level)
  return sysctlbyname("kern.memorystatus_vm_pressure_level", &level, &size, nil, 0) == 0
    && level == 1
}

func swapUsed() -> UInt64? {
  var usage = xsw_usage()
  var size = MemoryLayout.size(ofValue: usage)
  guard sysctlbyname("vm.swapusage", &usage, &size, nil, 0) == 0 else { return nil }
  return usage.xsu_used
}

func swapWithinBudget(_ start: UInt64?, _ now: UInt64?) -> Bool {
  guard let start, let now else { return false }
  return now <= start || now - start <= 512 * 1024 * 1024
}

func thermalReadingOK(_ report: String) -> Bool {
  let limits = #"CPU_(?:Speed|Scheduler|Power|Performance)_Limit\s*=\s*(\d+)"#
  let warnings = #"(?im)^\s*(?:Thermal|Performance) warning level\s*[:=]\s*(\d+)"#
  func readings(_ pattern: String) -> [Int] {
    let re = try! NSRegularExpression(pattern: pattern)
    return re.matches(in: report, range: NSRange(report.startIndex..., in: report)).compactMap {
      guard let range = Range($0.range(at: 1), in: report) else { return nil }
      return Int(report[range])
    }
  }
  return readings(limits).allSatisfy { $0 >= 100 } && readings(warnings).allSatisfy { $0 == 0 }
}

func checkThermalBudget() -> Bool {
  let proc = Process(), pipe = Pipe(), ended = DispatchSemaphore(value: 0)
  proc.executableURL = URL(fileURLWithPath: "/usr/bin/pmset")
  proc.arguments = ["-g", "therm"]
  proc.environment = ["PATH": "/usr/bin:/bin", "LANG": "C"]
  proc.standardOutput = pipe
  proc.standardError = FileHandle.nullDevice
  proc.terminationHandler = { _ in ended.signal() }
  do { try proc.run(); try pipe.fileHandleForWriting.close() } catch { return false }
  guard ended.wait(timeout: .now() + 2) == .success else {
    if proc.isRunning { kill(proc.processIdentifier, SIGKILL) }
    return false
  }
  guard proc.terminationStatus == 0,
    let text = String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8),
    !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
  else { return false }
  return thermalReadingOK(text)
}

@MainActor final class Session: ObservableObject {
  @Published var deleting: UUID?
  @Published var settings = false
  @Published var showSource = false
  @Published var chats = [Conversation]()
  @Published var selected: UUID?
  @Published var draft = ""
  @Published var role = "Auto"
  @Published private(set) var model = "Auto"
  @Published var busy = false
  @Published var status = "Ready"
  @Published var notice = ""
  @Published var style = ""
  @Published private(set) var referenceNotes = false
  @Published private(set) var autoDocsDefault = false
  @Published var learning = "Standard"
  @Published var deepRouting = false
  @Published var repository: RepositorySnapshot?
  @Published var repositoryPreview: RepositorySnapshot?
  @Published var excludedRepositoryFiles = Set<String>()
  @Published var repositoryEvidence: [UUID: String] = [:]
  @Published var resident = ""
  @Published var query = ""
  let root: URL
  let stored: URL
  var failedStore = false
  var child: Process?
  private var input: FileHandle?
  var idleTimer: Timer?
  var guardTimer: Timer?
  var started = Date()
  var initialSwap: UInt64?
  private var pending: Request?
  private var responseDefaults = ResponseDefaults()
  private var draftResponseChoices = ChatResponseChoices()
  var switching = false
  private var turnClock = 0.0
  private var progressClock = 0.0
  private var turnLimit = 120.0
  private var modelID = ""
  private var fallbackClock: Double?
  private var healthClock = 0.0
  private var healthPending = false
  private var requestID = UUID()
  var firstVisible: Double?
  private var validatingPython = false
  #if SMOKE
    var sampleCount: Int?
    var repairCount = 0
    var promptCount: Int?
    var readyElapsed: Double?
  #endif
  var current: Conversation? { chats.first { $0.id == selected } }
  var index: Int? { chats.firstIndex { $0.id == selected } }
  static let learningModes = ["Standard", "Guided", "Concise"]
  private static let models = ["Auto", "oss-native", "inkling", "9b", "7b"]
  static let roles = [
    "Auto", "General", "Learn", "Design", "Debug", "Review", "Code", "Plan", "Document",
    "Find docs",
  ]
  var hasReasoner: Bool {
    let directory = root.appendingPathComponent("Runtime/gguf")
    return ["oss-native.gguf", "inference.dylib"].allSatisfy { name in
      FileManager.default.isReadableFile(atPath: directory.appendingPathComponent(name).path)
    }
  }
  var hasDeepReasoner: Bool {
    let directory = root.appendingPathComponent("Runtime/deep-inkling")
    return ["inkling.gguf", "inference.dylib", "verified-inkling.json"].allSatisfy { name in
      FileManager.default.isReadableFile(atPath: directory.appendingPathComponent(name).path)
    }
  }
  var offersDeepRouting: Bool {
    #if SMOKE || VERIFIED_DEEP_ROUTING
      return true
    #else
      return false
    #endif
  }
  let home = FileManager.default.homeDirectoryForCurrentUser
  init() {
    let regularRoot = home.appendingPathComponent("Library/Application Support/AgentForge")
    #if SMOKE
      root = ProcessInfo.processInfo.environment["FORGE_SMOKE_ROOT"]
        .map { URL(fileURLWithPath: $0, isDirectory: true) } ?? regularRoot
      let temp = FileManager.default.temporaryDirectory
      let requested = ProcessInfo.processInfo.environment["FORGE_SMOKE_PROFILE"]
        .map { URL(fileURLWithPath: $0, isDirectory: true).resolvingSymlinksInPath() }
      let temporaryRoot = temp.resolvingSymlinksInPath().path + "/"
      let profile = requested.flatMap { url in
        url.path.hasPrefix(temporaryRoot) && url.lastPathComponent.hasPrefix("ForgeQA-")
          ? url : nil
      } ?? temp.appendingPathComponent("ForgeQA-" + UUID().uuidString)
      stored = profile.appendingPathComponent("sessions.json")
    #else
      root = regularRoot
      stored = root.appendingPathComponent("Personal/sessions.json")
    #endif
    loadResponseDefaults()
    load()
    loadLearning()
    loadRouting()
    guardTimer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
      Task { @MainActor in self?.watch() }
    }
  }
  private var learningURL: URL {
    stored.deletingLastPathComponent().appendingPathComponent("learning.json")
  }
  private var routingURL: URL {
    stored.deletingLastPathComponent().appendingPathComponent("routing.json")
  }
  private var responseDefaultsURL: URL {
    stored.deletingLastPathComponent().appendingPathComponent("reply-preferences.json")
  }
  private var replyChoices: ChatResponseChoices {
    if let selected { return responseDefaults.chats[selected.uuidString] ?? ChatResponseChoices() }
    return draftResponseChoices
  }
  var hasReferenceNotesOverride: Bool { replyChoices.autoDocs != nil }

  private func loadResponseDefaults() {
    if let data = try? Data(contentsOf: responseDefaultsURL),
      let value = try? JSONDecoder().decode(ResponseDefaults.self, from: data)
    {
      responseDefaults = value
      autoDocsDefault = value.autoDocs
    }
    applyReplyChoices()
  }
  private func applyReplyChoices() {
    let choices = replyChoices
    model = choices.model.flatMap { Self.models.contains($0) ? $0 : nil } ?? "Auto"
    referenceNotes = choices.autoDocs ?? autoDocsDefault
  }
  @discardableResult
  private func saveResponseDefaults(_ value: ResponseDefaults) -> Bool {
    guard value != responseDefaults else { return true }
    do {
      try JSONEncoder().encode(value).write(to: responseDefaultsURL, options: .atomic)
      try FileManager.default.setAttributes(
        [.posixPermissions: 0o600], ofItemAtPath: responseDefaultsURL.path)
      responseDefaults = value
      autoDocsDefault = value.autoDocs
      return true
    } catch {
      notice = "Could not save local response preferences."
      return false
    }
  }
  private func saveChatChoices(_ choices: ChatResponseChoices, for id: UUID) -> Bool {
    var value = responseDefaults
    value.chats[id.uuidString] = choices == ChatResponseChoices() ? nil : choices
    return saveResponseDefaults(value)
  }
  private func updateReplyChoices(_ update: (inout ChatResponseChoices) -> Void) {
    guard !busy else { return }
    var choices = replyChoices
    update(&choices)
    if let selected {
      guard saveChatChoices(choices, for: selected) else { return }
    } else {
      draftResponseChoices = choices
    }
    applyReplyChoices()
  }
  func setAutoDocsDefault(_ enabled: Bool) {
    guard !busy else { return }
    var value = responseDefaults
    value.autoDocs = enabled
    guard saveResponseDefaults(value) else { return }
    referenceNotes = replyChoices.autoDocs ?? autoDocsDefault
  }
  func setReferenceNotes(_ enabled: Bool?) {
    updateReplyChoices { $0.autoDocs = enabled }
  }
  func setModel(_ key: String) {
    guard Self.models.contains(key) else { return }
    updateReplyChoices { $0.model = key == "Auto" ? nil : key }
  }
  private func selectCreatedChat(_ id: UUID) {
    if selected == nil { _ = saveChatChoices(draftResponseChoices, for: id) }
    draftResponseChoices = ChatResponseChoices()
    selected = id
    applyReplyChoices()
  }

  func loadRouting() {
    if let data = try? Data(contentsOf: routingURL),
      let enabled = try? JSONDecoder().decode(Bool.self, from: data)
    { deepRouting = offersDeepRouting && enabled }
  }
  func setRouting(_ enabled: Bool) {
    guard offersDeepRouting, !busy else { return }
    do {
      try JSONEncoder().encode(enabled).write(to: routingURL, options: .atomic)
      try FileManager.default.setAttributes(
        [.posixPermissions: 0o600], ofItemAtPath: routingURL.path)
      deepRouting = enabled
    } catch { notice = "Could not save the local routing preference." }
  }
  func loadLearning() {
    guard let data = try? Data(contentsOf: learningURL),
      let value = try? JSONDecoder().decode(String.self, from: data),
      Self.learningModes.contains(value)
    else { return }
    learning = value
  }
  func setLearning(_ value: String) {
    guard Self.learningModes.contains(value) else { return }
    do {
      try JSONEncoder().encode(value).write(to: learningURL, options: .atomic)
      try FileManager.default.setAttributes(
        [.posixPermissions: 0o600], ofItemAtPath: learningURL.path)
      learning = value
    } catch { notice = "Could not save the local learning preference." }
  }
  func previewRepository(_ url: URL) {
    guard !busy else { return }
    do {
      repositoryPreview = try RepositorySnapshot.read(url, home: home)
      notice = ""
    } catch { notice = error.localizedDescription }
  }
  func useRepository(_ snapshot: RepositorySnapshot) {
    guard !busy else { return }
    if current == nil || current?.turns.isEmpty == false {
      let chat = Conversation()
      chats.insert(chat, at: 0)
      selectCreatedChat(chat.id)
    }
    repository = snapshot
    repositoryEvidence = [:]
    repositoryPreview = nil
  }
  func detachRepository() {
    guard !busy else { return }
    repository = nil
    repositoryEvidence = [:]
    notice = "Repository snapshot removed. Saved replies may still quote excerpts."
  }
  func load() {
    do {
      let dir = stored.deletingLastPathComponent()
      try FileManager.default.createDirectory(
        at: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
      guard FileManager.default.fileExists(atPath: stored.path) else { return }
      chats = try JSONDecoder().decode([Conversation].self, from: Data(contentsOf: stored))
      selected = chats.first?.id
      applyReplyChoices()
    } catch {
      failedStore = true
      notice =
        "Could not read local history. Saving is disabled to protect the original. See troubleshooting."
    }
  }
  func save() {
    guard !failedStore else { return }
    do {
      try JSONEncoder().encode(chats.filter { !$0.turns.isEmpty || !$0.filename.isEmpty }).write(
        to: stored, options: .atomic)
      try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: stored.path)
    } catch { notice = "Local save failed. Check available storage before quitting." }
  }
  func choose(_ id: UUID?) {
    guard !busy else { return }
    if id != selected {
      repository = nil
      repositoryEvidence = [:]
    }
    selected = id
    draft = ""
    style = ""
    draftResponseChoices = ChatResponseChoices()
    applyReplyChoices()
    role = "Auto"
    notice = ""
  }
  func remove(_ id: UUID) {
    guard !busy else { return }
    chats.removeAll { $0.id == id }
    if selected == id { choose(nil) }
    _ = saveChatChoices(ChatResponseChoices(), for: id)
    save()
  }
  func attach(_ url: URL) {
    guard !busy else { return }
    do {
      let path = url.standardizedFileURL.path
      guard !path.hasPrefix(home.path + "/Library/CloudStorage/"),
        !path.hasPrefix(home.path + "/Library/Mobile Documents/"),
        try url.resourceValues(forKeys: [.volumeIsLocalKey]).volumeIsLocal == true
      else {
        notice = "Choose local personal text outside synced storage."
        return
      }
      let values = try url.resourceValues(forKeys: [
        .isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey, .isUbiquitousItemKey,
      ])
      let name = url.lastPathComponent
      guard url.isFileURL, values.isRegularFile == true, values.isSymbolicLink != true,
        values.isUbiquitousItem != true, (values.fileSize ?? .max) <= 131072,
        ["md", "txt", "markdown"].contains(url.pathExtension.lowercased()), !name.hasPrefix(".")
      else {
        notice = "Use a local, regular .txt or .md file up to 128 KiB."
        return
      }
      let handle = try FileHandle(forReadingFrom: url)
      defer { try? handle.close() }
      let data = try handle.read(upToCount: 131073) ?? Data()
      guard data.count <= 131072, let text = String(data: data, encoding: .utf8),
        !text.contains("\0"), !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
      else {
        notice = "Select a nonempty UTF-8 text file up to 128 KiB."
        return
      }
      guard
        (name + "\n" + text).range(
          of:
            #"(?i)secret|credential|password|private_key|access_token|api_key|-----BEGIN .* KEY|gh[pousr]_|sk-[a-z0-9]{18}"#,
          options: .regularExpression) == nil
      else {
        notice = "Possible sensitive content. Choose a sanitized file."
        return
      }
      if current == nil || current?.turns.isEmpty == false {
        repository = nil
        repositoryEvidence = [:]
        let chat = Conversation()
        chats.insert(chat, at: 0)
        selectCreatedChat(chat.id)
      }
      guard let i = index else { return }
      chats[i].filename = name
      chats[i].document = text
      notice = ""
      save()
    } catch { notice = "Cannot open that document. Choose a local text file." }
  }
  func detach() {
    guard let i = index, !busy else { return }
    chats[i].filename = ""
    chats[i].document = ""
    if chats[i].turns.isEmpty && repository == nil {
      remove(chats[i].id)
      return
    }
    save()
    notice =
      "Attachment removed. Previous messages may still quote it. Delete the chat to remove those too."
  }
  func send() {
    let q = draft.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !busy, !q.isEmpty, !failedStore else { return }
    guard q.utf8.count <= 20000 else {
      notice = "Shorten your message to 20,000 UTF-8 bytes."
      return
    }
    guard pressureOK(), let swap = swapUsed() else {
      stop("Memory pressure is high or unavailable. Close other large apps and retry.")
      return
    }
    initialSwap = swap
    notice = ""
    let existing = index
    var chat = existing.map { chats.remove(at: $0) } ?? Conversation()
    let history = chat.turns.filter { $0.complete }.suffix(7).map { [$0.question, $0.answer] }
    let source = role == "Find docs" ? nil : repository?.files
    let req = Request(
      question: q, role: role, model: model, document: chat.document,
      style: String(style.prefix(500)), history: history, referenceNotes: referenceNotes,
      repository: source, learning: learning, dailyContext: source != nil,
      deepRouting: offersDeepRouting && deepRouting)
    chat.turns.append(Turn(question: q))
    chat.updated = Date()
    chats.insert(chat, at: 0)
    if existing == nil { selectCreatedChat(chat.id) }
    save()
    draft = ""
    busy = true
    idleTimer?.invalidate()
    started = Date()
    turnClock = ProcessInfo.processInfo.systemUptime
    progressClock = turnClock
    healthClock = 0
    healthPending = false
    requestID = UUID()
    modelID = model == "inkling" ? model : ""
    turnLimit = modelID == "inkling" ? 420 : 120
    fallbackClock = nil
    firstVisible = nil
    validatingPython = false
    #if SMOKE
      sampleCount = nil
      repairCount = 0
      promptCount = nil
      readyElapsed = nil
    #endif
    status = "Selecting local model…"
    pending = req
    switching = false
    dispatchRequest()
  }
  func launch() throws {
    guard let resources = Bundle.main.resourceURL else { throw CocoaError(.fileNoSuchFile) }
    let env = root.appendingPathComponent("Runtime")
    let py = env.appendingPathComponent("bin/python")
    let hub = home.appendingPathComponent(".cache/huggingface/hub")
    let pipe = Pipe()
    let replies = Pipe()
    let proc = Process()
    proc.executableURL = URL(fileURLWithPath: "/usr/bin/sandbox-exec")
    proc.arguments = [
      "-D", "CODE=" + resources.path, "-D", "ENV=" + env.path,
      "-D", "PYTHON=" + py.resolvingSymlinksInPath().path,
      "-D", "HUB=" + hub.path,
      "-D", "WEIGHTS9=" + hub.path + "/models--mlx-community--Qwen3.5-9B-4bit",
      "-D", "WEIGHTS7=" + hub.path + "/models--mlx-community--Qwen2.5-Coder-7B-Instruct-4bit",
      "-f", resources.path + "/pilot/worker.sb", py.path, "-BIu",
      resources.path + "/pilot/worker.py",
    ]
    proc.environment = [
      "HOME": home.path, "PATH": "/usr/bin:/bin", "HF_HUB_CACHE": hub.path, "HF_HUB_OFFLINE": "1",
      "HF_HUB_DISABLE_TELEMETRY": "1", "TOKENIZERS_PARALLELISM": "false", "LANG": "en_US.UTF-8",
    ]
    proc.currentDirectoryURL = resources
    proc.standardInput = pipe
    proc.standardOutput = replies
    proc.standardError = FileHandle.nullDevice
    try proc.run()
    child = proc
    input = pipe.fileHandleForWriting
    let reader = replies.fileHandleForReading
    Task { [weak self] in
      do {
        for try await line in reader.bytes.lines {
          guard let self, self.child === proc else { break }
          self.receive(line)
        }
      } catch {}
      if let self, self.child === proc {
        if !self.tryRegularFallback("Inkling worker exited before answering.") {
          self.stop("Local worker exited. Check setup and memory, then retry.")
        }
      }
    }
  }
  func dispatchRequest() {
    do {
      if child == nil { try launch() }
      guard let request = pending, let writer = input, let proc = child else {
        throw CocoaError(.fileNoSuchFile)
      }
      var data = try JSONEncoder().encode(request)
      data.append(10)
      let requestLine = data
      DispatchQueue.global().async {
        do { try writer.write(contentsOf: requestLine) } catch {
          Task { @MainActor in
            if self.child === proc { self.stop("Local worker unavailable. Try again.") }
          }
        }
      }
    } catch { stop("Unable to launch the local worker. Check the installation.") }
  }
  func receive(_ line: String) {
    guard busy, let r = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any],
      let i = index
    else { return }
    let j = chats[i].turns.count - 1
    if let error = r["error"] as? String {
      if r["recoverable"] as? Bool != true || !tryRegularFallback("Inkling stopped before answering.") {
        stop(error)
      }
      return
    }
    if let key = r["model_id"] as? String {
      modelID = key
      if key == "inkling" {
        turnLimit = r["reload"] != nil || r["loading"] as? Bool == true ? 420 : 180
      } else if fallbackClock == nil {
        turnLimit = 120
      }
    }
    if let warning = r["route_notice"] as? String { notice = warning }
    if fallbackClock == nil, let reason = r["route_reason"] as? String {
      chats[i].turns[j].routing = [reason, r["route_notice"] as? String].compactMap { $0 }
        .joined(separator: " ")
    }
    if r["reload"] != nil {
      if switching {
        stop("Could not switch models.")
        return
      }
      switching = true
      status = "Unloading and switching local models…"
      release()
      dispatchRequest()
      return
    }
    if let m = r["model"] as? String, let role = r["role"] as? String {
      chats[i].turns[j].model = m
      chats[i].turns[j].role = role
      status = r["loading"] as? Bool == true
        ? (modelID == "inkling" ? "Warming Inkling…" : "Loading local model…") : "Preparing context…"
    }
    if r["lookup"] != nil {
      status = "Searching local notes…"
      chats[i].turns[j].note = "Bundled summaries · no model call"
    }
    if r["checked"] != nil {
      status = modelID == "clarify" ? "Clarifying the request…" : "Checking example…"
      chats[i].turns[j].note = modelID == "clarify" ? "Local routing · no model call"
        : "Supplied example only · no model call"
    }
    if let phase = r["phase"] as? String, modelID == "inkling" {
      progressClock = ProcessInfo.processInfo.systemUptime
      if phase == "prefill" { status = "Reading context with Inkling…" }
    }
    if r["progress"] != nil { progressClock = ProcessInfo.processInfo.systemUptime }
    if r["repairing"] != nil {
      #if SMOKE
        repairCount += 1
      #endif
      status = "Checking Python restrictions and revising once…"
      progressClock = ProcessInfo.processInfo.systemUptime
    }
    if r["ready"] != nil {
      validatingPython = r["validating_python"] as? Bool == true
      #if SMOKE
        promptCount = r["prompt"] as? Int
        readyElapsed = Date().timeIntervalSince(started)
      #endif
      resident = chats[i].turns[j].model
      status = modelID == "inkling" ? "Preparing Inkling’s reply…"
        : resident.contains("GPT-OSS") ? "Reasoning locally…" : "Generating locally…"
      progressClock = ProcessInfo.processInfo.systemUptime
      chats[i].turns[j].note = r["note"] as? String ?? ""
    }
    if let sources = r["sources"] as? String { chats[i].turns[j].sources = sources }
    if let evidence = r["repository_sources"] as? String {
      repositoryEvidence[chats[i].turns[j].id] = evidence
    }
    if let verification = r["verification"] as? String {
      chats[i].turns[j].verification = verification
    }
    if let delta = r["delta"] as? String {
      if firstVisible == nil && !delta.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
        firstVisible = Date().timeIntervalSince(started)
        status = "Generating locally…"
      }
      progressClock = ProcessInfo.processInfo.systemUptime
      chats[i].turns[j].answer += delta
    }
    if r["done"] != nil {
      #if SMOKE
        sampleCount = r["count"] as? Int
      #endif
      if let citations = r["citations"] as? String {
        chats[i].turns[j].note = [chats[i].turns[j].note, citations].filter { !$0.isEmpty }
          .joined(separator: " · ")
      }
      if let format = r["format"] as? String {
        switch format {
        case "valid": chats[i].turns[j].note += " · JSON format checked"
        case "normalized": chats[i].turns[j].note += " · JSON format repaired"
        case "invalid": chats[i].turns[j].note += " · Requested JSON did not match"
        default: break
        }
      }
      let limited = r["limit"] as? Bool == true
      let constraintFailure = r["constraint_failure"] as? String
      if constraintFailure == nil && firstVisible == nil
        && tryRegularFallback("Inkling produced no visible answer.") { return }
      chats[i].turns[j].complete = !limited && constraintFailure == nil && firstVisible != nil
      if let constraintFailure {
        notice = "Could not produce Python that passed the requested syntax checks (\(constraintFailure))."
        chats[i].turns[j].note = notice
      } else if limited {
        notice = "Generation limit reached. Ask for a shorter answer."
      }
      if constraintFailure == nil && firstVisible == nil {
        notice = r["no_visible"] as? String == "length"
          ? "The model used its generation limit before producing an answer. Reuse the question or choose another local model."
          : "The model stopped before producing a visible answer. Reuse the question or choose another local model."
      }
      status = "Ready"
      busy = false
      pending = nil
      save()
      idleTimer = Timer.scheduledTimer(withTimeInterval: 300, repeats: false) { [weak self] _ in
        Task { @MainActor in if let self, !self.busy { self.release() } }
      }
    }
  }
  private var thermalStateOK: Bool {
    switch ProcessInfo.processInfo.thermalState {
    case .nominal, .fair: return true
    default: return false
    }
  }
  private func tryRegularFallback(_ reason: String) -> Bool {
    let now = ProcessInfo.processInfo.systemUptime
    guard busy, modelID == "inkling", fallbackClock == nil, firstVisible == nil, !validatingPython,
      hasReasoner, pressureOK(), swapWithinBudget(initialSwap, swapUsed()), thermalStateOK,
      now - turnClock < turnLimit - 3, var request = pending, let i = index
    else { return false }
    release()
    fallbackClock = now
    modelID = ""
    progressClock = now
    request.model = "oss-native"
    request.deepRouting = false
    pending = request
    status = "Switching to GPT-OSS…"
    notice = reason + " Using GPT-OSS for this answer."
    let j = chats[i].turns.count - 1
    chats[i].turns[j].routing = notice
    chats[i].turns[j].answer = ""
    chats[i].turns[j].note = ""
    dispatchRequest()
    return true
  }
  private func checkDeepHealth(_ now: Double) {
    guard !healthPending, now - healthClock >= 3 else { return }
    healthPending = true
    healthClock = now
    let id = requestID
    DispatchQueue.global(qos: .utility).async { [weak self] in
      let healthy = checkThermalBudget()
      Task { @MainActor in
        guard let self, self.requestID == id else { return }
        self.healthPending = false
        if self.busy && self.modelID == "inkling" && !healthy {
          self.stop("Inkling stopped because thermal or CPU headroom could not be verified.")
        }
      }
    }
  }
  func watch(pressure: Bool = pressureOK(), swap: UInt64? = swapUsed()) {
    if child != nil && !pressure {
      stop("Model released due to memory pressure. Retry after pressure returns to normal.")
      return
    }
    if busy && !swapWithinBudget(initialSwap, swap) {
      stop("Stopped because swap grew by over 512 MiB or could not be read. Try a smaller local model.")
      return
    }
    if child != nil && (modelID == "inkling" || resident.contains("Inkling")) && !thermalStateOK {
      stop("Inkling released due to thermal pressure. Retry when the Mac cools.")
      return
    }
    guard busy else { return }
    let now = ProcessInfo.processInfo.systemUptime
    if now - turnClock >= turnLimit || fallbackClock.map({ now - $0 >= 120 }) == true {
      stop("The local time limit was reached. Retry with a smaller request or choose GPT-OSS.")
      return
    }
    if modelID == "inkling" {
      checkDeepHealth(now)
      if now - progressClock >= 115 && !tryRegularFallback("Inkling stopped making progress.") {
        stop("Inkling stopped making progress. The question is saved. Choose GPT-OSS to retry.")
      }
    }
  }
  #if SMOKE
    func expireForSmoke() { turnClock -= 421; watch() }
  #endif
  func release() {
    let proc = child
    child = nil
    input = nil
    idleTimer?.invalidate()
    if let proc, proc.isRunning {
      kill(proc.processIdentifier, SIGKILL)
      proc.waitUntilExit()
    }
    resident = ""
  }
  func stop(_ reason: String = "Stopped. Your question is saved.") {
    release()
    if busy {
      busy = false
      pending = nil
      save()
    }
    status = "Ready"
    notice = reason
  }
}
