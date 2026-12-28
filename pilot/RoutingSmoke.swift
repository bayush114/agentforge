// Compiled only into the disposable signed evaluation app.
import Darwin
import SwiftUI

private struct RoutingQuestion: Decodable {
  let id, question: String
  let thread, document: String?
  let repository: [String: String]?
}

@MainActor func runRoutingSmoke(_ session: Session, directory: URL) async -> Bool {
  let arguments = CommandLine.arguments
  guard arguments.contains("--routing-controls") || arguments.contains("--routing-study") else {
    return false
  }
  func printLine(_ message: String) {
    print(message)
    fflush(stdout)
  }
  func require(_ condition: Bool, _ label: String) {
    if !condition {
      printLine("FAILED " + label + " " + session.notice)
      session.release()
      exit(1)
    }
  }
  let installedPID = ProcessInfo.processInfo.environment["FORGE_SMOKE_PERSONAL_PID"]
    .flatMap(Int32.init) ?? 0
  func allowExclusiveInference() {
    guard installedPID > 0 else { return }
    var childIDs = [Int32](repeating: 0, count: 32)
    let childCount = childIDs.withUnsafeMutableBytes {
      proc_listchildpids(installedPID, $0.baseAddress, Int32($0.count))
    }
    if childCount > 0 && childIDs.contains(where: { $0 > 0 }) {
      session.stop("The installed app started a worker. This disposable evaluation stopped.")
      printLine("FAILED exclusive inference")
      exit(5)
    }
  }
  func submit(_ question: String) {
    allowExclusiveInference()
    session.draft = question
    session.send()
    require(session.current?.turns.last?.question == question, "question saved")
  }
  func response() async -> Turn {
    while session.busy { allowExclusiveInference(); await pause(0.1) }
    return session.current!.turns.last!
  }
  func residentBytes() -> UInt64 {
    guard let pid = session.child?.processIdentifier else { return 0 }
    var info = proc_taskinfo()
    let size = Int32(MemoryLayout<proc_taskinfo>.size)
    guard proc_pidinfo(pid, PROC_PIDTASKINFO, 0, &info, size) == size else { return 0 }
    return info.pti_resident_size
  }
  let deepPath = "Runtime/deep-inkling"
  let installed = session.home.appendingPathComponent("Library/Application Support/AgentForge")
  require(session.root.appendingPathComponent(deepPath).resolvingSymlinksInPath()
    != installed.appendingPathComponent(deepPath).resolvingSymlinksInPath(),
    "disposable runtime must be separate from the installed runtime")
  require(session.hasReasoner && session.hasDeepReasoner, "pinned local runtimes")
  require(!session.deepRouting, "routing is off in fresh profile")
  if let position = arguments.firstIndex(of: "--routing-study") {
    require(arguments.count == position + 3, "study arguments")
    let mode = arguments[position + 2]
    require(["baseline", "route"].contains(mode), "study mode")
    let file = URL(fileURLWithPath: arguments[position + 1])
    let cases = try! JSONDecoder().decode([RoutingQuestion].self, from: Data(contentsOf: file))
    session.setRouting(mode == "route")
    require(session.deepRouting == (mode == "route"), "study routing setting")
    var thread: String?
    for item in cases {
      if item.thread == nil || item.thread != thread { session.choose(nil) }
      thread = item.thread
      if let document = item.document {
        let path = directory.appendingPathComponent("synthetic.md")
        try! document.write(to: path, atomically: true, encoding: .utf8)
        session.attach(path)
      }
      if let files = item.repository {
        session.useRepository(RepositorySnapshot(
          name: "Synthetic", files: files, omitted: 0, limited: false))
      }
      let priorPid = session.child?.processIdentifier ?? 0
      let priorModel = session.resident
      let start = ProcessInfo.processInfo.systemUptime
      let startSwap = swapUsed()
      var peakSwapDelta: UInt64 = 0
      var peakRSS: UInt64 = 0
      var lowestPressure = pressureOK()
      printLine("ROUTE_START " + item.id)
      submit(item.question)
      while session.busy {
        allowExclusiveInference()
        peakRSS = max(peakRSS, residentBytes())
        if let startSwap, let currentSwap = swapUsed(), currentSwap > startSwap {
          peakSwapDelta = max(peakSwapDelta, currentSwap - startSwap)
        }
        lowestPressure = lowestPressure && pressureOK()
        await pause(0.2)
      }
      let turn = await response()
      let row: [String: Any] = [
        "id": item.id, "answer": turn.answer, "model": turn.model, "role": turn.role,
        "routing": turn.routing ?? "", "complete": turn.complete, "notice": session.notice,
        "sources": turn.sources ?? "", "evidence": session.repositoryEvidence[turn.id] ?? "",
        "verification": turn.verification ?? "", "note": turn.note,
        "elapsed_s": ProcessInfo.processInfo.systemUptime - start,
        "first_visible_s": session.firstVisible.map { $0 as Any } ?? NSNull(),
        "ready_s": session.readyElapsed.map { $0 as Any } ?? NSNull(),
        "prompt_samples": session.promptCount.map { $0 as Any } ?? NSNull(),
        "generated_samples": session.sampleCount.map { $0 as Any } ?? NSNull(),
        "repairs": session.repairCount,
        "peak_rss_bytes": peakRSS, "peak_swap_growth_bytes": peakSwapDelta,
        "memory_normal": lowestPressure, "prior_model": priorModel,
        "prior_pid": priorPid, "pid": session.child?.processIdentifier ?? 0,
      ]
      let data = try! JSONSerialization.data(withJSONObject: row, options: [.sortedKeys])
      printLine("ROUTE_ROW " + String(decoding: data, as: UTF8.self))
    }
  } else {
    session.setRouting(true)
    session.deepRouting = false
    session.loadRouting()
    require(session.deepRouting, "opt-in persists")
    let attrs = try! FileManager.default.attributesOfItem(
      atPath: directory.appendingPathComponent("routing.json").path)
    require((attrs[.posixPermissions] as? Int) == 0o600, "routing preference owner-only")
    session.setModel("inkling")
    submit("Reply only with the word READY.")
    let deep = await response()
    require(deep.complete && deep.model.contains("Inkling"), "manual deep")
    require(deep.answer.range(of: "READY", options: .caseInsensitive) != nil
      && !deep.answer.contains("<|") && deep.answer.utf8.count < 64, "visible channel only")
    let inklingPid = session.child!.processIdentifier
    session.choose(nil)
    session.setModel("oss-native")
    submit("Design a concurrent rollout and rollback. In one sentence, name one safeguard.")
    let regular = await response()
    require(regular.complete && regular.model.contains("GPT-OSS"), "manual regular override")
    let regularPid = session.child!.processIdentifier
    require(regularPid != inklingPid && kill(inklingPid, 0) != 0, "deep to regular process switch")
    let receipt = session.root.appendingPathComponent("Runtime/deep-inkling/verified-inkling.json")
    let paused = receipt.appendingPathExtension("isolated-smoke")
    try! FileManager.default.moveItem(at: receipt, to: paused)
    session.choose(nil)
    session.setModel("inkling")
    submit("Reply only with the integer 4.")
    let unavailable = await response()
    try! FileManager.default.moveItem(at: paused, to: receipt)
    require(unavailable.complete && unavailable.model.contains("GPT-OSS")
      && unavailable.routing?.contains("unavailable") == true && session.current?.turns.count == 1,
      "unavailable fallback remains a single visible turn")
    session.choose(nil)
    session.setModel("inkling")
    submit("Give one sentence about a safe rollout.")
    while session.busy && session.child?.processIdentifier == regularPid { await pause(0.05) }
    require(session.busy && session.child != nil && kill(regularPid, 0) != 0,
      "regular to deep process switch")
    let cancelPid = session.child!.processIdentifier
    session.stop()
    require(!session.busy && session.child == nil && kill(cancelPid, 0) != 0
      && session.current?.turns.last?.complete == false, "cancellation releases worker")
    session.choose(nil)
    session.setModel("inkling")
    submit("Give one sentence about change control.")
    session.watch(pressure: false)
    require(!session.busy && session.child == nil && session.notice.contains("memory pressure"),
      "memory pressure does not trigger fallback")
    session.choose(nil)
    session.setModel("inkling")
    submit("Give one sentence about a canary.")
    session.expireForSmoke()
    require(!session.busy && session.child == nil && session.notice.contains("time limit"),
      "elapsed cap releases worker")
    session.choose(nil)
    session.setModel("oss-native")
    submit("Reply only with the word RECOVERED.")
    let recovered = await response()
    require(recovered.complete && recovered.answer.uppercased().contains("RECOVERED"),
      "regular retry after guarded stop")
    session.chats = []
    session.load()
    require(session.chats.flatMap { $0.turns }.contains(where: {
      $0.model.contains("Inkling") && $0.answer.uppercased().contains("READY")
    }), "saved visible answer survives reload")
    require(!String(decoding: try! Data(contentsOf: session.stored), as: UTF8.self).contains("<|"),
      "private channel absent from chat file")
    printLine("ROUTE_CONTROLS passed")
  }
  session.release()
  printLine("complete")
  return true
}
