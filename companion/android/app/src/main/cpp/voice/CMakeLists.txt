set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
foreach(option USE_ASYNC USE_MBROLA USE_LIBSONIC USE_LIBPCAUDIO USE_KLATT USE_SPEECHPLAYER COMPILE_INTONATIONS ENABLE_TESTS BUILD_TESTING)
    set(${option} OFF CACHE BOOL "" FORCE)
endforeach()
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
# Upstream's dependency probe otherwise downloads Sonic even with it disabled.
# Supply the real pinned source locally so configuration remains offline.
add_library(pip_voice_sonic STATIC "${PIP_TTS_DIR}/sources/sonic/sonic.c")
set(SONIC_LIB pip_voice_sonic CACHE STRING "" FORCE)
set(SONIC_INC "${PIP_TTS_DIR}/sources/sonic" CACHE PATH "" FORCE)
add_subdirectory("${PIP_TTS_DIR}/sources/neural" "${CMAKE_CURRENT_BINARY_DIR}/espeak-neural" EXCLUDE_FROM_ALL)

set(FALLBACK "${PIP_TTS_DIR}/sources/fallback")
file(GLOB FALLBACK_C CONFIGURE_DEPENDS "${FALLBACK}/src/libespeak-ng/*.c")
list(FILTER FALLBACK_C EXCLUDE REGEX "/(event|fifo|espeak_command|mbrowrap)\\.c$")
file(GLOB FALLBACK_UCD CONFIGURE_DEPENDS "${FALLBACK}/src/ucd-tools/src/*.c")
add_library(pip_espeak151 STATIC ${FALLBACK_C} ${FALLBACK_UCD}
    "${FALLBACK}/src/speechPlayer/src/frame.cpp"
    "${FALLBACK}/src/speechPlayer/src/speechPlayer.cpp"
    "${FALLBACK}/src/speechPlayer/src/speechWaveGenerator.cpp")
set_target_properties(pip_espeak151 PROPERTIES CXX_STANDARD 11)
target_include_directories(pip_espeak151 PRIVATE "${FALLBACK}/android/jni/include"
    "${FALLBACK}/src/include" "${FALLBACK}/src/ucd-tools/src/include" "${FALLBACK}/src/speechPlayer/include")
target_compile_definitions(pip_espeak151 PRIVATE INCLUDE_KLATT INCLUDE_SPEECHPLAYER)
target_compile_options(pip_espeak151 PRIVATE -fvisibility=hidden -fwrapv)

add_library(pip_ort SHARED IMPORTED)
set_target_properties(pip_ort PROPERTIES IMPORTED_LOCATION "${PIP_TTS_DIR}/lib/libonnxruntime.so")
add_library(pip_amy SHARED amy-jni.cpp)
target_include_directories(pip_amy PRIVATE "${PIP_TTS_DIR}/include")
target_link_libraries(pip_amy PRIVATE espeak-ng pip_ort)
add_library(pip_espeak SHARED fallback-jni.cpp)
target_include_directories(pip_espeak PRIVATE "${FALLBACK}/src/include")
target_link_libraries(pip_espeak PRIVATE pip_espeak151)
foreach(library pip_amy pip_espeak)
    target_include_directories(${library} PRIVATE "${PIP_CORE}" "${CMAKE_CURRENT_SOURCE_DIR}/..")
    target_compile_options(${library} PRIVATE -Wall -Wextra -Werror)
    # Both eSpeak versions have process-global C symbols. Keep each private to
    # its own DSO, exporting only our JNI entry points.
    target_link_options(${library} PRIVATE "-Wl,--version-script=${CMAKE_CURRENT_SOURCE_DIR}/exports.map")
    set_property(TARGET ${library} APPEND PROPERTY LINK_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/exports.map")
endforeach()
