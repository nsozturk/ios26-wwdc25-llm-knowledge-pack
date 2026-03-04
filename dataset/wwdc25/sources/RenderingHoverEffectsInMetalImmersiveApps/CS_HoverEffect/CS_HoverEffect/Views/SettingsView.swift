/*
See the LICENSE.txt file for this sample’s licensing information.

Abstract:
A view that exposes runtime options.
*/

import SwiftUI

struct SettingsView: View {

    @Binding var appModel: AppModel

    var body: some View {
        List {
            Toggle(isOn: $appModel.enableFoveation, label: { Text("Foveation") })
                .disabled(appModel.isImmersiveSpaceOpen)
            if AppModel.supportsMSAA {
                Toggle(isOn: $appModel.enableMSAA, label: { Text("Enable MSAA") })
                    .disabled(appModel.isImmersiveSpaceOpen)
            }
            Toggle(isOn: $appModel.enableHoverEffects, label: { Text("Hover effects") })
                .enableOnlyOnVisionOS26()
                .disabled(appModel.isImmersiveSpaceOpen)
            VStack {
                Toggle(isOn: $appModel.enableRenderQuality, label: { Text("Enable render quality") })
                    .enableOnlyOnVisionOS26()
                    .disabled(appModel.isImmersiveSpaceOpen || !appModel.enableFoveation)
                if appModel.enableRenderQuality {
                    Slider(value: $appModel.renderQuality, in: 0...1)
                        .padding(.top, 12)
                }
            }
            HStack {
                Text("Debug colors")
                Slider(value: $appModel.debugFactor, in: 0...1, label: { EmptyView() })
            }
        }
    }
}

