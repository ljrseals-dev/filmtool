cmake_minimum_required(VERSION 3.20)
project(filmtool_native LANGUAGES CXX)

option(FILMTOOL_ENABLE_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" ON)
option(FILMTOOL_BUILD_TESTS "Build native deterministic tests" ON)

add_library(filmtool_native INTERFACE)
target_include_directories(filmtool_native INTERFACE ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_features(filmtool_native INTERFACE cxx_std_20)

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(filmtool_native INTERFACE -Wall -Wextra -Wpedantic -Werror)
  if(FILMTOOL_ENABLE_SANITIZERS)
    target_compile_options(filmtool_native INTERFACE -fsanitize=address,undefined -fno-omit-frame-pointer)
    target_link_options(filmtool_native INTERFACE -fsanitize=address,undefined)
  endif()
elseif(MSVC)
  target_compile_options(filmtool_native INTERFACE /W4 /WX /permissive-)
endif()

add_executable(filmtool_native_cli native/cli/main.cpp)
target_link_libraries(filmtool_native_cli PRIVATE filmtool_native)

if(FILMTOOL_BUILD_TESTS)
  enable_testing()
  add_executable(filmtool_native_tests native/tests/test_filmtool.cpp)
  target_link_libraries(filmtool_native_tests PRIVATE filmtool_native)
  add_test(NAME filmtool_native_determinism COMMAND filmtool_native_tests)
endif()

add_executable(filmtool_vfx_cli native/vfx/main.cpp)
target_link_libraries(filmtool_vfx_cli PRIVATE filmtool_native)

add_executable(ftlc native/compiler/main.cpp)
target_link_libraries(ftlc PRIVATE filmtool_native)

if(FILMTOOL_BUILD_TESTS)
  add_executable(filmtool_vfx_tests native/tests/test_vfx.cpp)
  target_link_libraries(filmtool_vfx_tests PRIVATE filmtool_native)
  add_test(NAME filmtool_vfx_determinism COMMAND filmtool_vfx_tests)

  add_executable(filmtool_ftlc_tests native/tests/test_ftlc.cpp)
  target_link_libraries(filmtool_ftlc_tests PRIVATE filmtool_native)
  add_test(NAME filmtool_ftlc_determinism COMMAND filmtool_ftlc_tests)
endif()
