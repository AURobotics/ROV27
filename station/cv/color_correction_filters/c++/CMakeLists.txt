cmake_minimum_required(VERSION 3.15)
project(final_underwater_pipeline LANGUAGES CXX)

find_package(OpenCV REQUIRED COMPONENTS core imgcodecs imgproc highgui)

set(PIPELINE_ALGORITHMS
    algorithms/red_blue_compensation.cpp
    algorithms/white_balance.cpp
    algorithms/global_gray_world.cpp
)

add_executable(run_pipeline run_pipeline.cpp ${PIPELINE_ALGORITHMS})
add_executable(calculateing_time_cpp calculateing_time.cpp ${PIPELINE_ALGORITHMS})

foreach(target run_pipeline calculateing_time_cpp)
    target_compile_features(${target} PRIVATE cxx_std_17)
    target_include_directories(${target} PRIVATE ${OpenCV_INCLUDE_DIRS})
    target_link_libraries(${target} PRIVATE ${OpenCV_LIBS})
endforeach()

target_compile_definitions(
    run_pipeline PRIVATE
    "PIPELINE_OUTPUT_ROOT=\"${CMAKE_CURRENT_SOURCE_DIR}/results\""
)
