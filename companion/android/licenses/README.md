# Android vision runtime notices

`opencv-4.12.0/` preserves the official SDK's root `LICENSE` and complete
`sdk/etc/licenses/` inventory. The SDK archive and AAR are pinned in
[`opencv-runtime.json`](../opencv-runtime.json). Their ARM64 `libopencv_java4.so`
bytes were verified identical. The notice inventory includes notices for optional
SDK components; inclusion does not imply every component is linked on ARM64.

The build packages these notices, the unchanged YuNet/MediaPipe model licenses,
and the pinned Android NDK's toolchain notice for the one shared libc++ runtime.
OpenCV headers and binaries remain verified downloaded build inputs, outside Git.
