// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "MeetingHint",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "MeetingHint", targets: ["MeetingHint"])
    ],
    targets: [
        .executableTarget(
            name: "MeetingHint",
            path: "MeetingHint",
            resources: [.process("Resources")]
        )
    ]
)
