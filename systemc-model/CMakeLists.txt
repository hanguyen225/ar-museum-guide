# ====================================================================================================
# FILE: systemc-model/CMakeLists.txt  -  building instructions: how model.exe is made from the C++ files
# cmake reads this file and prepares the compiler. The Pi does not need any of this.
# ====================================================================================================

# Oldest cmake version that works
cmake_minimum_required(VERSION 3.20)
# Name of the project; CXX = C++
project(ar_guide_model CXX)
# Use the language version C++17
set(CMAKE_CXX_STANDARD 17)          # same standard the SystemC library was built with
# No other version is allowed
set(CMAKE_CXX_STANDARD_REQUIRED ON)
# If nothing was chosen:
if(NOT CMAKE_BUILD_TYPE)
  # build the fast version
  set(CMAKE_BUILD_TYPE Release)
endif()
# Find the SystemC library
find_package(SystemCLanguage CONFIG REQUIRED)
# The program "model" is made from main.cpp (which includes the other files)
add_executable(model src/main.cpp)
# Connect it with the SystemC library
target_link_libraries(model PRIVATE SystemC::systemc)
# With the compiler MinGW on Windows:
if(MINGW)
  # put all libraries into the .exe, so that it runs on any Windows PC
  target_link_options(model PRIVATE -static)
endif()
