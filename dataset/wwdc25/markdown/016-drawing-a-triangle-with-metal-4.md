# Drawing a triangle with Metal 4

Render a colorful, rotating 2D triangle by running draw commands with a render pipeline on a GPU.

Source: https://developer.apple.com/documentation/metal/drawing-a-triangle-with-metal-4

## Overview

This sample demonstrates how to render imagery by sending commands to the GPU with the Metal 4 API, and relates to WWDC25 session 205: [Discover Metal 4](https://developer.apple.com/wwdc25/205).

Multiple times a second, the sample’s app displays a colorful triangle by:

1. Updating the vertex data for the triangle
2. Encoding draw commands as a of visual content
3. Running the draw commands on a Metal device that represents an Apple silicon GPU
4. Updating the display after the GPU finishes rendering that frame

Apps can give a person the impression of motion by rendering and displaying frames at a sufficient frequency, typically at 60 frames or more per second.

The renderer encodes one frame at a time, and has three frames of content in flight at the same time. Starting when the first frame is visible on the display, the renderer is continually managing three frames at once:

- The first frame is in its final lifetime phase as the frame that’s visible to a person on the device’s display.
- The second frame is in its second lifetime phase where the GPU renders it in a , which is the collection of render commands that draw the triangle.
- The third frame is in its first lifetime phase where the renderer encodes the draw commands for the next render pass by using the Metal API on the CPU.

The renderer manages the frames as each progresses through its three lifetime phases. The diagram below illustrates how the first frames move through time, where each column represents a snapshot of the app’s current frames and their states:

### Create a renderer

The sample implements two separate renderer classes and the app creates a new instance of the one that’s appropriate for the system it’s running on. The two classes are:

- `Metal4Renderer`, a renderer class that works with the Metal 4 API
- `MetalRenderer`, a renderer class that works with previous Metal API versions

The app checks whether the system supports Metal 4 by calling [supportsFamily(_:)](https://developer.apple.com/documentation/metal/mtldevice/supportsfamily(_:)) in the `MetalKitViewDelegate` class.

The app creates a Metal 4 renderer if the operating system supports [MTLGPUFamily.metal4](https://developer.apple.com/documentation/metal/mtlgpufamily/metal4); otherwise it creates an instance of the other renderer, which supports previous versions of Metal.

The two renderers are identical in their behavior, but they use different Metal API generations to submit the same render commands to the GPU.

> **Note:** You may only need to implement a renderer that supports one Metal API depending on the platforms and devices you want your app to support.

### Create long-term resources

The Metal 4 renderer’s initializer starts by creating an instance of [MTL4CommandQueue](https://developer.apple.com/documentation/metal/mtl4commandqueue), [MTL4CommandBuffer](https://developer.apple.com/documentation/metal/mtl4commandbuffer), and [MTLLibrary](https://developer.apple.com/documentation/metal/mtllibrary) with the view’s [MTLDevice](https://developer.apple.com/documentation/metal/mtldevice).

Generally, you send work to the GPU by encoding commands into a command buffer, and then submitting one or more command buffers to a queue. Your app can have multiple command buffers and queues, but the sample’s `Metal4Renderer` class needs only one of each.

The initializer creates other resources the renderer needs by calling helper methods.

The renderer defines `kMaxFramesInFlight` near the top of its primary source file.

The sample applies this constant when it creates separate instances of the resources the renderer needs for each in-flight frame, which includes the buffers that store a triangle’s geometry and color information.

Most of the helper methods that create the renderer’s long-term resources at launch are relatively short. For example, the `makeTriangleDataBuffers:` method creates `kMaxFramesInFlight` instances of [MTLBuffer](https://developer.apple.com/documentation/metal/mtlbuffer) because each in-flight frame needs a separate buffer to store its triangle vertex data.

Creating a separate buffer instance for each in-flight frame eliminates the possibility of modifying a buffer for a later frame before or as the GPU reads from the same buffer to render an earlier frame.

The `makeArgumentTable` method creates just a single argument table that the renderer can reuse each time it encodes render commands into a render pass the GPU eventually runs. You set the resource bindings for any pass you encode with an [MTL4CommandBuffer](https://developer.apple.com/documentation/metal/mtl4commandbuffer), including compute and render passes, by configuring an [MTL4ArgumentTable](https://developer.apple.com/documentation/metal/mtl4argumenttable) instance.

Each argument table can store bindings to instances of various resource types, including:

- [MTLBuffer](https://developer.apple.com/documentation/metal/mtlbuffer)
- [MTLTexture](https://developer.apple.com/documentation/metal/mtltexture)
- [MTLTensor](https://developer.apple.com/documentation/metal/mtltensor)
- [MTLSamplerState](https://developer.apple.com/documentation/metal/mtlsamplerstate)
- [MTLAccelerationStructure](https://developer.apple.com/documentation/metal/mtlaccelerationstructure)

For this sample, the argument table only needs to store two buffer bindings, one for the buffer that stores vertex triangle data, and another buffer that stores the viewport’s width and height.

> **Tip:** You can help minimize an app’s memory footprint by reducing the number of binding entries in an argument table to what your renderer needs.

The `makeResidencySet` and `makeCommandAllocators:` methods create a single [MTLResidencySet](https://developer.apple.com/documentation/metal/mtlresidencyset) instance, and an [MTL4CommandAllocator](https://developer.apple.com/documentation/metal/mtl4commandallocator) instance for each in-flight frame, respectively.

The end of the initializer configures the renderer’s initial state so that it’s ready to render the first frame when the system requests it.

The initializer adds two residency sets to the renderer’s command queue:

- The long-term residency set, which the renderer configures to track all of its [MTLBuffer](https://developer.apple.com/documentation/metal/mtlbuffer) instances
- The view’s residency set, which MetalKit configures

See [Simplifying GPU resource management with residency sets](https://developer.apple.com/documentation/metal/simplifying-gpu-resource-management-with-residency-sets) for more information about working with residency sets.

### Create a render pipeline

The renderer’s `compileRenderPipeline:` method creates a render pipeline by configuring an [MTL4RenderPipelineDescriptor](https://developer.apple.com/documentation/metal/mtl4renderpipelinedescriptor) instance and passing it to an [MTL4Compiler](https://developer.apple.com/documentation/metal/mtl4compiler) instance’s [newRenderPipelineStateWithDescriptor:compilerTaskOptions:error:](https://developer.apple.com/documentation/metal/mtl4compiler/newrenderpipelinestatewithdescriptor:compilertaskoptions:error:) method.

The renderer’s `configureRenderPipeline:` method sets the various properties the compiler needs to create a render pipeline state.

The `makeVertexShaderConfiguration` helper method creates an [MTL4LibraryFunctionDescriptor](https://developer.apple.com/documentation/metal/mtl4libraryfunctiondescriptor) instance that refers to the renderer’s vertex shader.

Similarly, the `makeFragmentShaderConfiguration` helper method creates another function descriptor instance that refers to the renderer’s fragment shader.

### Draw a frame by encoding a render pass

The app is ready to render frames after its renderer creates and sets up all its resources at launch, including data buffers and a render pipeline state. Each time the system calls the app’s [draw(in:)](https://developer.apple.com/documentation/MetalKit/MTKViewDelegate/draw(in:)) method, its [MTKViewDelegate](https://developer.apple.com/documentation/MetalKit/MTKViewDelegate) implementation calls the renderer’s `renderFrameToView:` method, which encodes and runs the commands that render the frame with the following steps:

1. Check that the [MTKView](https://developer.apple.com/documentation/MetalKit/MTKView) parameter has valid [currentDrawable](https://developer.apple.com/documentation/MetalKit/MTKView/currentDrawable) and [currentMTL4RenderPassDescriptor](https://developer.apple.com/documentation/MetalKit/MTKView/currentMTL4RenderPassDescriptor) properties.
2. Increment the frame number, which tracks the resources it can reuse from previous frames that don’t need them any longer.
3. Prepare a command buffer.
4. Create and configure a render pass encoder.
5. Set the viewport to the size of the app’s view.
6. Configure the arguments for the render pass, which in this case are two data buffers.
7. Encode a draw command for the triangle.
8. Mark the end of the render pass and the command buffer that contains it.
9. Run the render pass by submitting the command buffer to the Metal device’s command queue, and display the result when it finishes.
10. Notify the renderer when it’s safe to reuse this frame’s resources for a new frame by signaling its shared event.

The remaining sections explain the important details of these steps.

### Prepare a command buffer

The renderer uses the same [MTL4CommandBuffer](https://developer.apple.com/documentation/metal/mtl4commandbuffer) instance to render every frame. You can reuse a Metal 4 command buffer instance immediately after submitting it to an [MTL4CommandQueue](https://developer.apple.com/documentation/metal/mtl4commandqueue). This is because a command allocator stores a record of the command buffer’s contents when you submit it to a queue.

The renderer prepares the command buffer for a new set of commands by calling its [beginCommandBuffer(allocator:)](https://developer.apple.com/documentation/metal/mtl4commandbuffer/begincommandbuffer(allocator:)) method.

The renderer reuses an [MTL4CommandAllocator](https://developer.apple.com/documentation/metal/mtl4commandallocator) instance the GPU no longer needs by rotating through the `kMaxFramesInFlight` allocators it creates at launch.

> **Important:** Unlike a command buffer, you can’t immediately reuse an allocator after submitting a command buffer to a queue, but you can after the device finishes running the passes in the command buffer you associate with the allocator.

The renderer ensures the next allocator in the rotation is available by calling the `waitOnSharedEvent:forEarlierFrame:` method. That method calls the [wait(untilSignaledValue:timeoutMS:)](https://developer.apple.com/documentation/metal/mtlsharedevent/wait(untilsignaledvalue:timeoutms:)) method of the renderer’s [MTLSharedEvent](https://developer.apple.com/documentation/metal/mtlsharedevent) instance, which can potentially block the caller for 10 milliseconds before it returns.

The command queue updates the shared event after the Metal device finishes rendering the previous frame that uses the same allocator, which indicates to this method that it’s now available to reuse. Ideally, the shared event’s method returns immediately because the earlier frame using the allocator is done rendering and no longer needs it.

### Create an encoder for a render pass

The `renderFrameToView:` method creates a render command encoder by retrieving an [MTL4RenderPassDescriptor](https://developer.apple.com/documentation/metal/mtl4renderpassdescriptor) instance from the view’s [currentMTL4RenderPassDescriptor](https://developer.apple.com/documentation/MetalKit/MTKView/currentMTL4RenderPassDescriptor) property and passing it to the command buffer’s [makeRenderCommandEncoder(descriptor:options:)](https://developer.apple.com/documentation/metal/mtl4commandbuffer/makerendercommandencoder(descriptor:options:)) method. The view’s property represents a valid configuration for a render pass to render a frame in a format that’s compatible with that view.

The command buffer’s factory method returns an [MTL4RenderCommandEncoder](https://developer.apple.com/documentation/metal/mtl4rendercommandencoder) instance, which provides methods that configure a render pass and encode the commands for that pass.

The method also gives the render encoder a unique name that can help you identify its render pass from other passes in Metal debugger. For more information about Metal debugger and inspecting passes, see:

- [Metal debugger](https://developer.apple.com/documentation/Xcode/Metal-debugger)
- [Analyzing your Metal workload](https://developer.apple.com/documentation/Xcode/Analyzing-your-Metal-workload)

### Configure the viewport for the render pass

The renderer’s `setViewport` method configures an [MTLViewport](https://developer.apple.com/documentation/metal/mtlviewport) and passes it to the encoder’s [setViewport(_:)](https://developer.apple.com/documentation/metal/mtl4rendercommandencoder/setviewport(_:))method.

The method configures the viewport’s 2D size by setting the `x` and `y` members to the dimensions of the app’s view, in pixels.

### Configure any arguments for the render pass

The renderer’s `setRenderPassArguments:` method configures two arguments for the render pass, both of which are [MTLBuffer](https://developer.apple.com/documentation/metal/mtlbuffer) instances.

The method retrieves the next triangle vertex buffer in the rotation. Each render pass needs its own copy of triangle vertex data because the data for each frame is unique, and the GPU needs access to each frame’s input data until it finishes rendering that frame. The renderer tracks and rotates through `kMaxFramesInFlight` buffers of triangle vertex data in an array, similar to the command allocators because each frame has slightly different coordinates for the triangle as it rotates.

The method calls the renderer’s `configureVertexDataForBuffer:` method, which calculates the positions of the triangle’s vertices by applying a rotation angle and then copies the vertex data into the [MTLBuffer](https://developer.apple.com/documentation/metal/mtlbuffer).

### Encode draw commands

The renderer draws exactly one triangle with a single call to [drawPrimitives(primitiveType:vertexStart:vertexCount:)](https://developer.apple.com/documentation/metal/mtl4rendercommandencoder/drawprimitives(primitivetype:vertexstart:vertexcount:)):

This renderer only needs one draw command, but yours can encode multiple drawing commands in a single render pass.

### End the render pass

The `renderFrameToView:` method marks the conclusion of the render pass by calling the encoder’s [endEncoding()](https://developer.apple.com/documentation/metal/mtl4commandencoder/endencoding()) method.

It then marks the end of the command buffer by calling its [endCommandBuffer()](https://developer.apple.com/documentation/metal/mtl4commandbuffer/endcommandbuffer()) method because it only needs to encode a single render pass. However, your app can encode multiple passes of different types in a single command buffer with a series of encoder types, including the following:

- [MTL4ComputeCommandEncoder](https://developer.apple.com/documentation/metal/mtl4computecommandencoder)
- [MTL4RenderCommandEncoder](https://developer.apple.com/documentation/metal/mtl4rendercommandencoder)
- [MTL4MachineLearningCommandEncoder](https://developer.apple.com/documentation/metal/mtl4machinelearningcommandencoder)

### Run the render pass by submitting the command buffer

The renderer sends the command buffer to run on the GPU in its `submitCommandBufferForView:` method. The method starts by retrieving the [CAMetalDrawable](https://developer.apple.com/documentation/QuartzCore/CAMetalDrawable) instance the view stores in its [currentDrawable](https://developer.apple.com/documentation/MetalKit/MTKView/currentDrawable) property.

> **Note:** The view’s current drawable is the same instance as the one in the view’s [currentMTL4RenderPassDescriptor](https://developer.apple.com/documentation/MetalKit/MTKView/currentMTL4RenderPassDescriptor) convenience property, specifically the first entry in the descriptor’s [colorAttachments](https://developer.apple.com/documentation/metal/mtl4renderpassdescriptor/colorattachments) property, which the renderer uses to create each render pass encoder.

The method adds the following actions to the renderer’s [MTL4CommandQueue](https://developer.apple.com/documentation/metal/mtl4commandqueue) instance, which run on the GPU timeline:

1. Wait for the view’s drawable with the [waitForDrawable(_:)](https://developer.apple.com/documentation/metal/mtl4commandqueue/waitfordrawable(_:)) method.
2. Submit the command buffer to run on the GPU with the [commit:count:](https://developer.apple.com/documentation/metal/mtl4commandqueue/commit:count:) method.
3. Notify the drawable that the GPU is finished running the render pass with the [signalDrawable(_:)](https://developer.apple.com/documentation/metal/mtl4commandqueue/signaldrawable(_:)) method.

The Metal device needs to wait until the view’s drawable is available because it stores the output from the render pass and provides the mechanism that updates the content on the display. When the drawable is ready, the GPU runs the single render pass in the command buffer, which saves the results to the drawable’s texture.

> **Note:** Your app can submit one or more Metal 4 command buffers to any command queue, if and only if the command buffers and command queues come from the same Metal device.

The method concludes by calling the drawable’s [present()](https://developer.apple.com/documentation/metal/mtldrawable/present()) method, which instructs the drawable to show its content on the device’s display shortly after it gets the notification from the command queue. The [MTLDrawable](https://developer.apple.com/documentation/metal/mtldrawable) protocol defines this method, which the [CAMetalDrawable](https://developer.apple.com/documentation/QuartzCore/CAMetalDrawable) protocol inherits.

### Notify the renderer when a frame’s resources are ready for reuse

The last command the `renderFrameToView:` method adds to the command queue notifies the renderer when it can reuse this frame’s triangle vertex buffer and command allocator, by signaling its [MTLSharedEvent](https://developer.apple.com/documentation/metal/mtlsharedevent) instance with the current frame number.

For example, if the `frameNumber` equals `4` and `kMaxFramesInFlight` equals `3`, this signal informs the renderer when its okay to reuse the fourth frame’s resources and apply them for frame seven.
