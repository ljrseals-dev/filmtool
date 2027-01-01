#include "native/compiler/scene_compiler.hpp"

#include <cassert>
#include <iostream>
#include <string>

int main() {
    using filmtool::native::compiler::compile_scene;
    const std::string source = R"FTL(
# A deterministic Filmtool scene.
scene {
    width 640;
    height 360;
    seed 20270101;
    camera {
        position 0 2 12;
        forward 0 0 -1;
        up 0 1 0;
        focal_length_mm 35;
        sensor_width_mm 54.12;
        anamorphic_squeeze 1;
    }
    light {
        direction -0.4 -0.6 -0.7;
        color 0.72 0.84 1;
        intensity 2;
        haze_density 0.3;
    }
    sphere {
        center 0 2.5 0;
        radius 2.2;
    }
}
)FTL";
    const auto first = compile_scene(source);
    const auto second = compile_scene(source);
    assert(first.success && second.success);
    assert(first.scene.width == 640U && first.scene.height == 360U);
    assert(first.scene.seed == 20270101ULL);
    assert(first.ir == second.ir);
    assert(first.sha256 == second.sha256);
    assert(first.ir.rfind("FTLIR 1\n", 0U) == 0U);

    const auto defaults = compile_scene("scene { width 320; height 180; }");
    assert(defaults.success);
    assert(defaults.scene.width == 320U);

    assert(!compile_scene("scene { width 320; width 640; }").success);
    assert(!compile_scene("scene { width 320; unknown 1; }").success);
    assert(!compile_scene("scene { width 0; }").success);
    assert(!compile_scene("scene { width 320.5; }").success);
    assert(!compile_scene("scene { camera { focal_length_mm nan; } }").success);
    assert(!compile_scene("scene { camera { forward 0 0 0; } }").success);
    assert(!compile_scene("scene { light { intensity -1; } }").success);
    assert(!compile_scene("scene { sphere { radius 0; } }").success);
    assert(!compile_scene("scene { width 320; } trailing").success);
    assert(!compile_scene("scene { width 320").success);

    std::cout << "FTLC parser, validation, and deterministic IR tests passed\n";
    return 0;
}
