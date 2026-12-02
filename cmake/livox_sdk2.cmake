# Keep the SDK2 backend available both for a system install and for a clean colcon workspace.
set(LIVOX_LIDAR_SDK_ROOT "" CACHE PATH "Prefix of an installed Livox-SDK2")
option(LIVOX_FETCH_SDK2 "Build the pinned SDK2 if no installed SDK is found" ON)
find_path(LIVOX_LIDAR_SDK_INCLUDE_DIR NAMES livox_lidar_api.h
  HINTS "${LIVOX_LIDAR_SDK_ROOT}" PATH_SUFFIXES include)
find_library(LIVOX_LIDAR_SDK_LIBRARY NAMES livox_lidar_sdk_shared
  HINTS "${LIVOX_LIDAR_SDK_ROOT}" PATH_SUFFIXES lib lib64)

if(LIVOX_LIDAR_SDK_INCLUDE_DIR AND LIVOX_LIDAR_SDK_LIBRARY)
  message(STATUS "Using installed Livox-SDK2: ${LIVOX_LIDAR_SDK_LIBRARY}")
elseif(LIVOX_LIDAR_SDK_ROOT OR NOT LIVOX_FETCH_SDK2)
  message(FATAL_ERROR "Livox-SDK2 headers and library required. Set LIVOX_LIDAR_SDK_ROOT to the installed prefix or enable LIVOX_FETCH_SDK2.")
else()
  include(FetchContent)
  FetchContent_Declare(livox_sdk2
    URL "https://codeload.github.com/Livox-SDK/Livox-SDK2/tar.gz/c0796f04c143143899c87a773d9f6b7136453c0b"
    URL_HASH SHA256=f88bbe396d258e8ff786d42a2f00063c671405d680488a57822ba24ce88b9b35
    TIMEOUT 180
  )
  FetchContent_GetProperties(livox_sdk2)
  if(NOT livox_sdk2_POPULATED)
    FetchContent_Populate(livox_sdk2)
  endif()
  add_subdirectory("${livox_sdk2_SOURCE_DIR}/sdk_core" "${livox_sdk2_BINARY_DIR}/sdk_core" EXCLUDE_FROM_ALL)
  find_package(Threads REQUIRED)
  set_target_properties(livox_lidar_sdk_static PROPERTIES POSITION_INDEPENDENT_CODE ON CXX_STANDARD 11)
  target_link_libraries(livox_lidar_sdk_static PUBLIC Threads::Threads)
  set(LIVOX_LIDAR_SDK_LIBRARY livox_lidar_sdk_static)
  set(LIVOX_LIDAR_SDK_INCLUDE_DIR "${livox_sdk2_SOURCE_DIR}/include")

  install(FILES "${livox_sdk2_SOURCE_DIR}/LICENSE.txt"
    DESTINATION share/${PROJECT_NAME}/licenses/sdk2)
  foreach(dep FastCRC/LICENSE.md rapidjson/license.txt spdlog/LICENSE spdlog/spdlog/fmt/bundled/LICENSE.rst)
    get_filename_component(dir "${dep}" DIRECTORY)
    install(FILES "${livox_sdk2_SOURCE_DIR}/3rdparty/${dep}"
      DESTINATION "share/${PROJECT_NAME}/licenses/sdk2/3rdparty/${dir}")
  endforeach()
endif()
