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
struct Request: Encodable {
  let question, role, model, document, style: String
  let history: [[String]]
  let referenceNotes: Bool
  let repository: [String: String]?
  let learning: String
  let dailyContext: Bool

  enum CodingKeys: String, CodingKey {
    case question, role, model, document, style, history
    case referenceNotes = "reference_notes"
    case dailyContext = "daily_context"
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

@MainActor final class Session: ObservableObject {
  @Published var deleting: UUID?
  @Published var settings = false
  @Published var showSource = false
  @Published var chats = [Conversation]()
  @Published var selected: UUID?
  @Published var draft = ""
  @Published var role = "Auto"
  @Published var model = "Auto"
  @Published var busy = false
  @Published var status = "Ready"
  @Published var notice = ""
  @Published var style = ""
  @Published var referenceNotes = false
  @Published var learning = "Standard"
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
  var pending: Data?
  var switching = false
  var firstVisible: Double?
  var current: Conversation? { chats.first { $0.id == selected } }
  var index: Int? { chats.firstIndex { $0.id == selected } }
  static let learningModes = ["Standard", "Guided", "Concise"]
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
  let home = FileManager.default.homeDirectoryForCurrentUser
  init() {
    root = home.appendingPathComponent("Library/Application Support/AgentForge")
    #if SMOKE
      stored = FileManager.default.temporaryDirectory.appendingPathComponent(
        "ForgeQA-" + UUID().uuidString
      ).appendingPathComponent("sessions.json")
    #else
      stored = root.appendingPathComponent("Personal/sessions.json")
    #endif
    load()
    loadLearning()
    guardTimer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
      Task { @MainActor in self?.watch() }
    }
  }
  private var learningURL: URL {
    stored.deletingLastPathComponent().appendingPathComponent("learning.json")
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
      selected = chat.id
      referenceNotes = false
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
    referenceNotes = false
    role = "Auto"
    model = "Auto"
    notice = ""
  }
  func remove(_ id: UUID) {
    guard !busy else { return }
    chats.removeAll { $0.id == id }
    if selected == id { choose(nil) }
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
        selected = chat.id
        referenceNotes = false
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
    var chat = index.map { chats.remove(at: $0) } ?? Conversation()
    let history = chat.turns.filter { $0.complete }.suffix(7).map { [$0.question, $0.answer] }
    let source = role == "Find docs" ? nil : repository?.files
    let req = Request(
      question: q, role: role, model: model, document: chat.document,
      style: String(style.prefix(500)), history: history, referenceNotes: referenceNotes,
      repository: source, learning: learning, dailyContext: source != nil)
    guard var data = try? JSONEncoder().encode(req) else { return }
    data.append(10)
    chat.turns.append(Turn(question: q))
    chat.updated = Date()
    chats.insert(chat, at: 0)
    selected = chat.id
    save()
    draft = ""
    busy = true
    idleTimer?.invalidate()
    started = Date()
    firstVisible = nil
    status = "Selecting specialist…"
    pending = data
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
        self.stop("Local worker exited. Check setup and memory, then retry.")
      }
    }
  }
  func dispatchRequest() {
    do {
      if child == nil { try launch() }
      guard let data = pending, let writer = input, let proc = child else {
        throw CocoaError(.fileNoSuchFile)
      }
      DispatchQueue.global().async {
        do { try writer.write(contentsOf: data) } catch {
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
      stop(error)
      return
    }
    if r["reload"] != nil {
      if switching {
        stop("Could not switch models.")
        return
      }
      switching = true
      release()
      dispatchRequest()
      return
    }
    if let m = r["model"] as? String, let role = r["role"] as? String {
      chats[i].turns[j].model = m
      chats[i].turns[j].role = role
      status = r["loading"] as? Bool == true ? "Loading model…" : "Reading context…"
    }
    if r["lookup"] != nil {
      status = "Searching local notes…"
      chats[i].turns[j].note = "Bundled summaries · no model call"
    }
    if r["checked"] != nil {
      status = "Checking example…"
      chats[i].turns[j].note = "Supplied example only · no model call"
    }
    if r["ready"] != nil {
      resident = chats[i].turns[j].model
      status = resident.contains("GPT-OSS") ? "Reasoning locally…" : "Generating…"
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
        if status == "Reasoning locally…" { status = "Generating…" }
      }
      chats[i].turns[j].answer += delta
    }
    if r["done"] != nil {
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
      chats[i].turns[j].complete = !limited && firstVisible != nil
      if limited { notice = "Generation limit reached. Ask for a shorter answer." }
      if firstVisible == nil {
        notice = "No visible response. Try a shorter request or select Qwen3.5 9B."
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
  func watch() {
    if child != nil && !pressureOK() {
      stop("Model released due to memory pressure. Retry when the Mac has more headroom.")
    }
    if busy && !swapWithinBudget(initialSwap, swapUsed()) {
      stop(
        "Stopped because system swap grew by over 512 MiB or could not be read. Close heavy apps or select a smaller model."
      )
    }
    if busy && Date().timeIntervalSince(started) > 120 {
      stop("Stopped after 120 seconds. Try a smaller request.")
    }
  }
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
