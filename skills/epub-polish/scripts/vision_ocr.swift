// macOS native Apple Vision line-level OCR helper for extracted full-resolution page images.
// Compile once into a task workspace:
//   swiftc -O scripts/vision_ocr.swift -o /path/to/work/vision_ocr
// Run on page numbers or inclusive ranges (reads <dir>/<prefix><padded>.<ext>, default page-001.jpg):
//   /path/to/work/vision_ocr /path/to/pages [--prefix page-] [--ext jpg] [--pad 3] [--langs zh-Hans,en-US] [--correction on|off] 5-10 13-337
// Outputs one JSON object per page (NDJSON/JSONL) with top-left normalized bounding boxes.

import CoreGraphics
import Foundation
import ImageIO
import Vision

struct LineResult: Encodable {
    let text: String
    let confidence: Float
    let x: CGFloat
    let y: CGFloat
    let width: CGFloat
    let height: CGFloat
}

struct PageResult: Encodable {
    let page: Int
    let width: Int
    let height: Int
    let lines: [LineResult]
}

enum ToolError: Error, CustomStringConvertible {
    case usage(String)
    case imageLoad(String)

    var description: String {
        switch self {
        case .usage(let msg): return msg
        case .imageLoad(let path): return "Failed to load image: \(path)"
        }
    }
}

func recognizeImage(at url: URL, page: Int, languages: [String], correction: Bool) throws -> PageResult {
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        throw ToolError.imageLoad(url.path)
    }

    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = languages
    request.usesLanguageCorrection = correction

    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])

    let lines = (request.results ?? []).compactMap { observation -> LineResult? in
        guard let candidate = observation.topCandidates(1).first else { return nil }
        let box = observation.boundingBox
        return LineResult(
            text: candidate.string,
            confidence: candidate.confidence,
            x: box.minX,
            y: 1.0 - box.maxY,
            width: box.width,
            height: box.height
        )
    }
    return PageResult(page: page, width: image.width, height: image.height, lines: lines)
}

func parsePageSpecs(_ specs: [String]) throws -> [Int] {
    var pages: [Int] = []
    for spec in specs {
        let parts = spec.split(separator: "-").compactMap { Int($0) }
        if parts.count == 1 && !spec.contains("-") {
            pages.append(parts[0])
        } else if parts.count == 2 && parts[0] <= parts[1] {
            pages.append(contentsOf: parts[0]...parts[1])
        } else {
            throw ToolError.usage("Invalid page spec: \(spec)")
        }
    }
    return pages
}

func run() throws {
    let args = Array(CommandLine.arguments.dropFirst())
    let usage = "usage: vision_ocr IMG_DIR [--prefix page-] [--ext jpg] [--pad 3] [--langs zh-Hans,en-US] [--correction on|off] PAGE_OR_RANGE..."
    guard let dirArg = args.first, !dirArg.hasPrefix("-") else {
        throw ToolError.usage(usage)
    }

    var prefix = "page-"
    var ext = "jpg"
    var pad = 3
    var langs = ["zh-Hans", "en-US"]
    var correction = true
    var specs: [String] = []

    var i = 1
    while i < args.count {
        let arg = args[i]
        switch arg {
        case "--prefix":
            i += 1
            guard i < args.count else { throw ToolError.usage(usage) }
            prefix = args[i]
        case "--ext":
            i += 1
            guard i < args.count else { throw ToolError.usage(usage) }
            ext = args[i].trimmingCharacters(in: CharacterSet(charactersIn: "."))
        case "--pad":
            i += 1
            guard i < args.count, let v = Int(args[i]), v >= 1 else { throw ToolError.usage(usage) }
            pad = v
        case "--langs":
            i += 1
            guard i < args.count else { throw ToolError.usage(usage) }
            langs = args[i].split(separator: ",").map(String.init).filter { !$0.isEmpty }
        case "--correction":
            i += 1
            guard i < args.count, ["on", "off"].contains(args[i]) else { throw ToolError.usage(usage) }
            correction = (args[i] == "on")
        default:
            if arg.hasPrefix("--") {
                throw ToolError.usage("Unknown option: \(arg)\n\(usage)")
            }
            specs.append(arg)
        }
        i += 1
    }

    guard !specs.isEmpty else { throw ToolError.usage(usage) }
    let pages = try parsePageSpecs(specs)
    let dirURL = URL(fileURLWithPath: dirArg)
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]

    for page in pages {
        try autoreleasepool {
            let filename = "\(prefix)\(String(format: "%0\(pad)d", page)).\(ext)"
            let url = dirURL.appendingPathComponent(filename)
            let result = try recognizeImage(at: url, page: page, languages: langs, correction: correction)
            let data = try encoder.encode(result)
            FileHandle.standardOutput.write(data + Data([10]))
        }
    }
}

do {
    try run()
} catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8))
    exit(2)
}
