import Foundation
import CoreGraphics
import ImageIO
import Vision

// 仅本地 macOS Apple Vision OCR。使用轻量 ImageIO + autoreleasepool，
// 为每张输入图片写出同目录 <stem>.ocr.json（边界框为左上角原点的图像归一化相对坐标）。
struct Line: Codable {
    var text: String
    var confidence: Float
    var bbox: [Double]
}

struct Page: Codable {
    var source: String
    var width: Int
    var height: Int
    var lines: [Line]
}

var languages: [String] = ["zh-Hans", "en-US"]
var useCorrection: Bool = true
var inputs: [String] = []

let args = Array(CommandLine.arguments.dropFirst())
var idx = 0
while idx < args.count {
    let arg = args[idx]
    if arg == "--langs", idx + 1 < args.count {
        languages = args[idx + 1].split(separator: ",").map(String.init).filter { !$0.isEmpty }
        idx += 2
    } else if arg == "--no-correction" {
        useCorrection = false
        idx += 1
    } else if arg == "--help" || arg == "-h" {
        print("Usage: vision_ocr [--langs zh-Hans,en-US] [--no-correction] <image1> [image2 ...]")
        exit(0)
    } else {
        inputs.append(arg)
        idx += 1
    }
}

guard !inputs.isEmpty else {
    fputs("Usage: vision_ocr [--langs zh-Hans,en-US] [--no-correction] <image1> [image2 ...]\n", stderr)
    exit(2)
}

let encoder = JSONEncoder()
encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]

for input in inputs {
    autoreleasepool {
        do {
            let url = URL(fileURLWithPath: input)
            let output = url.deletingPathExtension().appendingPathExtension("ocr.json")
            guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
                  let cgImage = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
                throw NSError(domain: "vision_ocr", code: 1, userInfo: [NSLocalizedDescriptionKey: "Failed to decode image \(input)"])
            }
            let request = VNRecognizeTextRequest()
            request.recognitionLevel = .accurate
            request.recognitionLanguages = languages
            request.usesLanguageCorrection = useCorrection
            request.minimumTextHeight = 0.003

            let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
            try handler.perform([request])

            let lines = (request.results ?? []).compactMap { obs -> Line? in
                guard let c = obs.topCandidates(1).first else { return nil }
                let b = obs.boundingBox
                return Line(text: c.string, confidence: c.confidence, bbox: [b.minX, 1 - b.maxY, b.maxX, 1 - b.minY])
            }
            let page = Page(source: input, width: cgImage.width, height: cgImage.height, lines: lines)
            try encoder.encode(page).write(to: output)
            print("\(url.lastPathComponent): \(lines.count) lines -> \(output.lastPathComponent)")
            fflush(stdout)
        } catch {
            fputs("OCR failed for \(input): \(error)\n", stderr)
            exit(1)
        }
    }
}
