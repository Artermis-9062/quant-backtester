cmake_minimum_required(VERSION 3.24)
project(qb_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

option(QB_SANITIZE "Build with AddressSanitizer + UndefinedBehaviorSanitizer" OFF)

add_library(qb_warnings INTERFACE)
target_compile_options(qb_warnings INTERFACE -Wall -Wextra -Wpedantic -Wconversion -Werror)
if(QB_SANITIZE)
  target_compile_options(qb_warnings INTERFACE -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
  target_link_options(qb_warnings INTERFACE -fsanitize=address,undefined)
endif()

add_library(qb_core src/portfolio.cpp)
target_include_directories(qb_core PUBLIC include)
target_link_libraries(qb_core PUBLIC qb_warnings)

include(FetchContent)
FetchContent_Declare(googletest
  URL https://github.com/google/googletest/archive/refs/tags/v1.17.0.tar.gz)
set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)
FetchContent_MakeAvailable(googletest)

enable_testing()
add_executable(qb_tests tests/portfolio_test.cpp)
target_link_libraries(qb_tests PRIVATE qb_core GTest::gtest_main)
include(GoogleTest)
gtest_discover_tests(qb_tests)
