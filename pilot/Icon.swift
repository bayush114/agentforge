import AppKit

let n = 1024
let rep = NSBitmapImageRep(
  bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n, bitsPerSample: 8, samplesPerPixel: 4,
  hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
let tile = NSBezierPath(
  roundedRect: NSRect(x: 75, y: 75, width: 874, height: 874), xRadius: 201, yRadius: 201)
NSGradient(
  starting: NSColor(srgbRed: 0.04, green: 0.14, blue: 0.24, alpha: 1),
  ending: NSColor(srgbRed: 0.05, green: 0.38, blue: 0.42, alpha: 1))!.draw(in: tile, angle: 50)
func stroke(_ points: [CGPoint], _ color: NSColor) {
  let p = NSBezierPath()
  p.move(to: points[0])
  for point in points.dropFirst() { p.line(to: point) }
  p.lineWidth = 68
  p.lineJoinStyle = .round
  p.lineCapStyle = .round
  color.setStroke()
  p.stroke()
}
stroke([CGPoint(x: 254, y: 305), CGPoint(x: 506, y: 760), CGPoint(x: 760, y: 305)], .white)
stroke(
  [CGPoint(x: 387, y: 292), CGPoint(x: 630, y: 448)],
  NSColor(srgbRed: 0.28, green: 0.93, blue: 0.76, alpha: 1))
NSGraphicsContext.current = nil
try rep.representation(using: .png, properties: [:])!.write(
  to: URL(fileURLWithPath: CommandLine.arguments[1]))
