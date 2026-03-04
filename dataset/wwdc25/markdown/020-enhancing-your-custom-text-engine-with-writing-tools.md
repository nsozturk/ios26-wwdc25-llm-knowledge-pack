# Enhancing your custom text engine with Writing Tools

Add Writing Tools support to your custom text engine to enhance the text editing experience.

Source: https://developer.apple.com/documentation/appkit/enhancing-your-custom-text-engine-with-writing-tools

## Overview

The systems provide easy-to-use and highly capable APIs for text editing, such as [NSTextView](https://developer.apple.com/documentation/AppKit/NSTextView), [UITextView](https://developer.apple.com/documentation/UIKit/UITextView), and SwiftUI [TextEditor](https://developer.apple.com/documentation/SwiftUI/TextEditor). These APIs handle text rendering, text input, and user interactions, support multiple languages, and provide many features like spell checking and Writing Tools. Apps generally use these APIs to implement text editing.

In some cases, apps may desire to build a custom text editing experience by implementing a custom text engine and integrating the editor with system-provided features, such as Writing Tools. The sample app demonstrates how to implement a basic [NSTextInputClient](https://developer.apple.com/documentation/AppKit/NSTextInputClient) view with Writing Tools support.

> **Note:** This sample code project is associated with WWDC25 session 265: [Dive deeper into Writing Tools](https://developer.apple.com/wwdc25/265/).

### Configure the sample code project

To configure the sample code project, do the following in Xcode:

1. Open the sample with the latest version of Xcode.
2. Set the developer team to let Xcode automatically manage the provisioning profile. For more information, see [Set the bundle ID](https://developer.apple.com/documentation/Xcode/preparing-your-app-for-distribution#Set-the-bundle-ID) and [Assign the project to a team](https://developer.apple.com/documentation/Xcode/preparing-your-app-for-distribution#Assign-the-project-to-a-team).
