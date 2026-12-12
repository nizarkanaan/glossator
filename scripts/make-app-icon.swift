// Draw the sidebar artwork at Apple's 824px tile size inside a 1024px icon.
// Usage: swift scripts/make-app-icon.swift <out.png> (called by make-app-icon.sh).
import AppKit

let size = 1024
let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "AppIcon-1024.png"
guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
                                 samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                 bytesPerRow: 0, bitsPerPixel: 0) else { fatalError("No bitmap") }
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
let artwork = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
    .appendingPathComponent("../app/ui/glossator.svg").standardizedFileURL
guard let logo = NSImage(contentsOf: artwork) else { fatalError("Cannot load Glossator artwork") }
let tile = NSRect(x: 100, y: 100, width: 824, height: 824)
let shadow = NSShadow()
shadow.shadowColor = NSColor.black.withAlphaComponent(0.28)
shadow.shadowOffset = NSSize(width: 0, height: -10)
shadow.shadowBlurRadius = 24
shadow.set()
logo.draw(in: tile)
NSGraphicsContext.restoreGraphicsState()
guard let png = rep.representation(using: .png, properties: [:]) else { fatalError("No PNG") }
try png.write(to: URL(fileURLWithPath: out))
print(out)
