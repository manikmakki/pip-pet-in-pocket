import QtQuick 2.12
import QtMultimedia 5.12

Rectangle {
    id: root
    color: "#030508"
    property int generation: 0
    property bool announced: false
    property var captureRequests: ({})
    property bool running: false
    property int actualStatus: camera.cameraStatus
    property int actualState: camera.cameraState
    property bool captureReady: camera.imageCapture.ready
    property int focusMode: camera.focus.focusMode
    property var focusModes: camera.focus.supportedFocusModes
    function start(device, nextGeneration) {
        console.log("PIP_CAMERA_START", device, nextGeneration)
        starter.stop()
        camera.cameraState = Camera.UnloadedState
        generation = nextGeneration
        announced = false
        camera.deviceId = device
        running = true
        starter.restart()
    }
    function stop() { running = false; starter.stop(); captureDelay.stop(); captureRequests = ({}); camera.cameraState = Camera.UnloadedState }
    function capture(path) {
        if (camera.focus.focusMode === Camera.FocusAuto) camera.searchAndLock()
        captureDelay.path = path; captureDelay.restart()
    }
    Timer {
        id: captureDelay; property string path: ""; interval: camera.focus.focusMode === Camera.FocusAuto ? 800 : 150
        onTriggered: if (root.running) {
            if (!camera.imageCapture.ready) { restart(); return }
            var id = camera.imageCapture.captureToLocation(path); root.captureRequests[id] = root.generation
        }
    }
    Timer { id: starter; interval: 150; onTriggered: if (root.running) camera.cameraState = Camera.ActiveState }
    Camera {
        id: camera
        captureMode: Camera.CaptureStillImage
        cameraState: Camera.UnloadedState
        onCameraStatusChanged: console.log("PIP_CAMERA_STATUS", cameraStatus, cameraState, root.running)
        onError: if (root.running) pipCamera.failed(root.generation, errorString)
        imageCapture.onImageSaved: { delete root.captureRequests[requestId]; pipCamera.saved(path) }
        imageCapture.onCaptureFailed: {
            var requestedGeneration = root.captureRequests[requestId]
            delete root.captureRequests[requestId]
            if (requestedGeneration !== undefined) pipCamera.failed(requestedGeneration, message)
        }
    }
    VideoOutput {
        anchors.fill: parent
        source: camera
        autoOrientation: true
        fillMode: VideoOutput.PreserveAspectFit
        filters: [pipFrames]
    }
    Timer {
        interval: 50; repeat: true; running: root.running && !root.announced
        onTriggered: if (camera.cameraState === Camera.ActiveState && camera.imageCapture.ready) {
            if (camera.focus.isFocusModeSupported(Camera.FocusContinuous)) camera.focus.focusMode = Camera.FocusContinuous
            else if (camera.focus.isFocusModeSupported(Camera.FocusAuto)) camera.focus.focusMode = Camera.FocusAuto
            if (camera.focus.isFocusPointModeSupported(Camera.FocusPointCenter)) camera.focus.focusPointMode = Camera.FocusPointCenter
            root.announced = true
            pipCamera.ready(root.generation)
        }
    }
}
