import SwiftUI
import UniformTypeIdentifiers

let accent = Color(red: 0.04, green: 0.53, blue: 0.48)
let muted = Color.secondary

@main struct ForgeApp: App {
  @StateObject var session: Session
  init() {
    #if SMOKE
      let state = Session()
      _session = StateObject(wrappedValue: state)
      Task { @MainActor in await runSmoke(state) }
    #else
      _session = StateObject(wrappedValue: Session())
    #endif
  }
  var body: some Scene {
    let scene = Window("AgentForge", id: "personal") {
      Desk().environmentObject(session).tint(accent)
        .frame(minWidth: 850, minHeight: 570)
        .onReceive(
          NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)
        ) { _ in session.release() }
        .onDisappear {
          session.release()
          NSApp.terminate(nil)
        }
        .onAppear {
          NSWindow.allowsAutomaticWindowTabbing = false
          #if SMOKE
            let evaluation = CommandLine.arguments.contains("--routing-study")
              || CommandLine.arguments.contains("--routing-controls")
              || CommandLine.arguments.contains(where: { $0.hasPrefix("--prefs-") })
          #else
            let evaluation = false
          #endif
          NSApp.setActivationPolicy(evaluation ? .accessory : .regular)
          if !evaluation { NSApp.activate(ignoringOtherApps: true) }
          DispatchQueue.main.async {
            let window = NSApp.windows.first(where: { $0.canBecomeMain })
            if evaluation { window?.orderBack(nil) }
            else { window?.makeKeyAndOrderFront(nil) }
          }
        }
    }.defaultSize(width: 1110, height: 760)
      .commands {
        CommandGroup(replacing: .newItem) {
          Button("New Conversation") { session.choose(nil) }.keyboardShortcut("n").disabled(
            session.busy)
        }
      }
    #if SMOKE
      scene.defaultLaunchBehavior(.presented)
    #else
      scene
    #endif
  }
}

