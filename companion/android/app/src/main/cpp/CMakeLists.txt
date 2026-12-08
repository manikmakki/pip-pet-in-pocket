cmake_minimum_required(VERSION 3.22)
project(pip_android LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(PIP_NATIVE "${CMAKE_CURRENT_SOURCE_DIR}/../../../../../native")
set(PIP_CORE "${CMAKE_CURRENT_SOURCE_DIR}/../../../../../core")
add_library(pip_face SHARED face-jni.cpp character-jni.cpp purr-jni.cpp vocal-jni.cpp environment-jni.cpp vision-jni.cpp camera-image-jni.cpp acoustic-jni.cpp attention-jni.cpp
    "${PIP_NATIVE}/face.cpp" "${PIP_NATIVE}/activity-body.cpp" "${PIP_NATIVE}/environment-body.cpp"
    "${PIP_CORE}/character.cpp" "${PIP_CORE}/independent.cpp" "${PIP_CORE}/purr.cpp" "${PIP_CORE}/vocal.cpp"
    "${PIP_CORE}/environment.cpp" "${PIP_CORE}/perception.cpp" "${PIP_CORE}/sensor-filter.cpp"
    "${PIP_CORE}/visual-attention.cpp" "${PIP_NATIVE}/visual-body.cpp" "${PIP_NATIVE}/vision-detector.cpp"
    "${PIP_CORE}/acoustic.cpp" "${PIP_NATIVE}/acoustic-body.cpp" "${PIP_CORE}/director.cpp" "${PIP_CORE}/attention.cpp")
target_include_directories(pip_face PRIVATE "${PIP_NATIVE}" "${PIP_CORE}")
target_include_directories(pip_face SYSTEM PRIVATE "${PIP_OPENCV_DIR}/include")
add_library(vosk SHARED IMPORTED)
set_target_properties(vosk PROPERTIES IMPORTED_LOCATION "${PIP_SPEECH_DIR}/lib/libvosk.so")
add_library(opencv SHARED IMPORTED)
set_target_properties(opencv PROPERTIES IMPORTED_LOCATION "${PIP_OPENCV_DIR}/lib/libopencv_java4.so")
target_link_libraries(pip_face PRIVATE opencv)
target_compile_options(pip_face PRIVATE -Wall -Wextra -Werror)
add_library(pip_recognizer SHARED speech-jni.cpp "${PIP_NATIVE}/speech-recognizer.cpp")
target_include_directories(pip_recognizer PRIVATE "${PIP_NATIVE}" "${PIP_CORE}")
target_include_directories(pip_recognizer SYSTEM PRIVATE "${PIP_SPEECH_DIR}/include")
target_link_libraries(pip_recognizer PRIVATE vosk)
target_compile_options(pip_recognizer PRIVATE -Wall -Wextra -Werror)
add_subdirectory(voice)
