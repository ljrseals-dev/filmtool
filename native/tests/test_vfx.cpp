#include "native/core/sha256.hpp"
#include "native/vfx/composite.hpp"
#include "native/vfx/render.hpp"
#include <cassert>
#include <cmath>
#include <iostream>

int main() {
    using namespace filmtool::native;
    vfx::ParticleSoA p1,p2;
    assert(p1.initialize(256U,42U)&&p2.initialize(256U,42U));
    vfx::SmokeGrid g1(8U,8U,8U,0.4F),g2(8U,8U,8U,0.4F);
    for(int i=0;i<8;++i) {
        assert(vfx::step(p1,g1,1.0F/24.0F)==core::ErrorCode::Ok);
        assert(vfx::step(p2,g2,1.0F/24.0F)==core::ErrorCode::Ok);
    }
    assert(core::Sha256::hash_floats(p1.px)==core::Sha256::hash_floats(p2.px));
    assert(core::Sha256::hash_floats(g1.density)==core::Sha256::hash_floats(g2.density));
    assert(vfx::step(p1,g1,0.0F)==core::ErrorCode::InvalidParameter);
    vfx::Scene scene{};scene.width=96U;scene.height=54U;
    auto a=vfx::render(scene,g1);assert(a.ok());
    auto b=vfx::render(scene,g2);assert(b.ok());
    auto c1=vfx::composite(a.value,{1.0F,0.2F,0.01F,99U});
    auto c2=vfx::composite(b.value,{1.0F,0.2F,0.01F,99U});
    assert(c1.ok()&&c2.ok());
    const auto h1=core::Sha256::hash_floats(c1.value.data);
    const auto h2=core::Sha256::hash_floats(c2.value.data);
    assert(h1==h2);
    auto bad_scene=scene;bad_scene.camera.focal_length_mm=0.0F;
    assert(!vfx::render(bad_scene,g1).ok());
    auto parallel_camera=scene;parallel_camera.camera.up=parallel_camera.camera.forward;
    assert(!vfx::render(parallel_camera,g1).ok());
    auto nan_camera=scene;nan_camera.camera.position.x=std::nanf("");
    assert(!vfx::render(nan_camera,g1).ok());
    auto invalid_grid=g1;invalid_grid.density.pop_back();
    assert(!vfx::render(scene,invalid_grid).ok());
    auto bad_comp=vfx::composite(a.value,{-1.0F,0.2F,0.01F,99U});
    assert(!bad_comp.ok());
    std::cout<<"deterministic vfx preview tests passed: "<<h1<<'\n';
    return 0;
}