struct Desk: View {
  @EnvironmentObject var s: Session
  @FocusState var focus: Bool
  var matching: [Conversation] {
    s.chats.filter { c in
      s.query.isEmpty || c.filename.localizedCaseInsensitiveContains(s.query)
        || c.turns.contains {
          $0.question.localizedCaseInsensitiveContains(s.query)
            || $0.answer.localizedCaseInsensitiveContains(s.query)
        }
    }
  }
  var body: some View {
    HStack(spacing: 0) {
      sidebar.frame(width: 240).background(Color(nsColor: .controlBackgroundColor).opacity(0.6))
      Divider()
      VStack(spacing: 0) {
        topbar
        Divider()
        if s.current?.turns.isEmpty ?? true { welcome } else { transcript }
        compose
      }.background(Color(nsColor: .textBackgroundColor))
    }.alert(
      "Delete this conversation?",
      isPresented: Binding(get: { s.deleting != nil }, set: { if !$0 { s.deleting = nil } }),
      presenting: s.deleting
    ) { id in
      Button("Delete", role: .destructive) { s.remove(id) }
      Button("Cancel", role: .cancel) {}
    } message: { _ in
      Text(
        "This removes the local chat and its attached copy. The original document stays unchanged.")
    }
    .sheet(isPresented: $s.showSource) { source }
    .sheet(isPresented: $s.settings) { preferences }
    .sheet(item: $s.repositoryPreview) { snapshot in repositoryPreview(snapshot) }
    .onAppear { focus = true }
  }
  var sidebar: some View {
    VStack(alignment: .leading, spacing: 16) {
      HStack {
        Image(systemName: "square.stack.3d.up.fill").foregroundStyle(accent).font(.title)
        Text("AgentForge").font(.title2.weight(.bold))
      }.padding(.top, 9)
      Button {
        s.choose(nil)
        focus = true
      } label: {
        Label("New conversation", systemImage: "plus").frame(maxWidth: .infinity).padding(
          .vertical, 5)
      }.buttonStyle(.borderedProminent).controlSize(.large).disabled(s.busy)
      HStack {
        Image(systemName: "magnifyingglass").foregroundStyle(muted)
        TextField("Search chats", text: $s.query).autocorrectionDisabled().textFieldStyle(.plain)
        if !s.query.isEmpty {
          Button {
            s.query = ""
          } label: {
            Image(systemName: "xmark.circle.fill")
          }.buttonStyle(.plain)
        }
      }.padding(9).background(Color.primary.opacity(0.055), in: RoundedRectangle(cornerRadius: 9))
      Text("HISTORY").font(.caption.weight(.semibold)).foregroundStyle(muted).tracking(1)
      ScrollView {
        LazyVStack(alignment: .leading, spacing: 5) {
          if matching.isEmpty {
            Text(s.query.isEmpty ? "Your conversations stay on this Mac." : "No matching chats.")
              .foregroundStyle(muted).padding(.vertical, 5)
          }
          ForEach(matching) { c in
            HStack {
              Button {
                s.choose(c.id)
                focus = true
              } label: {
                VStack(alignment: .leading, spacing: 4) {
                  Text(verbatim: c.title).lineLimit(1)
                  HStack(spacing: 4) {
                    if !c.filename.isEmpty { Image(systemName: "paperclip") }
                    Text(c.updated, style: .date)
                  }.font(.caption).foregroundStyle(muted)
                }.frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
              }
              Button {
                s.deleting = c.id
              } label: {
                Image(systemName: "trash").foregroundStyle(muted)
              }.help("Delete chat")
            }.buttonStyle(.plain).disabled(s.busy).padding(9)
              .background(
                s.selected == c.id ? accent.opacity(0.13) : .clear,
                in: RoundedRectangle(cornerRadius: 9))
          }
        }
      }
      Divider()
      HStack {
        Image(systemName: "lock.shield.fill").foregroundStyle(accent).font(.title2)
        VStack(alignment: .leading, spacing: 3) {
          Text("Personal · Local").bold()
          Text("Read-only assistant").font(.caption).foregroundStyle(muted)
        }
        Spacer()
        Button {
          s.settings = true
        } label: {
          Image(systemName: "slider.horizontal.3")
        }.buttonStyle(.plain).help("Response preferences").disabled(s.busy)
      }
    }.padding(17)
  }
  var topbar: some View {
    HStack(spacing: 12) {
      Circle().fill(s.busy ? Color.orange : accent).frame(width: 8, height: 8)
      Text(s.status).lineLimit(1)
      Spacer()
      Picker("Specialist", selection: $s.role) {
        ForEach(Session.roles, id: \.self) { Text($0).tag($0) }
      }.fixedSize().disabled(s.busy)
      Picker("Model", selection: Binding(get: { s.model }, set: { s.setModel($0) })) {
        Text("Auto").tag("Auto")
        if s.hasReasoner || s.model == "oss-native" { Text("GPT-OSS 20B").tag("oss-native") }
        if s.hasDeepReasoner || s.model == "inkling" {
          Text("Deep Reasoning · Inkling").tag("inkling")
        }
        Text("Qwen3.5 9B").tag("9b")
        Text("Coder 7B").tag("7b")
      }.fixedSize().disabled(s.busy)
    }.padding(.horizontal, 21).frame(height: 58)
      .accessibilityIdentifier("agentforge-model-status")
  }
  var welcome: some View {
    VStack(alignment: .leading, spacing: 16) {
      Spacer()
      Label("PERSONAL WORKSPACE", systemImage: "sparkles").font(.caption.weight(.semibold))
        .tracking(1.2).foregroundStyle(accent)
      Text("What are you working on?").font(.system(size: 30, weight: .semibold))
      Text("Ask a question or attach a local text file. I’ll choose a specialist for you.").font(
        .body
      ).foregroundStyle(muted)
      VStack(spacing: 9) {
        suggestion(
          "point.3.connected.trianglepath.dotted", "Design a system",
          "Design an offline-first sync system. Compare two ways to resolve conflicts.")
        suggestion(
          "ladybug", "Debug a failure",
          "My worker crashes after committing a write but before acknowledging it. How do I diagnose duplicates?"
        )
        suggestion(
          "graduationcap", "Learn a concept",
          "Teach me transaction isolation with a concrete timeline, then quiz me.")
      }.padding(.top, 7)
      Spacer()
    }.frame(maxWidth: 590).padding(.horizontal, 32)
  }
  func suggestion(_ icon: String, _ title: String, _ prompt: String) -> some View {
    Button {
      s.draft = prompt
      focus = true
    } label: {
      HStack(spacing: 14) {
        Image(systemName: icon).font(.title3).frame(width: 26).foregroundStyle(accent)
        Text(title).fontWeight(.medium)
        Spacer()
        Image(systemName: "arrow.up.left").foregroundStyle(muted)
      }.padding(14).background(Color.primary.opacity(0.045), in: RoundedRectangle(cornerRadius: 12))
    }.buttonStyle(.plain)
  }
  var transcript: some View {
    ScrollViewReader { proxy in
      ScrollView {
        LazyVStack(alignment: .leading, spacing: 28) {
          ForEach(s.current?.turns ?? []) { t in
            VStack(alignment: .leading, spacing: 16) {
              Text(verbatim: t.question).font(.system(size: 15)).textSelection(.enabled)
                .padding(14).background(
                  accent.opacity(0.11), in: RoundedRectangle(cornerRadius: 15)
                )
                .frame(maxWidth: .infinity, alignment: .trailing)
              HStack {
                Image(systemName: "square.stack.3d.up.fill").foregroundStyle(accent)
                Text(t.role.isEmpty ? "AgentForge" : t.role).bold()
                Text(t.model).foregroundStyle(muted)
                Spacer()
                if !t.answer.isEmpty {
                  Button {
                    let p = NSPasteboard.general
                    p.clearContents()
                    p.setString(t.answer, forType: .string)
                  } label: {
                    Image(systemName: "doc.on.doc")
                  }.buttonStyle(.plain).help("Copy response")
                }
              }
              if let reason = t.routing { Text(reason).font(.caption).foregroundStyle(muted) }
              if !t.note.isEmpty { Text(t.note).font(.caption).foregroundStyle(muted) }
              if let evidence = s.repositoryEvidence[t.id] {
                DisclosureGroup("Repository lines used") {
                  Text(verbatim: evidence).font(.callout.monospaced()).textSelection(.enabled)
                }
              }
              if let sources = t.sources {
                DisclosureGroup("Reference notes used") {
                  Text(verbatim: sources).font(.callout).textSelection(.enabled)
                }
              }
              if let verification = t.verification {
                DisclosureGroup("Local example check") {
                  Text(verbatim: verification).font(.callout).textSelection(.enabled)
                }
              }
              if !t.answer.isEmpty {
                Text(verbatim: t.answer).font(.system(size: 15)).lineSpacing(4).textSelection(
                  .enabled
                ).fixedSize(horizontal: false, vertical: true)
              }
              if !t.complete && (!s.busy || t.id != s.current?.turns.last?.id) {
                HStack {
                  Button("Incomplete · Reuse question") {
                    s.draft = t.question
                    focus = true
                  }.buttonStyle(.link).disabled(s.busy)
                  if t.model.contains("Inkling") && s.hasReasoner {
                    Button("Prepare GPT-OSS retry") {
                      s.draft = t.question
                      s.setModel("oss-native")
                      focus = true
                    }.buttonStyle(.link).disabled(s.busy)
                  }
                }
              }
            }
          }
          Color.clear.frame(height: 2).id("end")
        }.frame(maxWidth: 760).padding(28)
      }.onChange(of: s.current?.turns.last?.answer) { _, _ in proxy.scrollTo("end", anchor: .bottom)
      }
      .onChange(of: s.selected) { _, _ in proxy.scrollTo("end", anchor: .bottom) }
      .onAppear { proxy.scrollTo("end", anchor: .bottom) }
    }
  }
  var compose: some View {
    VStack(alignment: .leading, spacing: 8) {
      if !s.notice.isEmpty {
        Text(s.notice).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
      }
      if let c = s.current, !c.filename.isEmpty {
        HStack {
          Button {
            s.showSource = true
          } label: {
            Label(c.filename, systemImage: "doc.text").lineLimit(1)
          }
          Text("Local copy in this chat").foregroundStyle(muted).font(.caption)
          Button {
            s.detach()
          } label: {
            Image(systemName: "xmark.circle")
          }.disabled(s.busy)
        }.buttonStyle(.plain)
      }
      if let repo = s.repository {
        HStack {
          Label(repo.name, systemImage: "folder").lineLimit(1)
          Text("\(repo.files.count) source files · in memory").font(.caption).foregroundStyle(muted)
          Button {
            s.detachRepository()
          } label: {
            Image(systemName: "xmark.circle")
          }
          .buttonStyle(.plain).disabled(s.busy).help("Remove repository snapshot")
        }
      }
      VStack(spacing: 12) {
        TextField("Message AgentForge…", text: $s.draft, axis: .vertical)
          .font(.system(size: 15)).autocorrectionDisabled().lineLimit(1...6).focused($focus)
          .textFieldStyle(.plain)
          .onSubmit { if !s.busy { s.send() } }
        HStack {
          Button {
            pick()
          } label: {
            Label("Attach text", systemImage: "paperclip")
          }.buttonStyle(.plain)
            .help("Select a local .txt or .md file. A new chat opens if needed.").disabled(s.busy)
          Button {
            pickRepository()
          } label: {
            Label("Repository", systemImage: "folder")
          }
          .buttonStyle(.plain).disabled(s.busy).help(
            "Preview a read-only personal Git checkout snapshot")
          if s.role != "Find docs" {
            Toggle("Auto docs", isOn: Binding(
              get: { s.referenceNotes }, set: { s.setReferenceNotes($0) }))
              .toggleStyle(.checkbox).disabled(s.busy)
              .help("Use relevant bundled technical summaries for this conversation.")
            if s.hasReferenceNotesOverride {
              Button("Use default") { s.setReferenceNotes(nil) }
                .buttonStyle(.link).font(.caption).disabled(s.busy)
            }
          }
          Spacer()
          if s.busy {
            Button("Stop") { s.stop() }.keyboardShortcut(.cancelAction)
          } else {
            Button {
              s.send()
              focus = true
            } label: {
              Label("Send", systemImage: "arrow.up").padding(.horizontal, 5)
            }.buttonStyle(.borderedProminent)
              .keyboardShortcut(.return, modifiers: .command).disabled(
                s.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || s.failedStore)
          }
        }
      }.padding(15).overlay(
        RoundedRectangle(cornerRadius: 16).stroke(
          accent.opacity(focus ? 0.65 : 0.28), lineWidth: 1.3))
      HStack {
        Text("⌘↩ Send  ·  Verify important answers.").font(.caption).foregroundStyle(muted)
        Spacer()
        if !s.resident.isEmpty && !s.busy {
          Button("Unload model") { s.release() }.buttonStyle(.link).font(.caption).help(s.resident)
        }
      }
    }.padding(.horizontal, 25).padding(.bottom, 16).frame(maxWidth: 820)
  }
  func pick() {
    let panel = NSOpenPanel()
    panel.allowedContentTypes =
      [.plainText] + ["md", "markdown"].compactMap { UTType(filenameExtension: $0) }
    panel.canChooseDirectories = false
    panel.allowsMultipleSelection = false
    panel.resolvesAliases = false
    panel.message =
      "Personal UTF-8 text or Markdown up to 128 KiB. A copy will be saved in the chat. Avoid credentials, cloud files and work data."
    if panel.runModal() == .OK, let url = panel.url { s.attach(url) }
  }
  func pickRepository() {
    let panel = NSOpenPanel()
    panel.canChooseFiles = false
    panel.canChooseDirectories = true
    panel.allowsMultipleSelection = false
    panel.resolvesAliases = false
    panel.message =
      "Choose a personal local Git checkout. Review the file list before attaching it."
    if panel.runModal() == .OK, let url = panel.url {
      s.excludedRepositoryFiles = []
      s.previewRepository(url)
    }
  }
  func repositoryPreview(_ snapshot: RepositorySnapshot) -> some View {
    VStack(alignment: .leading, spacing: 14) {
      Text(snapshot.name).font(.title2.bold())
      Text(
        "Review the source files AgentForge can use in this conversation. The snapshot stays in memory. Saved replies may quote source lines."
      )
      if snapshot.limited {
        Text("The snapshot reached a size or scan limit and may omit related files.")
          .foregroundStyle(.secondary)
      }
      if snapshot.omitted > 0 {
        Text("\(snapshot.omitted) entries were skipped by the source filters.")
          .foregroundStyle(.secondary)
      }
      ScrollView {
        VStack(alignment: .leading, spacing: 7) {
          ForEach(snapshot.files.keys.sorted(), id: \.self) { file in
            Toggle(
              isOn: Binding(
                get: { !s.excludedRepositoryFiles.contains(file) },
                set: { included in
                  if included {
                    s.excludedRepositoryFiles.remove(file)
                  } else {
                    s.excludedRepositoryFiles.insert(file)
                  }
                }
              )
            ) {
              Text(verbatim: file).font(.system(.body, design: .monospaced))
            }
            .toggleStyle(.checkbox)
          }
        }.frame(maxWidth: .infinity, alignment: .leading)
      }.frame(minHeight: 130)
      HStack {
        Spacer()
        Button("Cancel") { s.repositoryPreview = nil }.keyboardShortcut(.cancelAction)
        Button("Use snapshot") {
          let files = snapshot.files.filter { !s.excludedRepositoryFiles.contains($0.key) }
          guard !files.isEmpty else { return }
          s.useRepository(
            RepositorySnapshot(
              name: snapshot.name, files: files, omitted: snapshot.omitted,
              limited: snapshot.limited))
        }.buttonStyle(.borderedProminent).disabled(
          s.excludedRepositoryFiles.count == snapshot.files.count)
      }
    }.padding(22).frame(width: 510, height: 360)
  }
  var source: some View {
    VStack(alignment: .leading) {
      Text(s.current?.filename ?? "").bold()
      ScrollView {
        Text(
          verbatim: (s.current?.document ?? "").components(separatedBy: "\n").enumerated().map {
            "L\($0.offset+1)  \($0.element)"
          }.joined(separator: "\n")
        ).font(.system(.body, design: .monospaced)).textSelection(.enabled).frame(
          maxWidth: .infinity, alignment: .leading)
      }
      Button("Done") { s.showSource = false }.keyboardShortcut(.defaultAction)
    }.padding(24).frame(width: 640, height: 500)
  }
  var preferences: some View {
    VStack(alignment: .leading, spacing: 15) {
      Text("Response preferences").font(.title2.bold())
      if s.offersDeepRouting {
        Toggle("Experimental Deep Routing", isOn: Binding(
          get: { s.deepRouting }, set: { s.setRouting($0) }))
        Text("With Model set to Auto, harder requests can use Inkling. Deep replies can take several minutes. Model choices override routing.")
          .font(.caption).foregroundStyle(muted)
      }
      Toggle("Auto docs by default", isOn: Binding(
        get: { s.autoDocsDefault }, set: { s.setAutoDocsDefault($0) }))
        .help("Use relevant bundled references in chats that follow your default.")
      Text(
        "Auto checks supported examples in new chats. Direct uses a short prompt. Model and Auto docs overrides are saved per chat. Find docs searches the bundled references without a model."
      )
      Picker("Specialist", selection: $s.role) {
        ForEach(Session.roles, id: \.self) { Text($0).tag($0) }
      }
      Picker("Learning style", selection: Binding(get: { s.learning }, set: { s.setLearning($0) }))
      {
        ForEach(Session.learningModes, id: \.self) { Text($0).tag($0) }
      }
      TextField(
        "For example, use Java examples and short summaries.", text: $s.style, axis: .vertical
      ).lineLimit(2...5)
      Text(
        "Learning style is saved on this Mac. The field above applies to the current conversation. Repository snapshots disappear when you switch conversations or quit. No web requests or repository commands."
      ).foregroundStyle(muted)
      Button("Done") { s.settings = false }.keyboardShortcut(.defaultAction)
    }.padding(25).frame(width: 435)
  }
}
