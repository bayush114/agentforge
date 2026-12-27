import Darwin
import Foundation

struct RepositorySnapshot: Identifiable {
  let id = UUID()
  let name: String
  let files: [String: String]
  let omitted: Int
  let limited: Bool

  static func read(_ url: URL, home: URL) throws -> RepositorySnapshot {
    let root = url.standardizedFileURL.resolvingSymlinksInPath()
    let resources = try root.resourceValues(forKeys: [.volumeIsLocalKey, .isUbiquitousItemKey])
    guard url.isFileURL, resources.volumeIsLocal == true, resources.isUbiquitousItem != true,
      ![home.path + "/Library/CloudStorage", home.path + "/Library/Mobile Documents"].contains(
        where: { root.path == $0 || root.path.hasPrefix($0 + "/") })
    else { throw SnapshotError.localOnly }
    let fd = open(root.path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
    guard fd >= 0 else { throw SnapshotError.unreadable }
    defer { close(fd) }
    var info = stat()
    var marker = stat()
    guard fstat(fd, &info) == 0, fstatat(fd, ".git", &marker, AT_SYMLINK_NOFOLLOW) == 0,
      [S_IFREG, S_IFDIR].contains(marker.st_mode & S_IFMT)
    else { throw SnapshotError.repositoryOnly }
    let scan = SnapshotScan(device: info.st_dev)
    scan.visit(fd, path: "", depth: 0)
    guard !scan.files.isEmpty else { throw SnapshotError.empty }
    return RepositorySnapshot(
      name: root.lastPathComponent, files: scan.files, omitted: scan.omitted,
      limited: scan.limited)
  }
}

enum SnapshotError: LocalizedError {
  case localOnly, repositoryOnly, unreadable, empty

  var errorDescription: String? {
    switch self {
    case .localOnly: return "Choose a personal repository on local, unsynced storage."
    case .repositoryOnly: return "Choose the root of a local Git checkout."
    case .unreadable: return "Could not open the selected repository."
    case .empty: return "No supported source files passed the snapshot filters."
    }
  }
}

private final class SnapshotScan {
  static let extensions = Set([
    "py", "ts", "tsx", "js", "jsx", "swift", "java", "go", "rs", "sql", "md",
  ])
  static let excluded = Set([
    "node_modules", "vendor", "build", "dist", "coverage", "target", "__pycache__",
    "site-packages", "fixtures-private",
  ])
  static let sensitive =
    #"(?i)secret|credential|password|private_key|access_token|api_key|-----BEGIN .* KEY|gh[pousr]_|sk-[a-z0-9]{18}"#
  let device: dev_t
  var files: [String: String] = [:]
  var folded = Set<String>()
  var omitted = 0
  var limited = false
  var remainingEntries = 512
  var remainingBytes = 163_840

  init(device: dev_t) { self.device = device }

  func visit(_ fd: Int32, path: String, depth: Int) {
    guard depth <= 6, remainingEntries > 0, files.count < 32, remainingBytes > 0 else {
      limited = true
      return
    }
    let copy = dup(fd)
    guard copy >= 0 else { return }
    guard let directory = fdopendir(copy) else {
      close(copy)
      return
    }
    defer { closedir(directory) }
    var names: [String] = []
    while remainingEntries > 0, let entry = readdir(directory) {
      remainingEntries -= 1
      let length = Int(entry.pointee.d_namlen)
      let bytes = withUnsafeBytes(of: &entry.pointee.d_name) { Array($0.prefix(length)) }
      if let name = String(bytes: bytes, encoding: .utf8), !name.hasPrefix(".") {
        names.append(name)
      }
    }
    if remainingEntries == 0 { limited = true }
    for name in names.sorted(by: { (priority($0), $0) < (priority($1), $1) }) {
      if files.count >= 32 || remainingBytes == 0 {
        limited = true
        return
      }
      inspect(fd, name: name, path: path, depth: depth)
    }
  }

  private func priority(_ name: String) -> Int {
    if ["src", "app", "lib", "Sources"].contains(name) { return 0 }
    if ["doc", "docs", "test", "tests", "examples"].contains(name) { return 2 }
    return 1
  }

  func inspect(_ fd: Int32, name: String, path: String, depth: Int) {
    let relative = path + name
    guard relative.utf8.count <= 200, !Self.excluded.contains(name.lowercased()),
      name.range(
        of: #"^[A-Za-z0-9_][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*$"#,
        options: .regularExpression) != nil,
      relative.range(of: Self.sensitive, options: .regularExpression) == nil
    else {
      omitted += 1
      return
    }
    var info = stat()
    guard fstatat(fd, name, &info, AT_SYMLINK_NOFOLLOW) == 0, info.st_dev == device else {
      omitted += 1
      return
    }
    if info.st_mode & S_IFMT == S_IFDIR {
      // File-style dotted names are not supported as intermediate components.
      guard !name.contains(".") else {
        omitted += 1
        return
      }
      let child = openat(fd, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
      guard child >= 0 else {
        omitted += 1
        return
      }
      defer { close(child) }
      var actual = stat()
      guard fstat(child, &actual) == 0, actual.st_dev == device else {
        omitted += 1
        return
      }
      visit(child, path: relative + "/", depth: depth + 1)
      return
    }
    guard info.st_mode & S_IFMT == S_IFREG,
      Self.extensions.contains((name as NSString).pathExtension),
      !folded.contains(relative.lowercased())
    else {
      omitted += 1
      return
    }
    capture(fd, name: name, relative: relative)
  }

  func capture(_ fd: Int32, name: String, relative: String) {
    let child = openat(fd, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
    guard child >= 0 else {
      omitted += 1
      return
    }
    let handle = FileHandle(fileDescriptor: child, closeOnDealloc: true)
    defer { try? handle.close() }
    var info = stat()
    let limit = min(24_576, remainingBytes)
    guard fstat(child, &info) == 0, info.st_dev == device, info.st_flags & UInt32(SF_DATALESS) == 0,
      info.st_mode & S_IFMT == S_IFREG, info.st_nlink == 1,
      info.st_size > 0, info.st_size <= off_t(limit),
      let bytes = try? handle.read(upToCount: limit + 1), bytes.count <= limit,
      let text = String(data: bytes, encoding: .utf8),
      !text.isEmpty, !text.contains("\0"),
      text.range(of: Self.sensitive, options: .regularExpression) == nil
    else {
      omitted += 1
      return
    }
    remainingBytes -= bytes.count
    files[relative] = text
    folded.insert(relative.lowercased())
  }
}
