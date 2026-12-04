cmake_minimum_required(VERSION 3.15)
project(final_underwater_pipeline LANGUAGES CXX)

find_package(OpenCV REQUIRED COMPONENTS core imgcodecs imgproc highgui)

add_executable(run_pipeline run_pipeline.cpp)
add_executable(calculateing_time_cpp run_pipeline.cpp)
target_compile_definitions(calculateing_time_cpp PRIVATE UNDERWATER_BENCHMARK)

foreach(target run_pipeline calculateing_time_cpp)
    target_compile_features(${target} PRIVATE cxx_std_17)
    target_include_directories(${target} PRIVATE ${OpenCV_INCLUDE_DIRS})
    target_link_libraries(${target} PRIVATE ${OpenCV_LIBS})
endforeach()

target_compile_definitions(
    run_pipeline PRIVATE
    "PIPELINE_OUTPUT_ROOT=\"${CMAKE_CURRENT_SOURCE_DIR}/results\""
)
