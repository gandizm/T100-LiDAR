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
# Build the same patched SDK in the ROS workspace and in a standalone prefix.
# Never patch a caller's source tree, including FETCHCONTENT_SOURCE_DIR overrides.
set(sdk_source "${CMAKE_CURRENT_BINARY_DIR}/livox-sdk2-agras")
file(MAKE_DIRECTORY "${sdk_source}")
file(COPY "${livox_sdk2_SOURCE_DIR}/sdk_core" "${livox_sdk2_SOURCE_DIR}/include"
     "${livox_sdk2_SOURCE_DIR}/3rdparty" DESTINATION "${sdk_source}")
# Always initialize the patched files from the pinned originals.
foreach(path sdk_core/livox_lidar_sdk.cpp sdk_core/command_handler/general_command_handler.cpp
             sdk_core/data_handler/data_handler.cpp sdk_core/data_handler/data_handler.h)
  configure_file("${livox_sdk2_SOURCE_DIR}/${path}" "${sdk_source}/${path}" COPYONLY)
endforeach()
find_program(LIVOX_GIT NAMES git REQUIRED)
# The SDK copy can sit inside the driver's Git checkout. Keep Git from
# interpreting the SDK patch paths relative to the parent repository.
execute_process(COMMAND "${CMAKE_COMMAND}" -E env --unset=GIT_DIR --unset=GIT_WORK_TREE
                  "GIT_CEILING_DIRECTORIES=${CMAKE_CURRENT_BINARY_DIR}"
                  "${LIVOX_GIT}" apply --whitespace=nowarn
                "${CMAKE_CURRENT_LIST_DIR}/livox_sdk2_agras.patch"
                WORKING_DIRECTORY "${sdk_source}" RESULT_VARIABLE patch_status)
if(patch_status)
  message(FATAL_ERROR "The Agras patch requires the pinned Livox-SDK2 source.")
endif()
file(STRINGS "${sdk_source}/sdk_core/livox_lidar_sdk.cpp" agras_hook
     REGEX "agras::Requested")
if(NOT agras_hook)
  message(FATAL_ERROR "The Livox SDK2 Agras patch was skipped.")
endif()
add_subdirectory("${sdk_source}/sdk_core" "${CMAKE_CURRENT_BINARY_DIR}/livox-sdk2-build" EXCLUDE_FROM_ALL)
find_package(Threads REQUIRED)
foreach(target livox_lidar_sdk_static livox_lidar_sdk_shared)
  target_compile_features(${target} PRIVATE cxx_std_17)
  target_include_directories(${target} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/agras")
  target_sources(${target} PRIVATE
      "${CMAKE_CURRENT_SOURCE_DIR}/src/agras/agras_sdk.cpp"
      "${CMAKE_CURRENT_SOURCE_DIR}/src/agras/agras_input.cpp"
      "${CMAKE_CURRENT_SOURCE_DIR}/src/agras/agras_control.cpp"
      "${CMAKE_CURRENT_SOURCE_DIR}/src/agras/agras_protocol.cpp")
  target_link_libraries(${target} PRIVATE Threads::Threads)
endforeach()
set(LIVOX_LIDAR_SDK_LIBRARY livox_lidar_sdk_shared)
set(LIVOX_LIDAR_SDK_INCLUDE_DIR "${sdk_source}/include")
install(TARGETS livox_lidar_sdk_shared LIBRARY DESTINATION lib)
install(DIRECTORY "${sdk_source}/include/" DESTINATION include FILES_MATCHING PATTERN "*.h")
install(FILES src/agras/livox_lidar_agras.h DESTINATION include)

install(FILES "${livox_sdk2_SOURCE_DIR}/LICENSE.txt"
  DESTINATION share/${PROJECT_NAME}/licenses/sdk2)
foreach(dep FastCRC/LICENSE.md rapidjson/license.txt spdlog/LICENSE spdlog/spdlog/fmt/bundled/LICENSE.rst)
  get_filename_component(dir "${dep}" DIRECTORY)
  install(FILES "${livox_sdk2_SOURCE_DIR}/3rdparty/${dep}"
    DESTINATION "share/${PROJECT_NAME}/licenses/sdk2/3rdparty/${dir}")
endforeach()
