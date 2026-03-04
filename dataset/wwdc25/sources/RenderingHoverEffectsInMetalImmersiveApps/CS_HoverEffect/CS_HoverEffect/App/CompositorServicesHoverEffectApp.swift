/*
See the LICENSE.txt file for this sample’s licensing information.

Abstract:
The main app class.
*/

import SwiftUI
import RealityKit

import CompositorServices

import ModelIO
import ARKit
@preconcurrency import MetalKit

import os.log

@main
struct CompositorServicesHoverEffectApp: App {

    @State var appModel = AppModel()

    @Environment(\.openImmersiveSpace) var openImmersiveSpace
    @Environment(\.dismissImmersiveSpace) var dismissImmersiveSpace

    var body: some SwiftUI.Scene {
        WindowGroup {
            VStack {
                SettingsView(appModel: $appModel)
                if !appModel.isImmersiveSpaceOpen {
                    Button("Open Immersive Space") {
                        Task {
                            let result = await openImmersiveSpace(id: AppModel.immersiveSpaceId)
                            switch result {
                            case .opened:
                                appModel.isImmersiveSpaceOpen = true
                            case .userCancelled:
                                logger.log(level: .info, "User cancelled opening the immersive space")
                            case .error:
                                logger.log(level: .error, "Error opening the immersive space")
                            @unknown default:
                                logger.log(level: .error, "Unknown result opening the immersive space")
                            }
                        }
                    }
                } else {
                    Button("Close Immersive Space") {
                        appModel.isImmersiveSpaceOpen = false
                        Task { await dismissImmersiveSpace() }
                    }
                }
            }.padding()
        }.defaultSize(CGSize(width: 500, height: 300))

        #if os(macOS)
        RemoteImmersiveSpace(id: AppModel.immersiveSpaceId) {
            AppCompositorContent(appModel: appModel)
        }
        .immersionStyle(selection: .constant(.full), in: .full)
        #else
        ImmersiveSpace(id: AppModel.immersiveSpaceId) {
            AppCompositorContent(appModel: appModel)
        }
        .immersionStyle(selection: .constant(.full), in: .full)
        #endif
    }
    
}

struct AppCompositorContent: CompositorContent {

    @Bindable var appModel: AppModel

    @Environment(\.remoteDeviceIdentifier)
    private var remoteDeviceIdentifier: RemoteDeviceIdentifier?

    var body: some CompositorContent {
        makeCompositorLayer(
            appModel: appModel,
            remoteDeviceIdentifier: remoteDeviceIdentifier

        )
    }

}
