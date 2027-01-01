#include "native/core/sha256.hpp"
#include "native/vfx/composite.hpp"
#include "native/vfx/render.hpp"
#include "native/vfx/volumetrics.hpp"
#include "native/vfx/particle_volume.hpp"
#include "native/vfx/velocity_field.hpp"
#include "native/vfx/combustion.hpp"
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

    vfx::SmokeGrid smoke_a(12U,10U,8U,0.0F);
    vfx::SmokeGrid smoke_b(12U,10U,8U,0.0F);
    const auto source=smoke_a.index(5U,3U,4U);
    smoke_a.density[source]=0.9F;
    smoke_b.density[source]=0.9F;
    const auto initial_smoke_hash=core::Sha256::hash_floats(smoke_a.density);
    const vfx::SmokeTransportParams transport{{0.2F,0.0F,0.0F},0.5F,0.06F,0.08F};
    for(int i=0;i<6;++i) {
        assert(vfx::advance_smoke(smoke_a,1.0F/30.0F,transport)==core::ErrorCode::Ok);
        assert(vfx::advance_smoke(smoke_b,1.0F/30.0F,transport)==core::ErrorCode::Ok);
    }
    assert(core::Sha256::hash_floats(smoke_a.density)==core::Sha256::hash_floats(smoke_b.density));
    assert(core::Sha256::hash_floats(smoke_a.density)!=initial_smoke_hash);
    assert(smoke_a.valid());
    bool changed=false;
    for(std::size_t i=0;i<smoke_a.density.size();++i) {
        assert(std::isfinite(smoke_a.density[i]));
        assert(smoke_a.density[i]>=0.0F&&smoke_a.density[i]<=1.0F);
        changed=changed||smoke_a.density[i]!=smoke_b.density[i];
    }
    (void)changed;
    assert(vfx::advance_smoke(smoke_a,0.0F,transport)==core::ErrorCode::InvalidParameter);
    auto bad_transport=transport;bad_transport.velocity.x=std::nanf("");
    assert(vfx::advance_smoke(smoke_a,1.0F/30.0F,bad_transport)==core::ErrorCode::InvalidParameter);
    auto unstable_transport=transport;unstable_transport.diffusion=10.0F;
    assert(vfx::advance_smoke(smoke_a,0.1F,unstable_transport)==core::ErrorCode::InvalidParameter);
    auto corrupt_smoke=smoke_a;corrupt_smoke.scratch.clear();
    assert(vfx::advance_smoke(corrupt_smoke,1.0F/30.0F,transport)==core::ErrorCode::EmptyBuffer);

    vfx::SmokeGrid volume_a(16U,12U,16U,0.0F);
    vfx::SmokeGrid volume_b(16U,12U,16U,0.0F);
    const vfx::ParticleVolumeParams inject_params{
        {-8.0F,0.0F,-8.0F},{8.0F,12.0F,8.0F},0.002F,0.0F};
    assert(vfx::inject_particles(p1,volume_a,inject_params)==core::ErrorCode::Ok);
    assert(vfx::inject_particles(p2,volume_b,inject_params)==core::ErrorCode::Ok);
    const auto volume_hash=core::Sha256::hash_floats(volume_a.density);
    assert(volume_hash==core::Sha256::hash_floats(volume_b.density));
    bool has_density=false;
    for(float density:volume_a.density) {
        assert(std::isfinite(density)&&density>=0.0F&&density<=1.0F);
        has_density=has_density||density>0.0F;
    }
    assert(has_density);
    auto invalid_injection=inject_params;
    invalid_injection.maximum.x=invalid_injection.minimum.x;
    assert(vfx::inject_particles(p1,volume_a,invalid_injection)==core::ErrorCode::InvalidParameter);
    auto bad_particle=p1;
    bad_particle.px[0]=std::nanf("");
    assert(vfx::inject_particles(bad_particle,volume_a,inject_params)==core::ErrorCode::EmptyBuffer);


    vfx::VelocityGrid velocity_a(12U,10U,8U);
    vfx::VelocityGrid velocity_b(12U,10U,8U);
    assert(velocity_a.valid()&&velocity_b.valid());
    constexpr float tau=6.28318530718F;
    for(std::uint32_t z=0;z<velocity_a.nz;++z) {
        for(std::uint32_t y=0;y<velocity_a.ny;++y) {
            for(std::uint32_t x=0;x<velocity_a.nx;++x) {
                const auto i=velocity_a.index(x,y,z);
                const float ax=tau*static_cast<float>(x)/static_cast<float>(velocity_a.nx);
                const float ay=tau*static_cast<float>(y)/static_cast<float>(velocity_a.ny);
                const float az=tau*static_cast<float>(z)/static_cast<float>(velocity_a.nz);
                velocity_a.u[i]=0.12F+0.35F*std::sin(ax)+0.08F*std::cos(ay);
                velocity_a.v[i]=-0.03F+0.27F*std::sin(ay)+0.05F*std::cos(az);
                velocity_a.w[i]=0.02F+0.22F*std::sin(az)+0.04F*std::cos(ax);
                velocity_b.u[i]=velocity_a.u[i];
                velocity_b.v[i]=velocity_a.v[i];
                velocity_b.w[i]=velocity_a.w[i];
            }
        }
    }
    const vfx::ProjectionParams projection{1.0F,1.0F,1.0F,120U};
    const double divergence_before=vfx::divergence_l2(velocity_a,projection);
    assert(divergence_before>0.01);
    assert(vfx::project_velocity(velocity_a,projection)==core::ErrorCode::Ok);
    assert(vfx::project_velocity(velocity_b,projection)==core::ErrorCode::Ok);
    const double divergence_after=vfx::divergence_l2(velocity_a,projection);
    assert(divergence_after<divergence_before*0.25);
    assert(core::Sha256::hash_floats(velocity_a.u)==core::Sha256::hash_floats(velocity_b.u));
    assert(core::Sha256::hash_floats(velocity_a.v)==core::Sha256::hash_floats(velocity_b.v));
    assert(core::Sha256::hash_floats(velocity_a.w)==core::Sha256::hash_floats(velocity_b.w));
    assert(velocity_a.valid());
    auto invalid_projection=projection;
    invalid_projection.cell_x=0.0F;
    assert(vfx::project_velocity(velocity_a,invalid_projection)==core::ErrorCode::InvalidParameter);
    invalid_projection=projection;
    invalid_projection.iterations=201U;
    assert(vfx::project_velocity(velocity_a,invalid_projection)==core::ErrorCode::InvalidParameter);
    auto invalid_velocity=velocity_a;
    invalid_velocity.u[0]=std::nanf("");
    assert(vfx::project_velocity(invalid_velocity,projection)==core::ErrorCode::EmptyBuffer);


    vfx::VelocityGrid advect_velocity_a(12U,10U,8U);
    vfx::VelocityGrid advect_velocity_b(12U,10U,8U);
    vfx::SmokeGrid advect_smoke_a(12U,10U,8U,0.0F);
    vfx::SmokeGrid advect_smoke_b(12U,10U,8U,0.0F);
    vfx::SmokeGrid zero_flow_smoke(12U,10U,8U,0.0F);
    vfx::VelocityGrid zero_velocity(12U,10U,8U);
    const auto smoke_source=advect_smoke_a.index(5U,5U,4U);
    advect_smoke_a.density[smoke_source]=0.95F;
    advect_smoke_b.density[smoke_source]=0.95F;
    zero_flow_smoke.density[smoke_source]=0.95F;
    for(std::uint32_t z=0;z<advect_velocity_a.nz;++z) {
        for(std::uint32_t y=0;y<advect_velocity_a.ny;++y) {
            for(std::uint32_t x=0;x<advect_velocity_a.nx;++x) {
                const auto i=advect_velocity_a.index(x,y,z);
                const float ax=tau*static_cast<float>(x)/static_cast<float>(advect_velocity_a.nx);
                const float ay=tau*static_cast<float>(y)/static_cast<float>(advect_velocity_a.ny);
                const float az=tau*static_cast<float>(z)/static_cast<float>(advect_velocity_a.nz);
                advect_velocity_a.u[i]=0.16F+0.06F*std::sin(ay);
                advect_velocity_a.v[i]=0.04F*std::sin(az);
                advect_velocity_a.w[i]=0.03F*std::cos(ax);
                advect_velocity_b.u[i]=advect_velocity_a.u[i];
                advect_velocity_b.v[i]=advect_velocity_a.v[i];
                advect_velocity_b.w[i]=advect_velocity_a.w[i];
            }
        }
    }
    const vfx::SmokeTransportParams field_transport{{0.0F,0.0F,0.0F},0.0F,0.025F,0.01F};
    const auto advect_initial=core::Sha256::hash_floats(advect_smoke_a.density);
    for(int i=0;i<5;++i) {
        assert(vfx::advance_smoke(advect_smoke_a,advect_velocity_a,1.0F/30.0F,field_transport)==core::ErrorCode::Ok);
        assert(vfx::advance_smoke(advect_smoke_b,advect_velocity_b,1.0F/30.0F,field_transport)==core::ErrorCode::Ok);
    }
    assert(core::Sha256::hash_floats(advect_smoke_a.density)==core::Sha256::hash_floats(advect_smoke_b.density));
    assert(core::Sha256::hash_floats(advect_smoke_a.density)!=advect_initial);
    for(int i=0;i<5;++i)
        assert(vfx::advance_smoke(zero_flow_smoke,zero_velocity,1.0F/30.0F,field_transport)==core::ErrorCode::Ok);
    assert(core::Sha256::hash_floats(advect_smoke_a.density)!=core::Sha256::hash_floats(zero_flow_smoke.density));
    for(float density:advect_smoke_a.density)
        assert(std::isfinite(density)&&density>=0.0F&&density<=1.0F);
    vfx::SmokeGrid wrong_dimensions(8U,8U,8U,0.0F);
    assert(vfx::advance_smoke(wrong_dimensions,advect_velocity_a,1.0F/30.0F,field_transport)==core::ErrorCode::DimensionMismatch);
    auto invalid_field_params=field_transport;
    invalid_field_params.diffusion=20.0F;
    assert(vfx::advance_smoke(advect_smoke_a,advect_velocity_a,0.1F,invalid_field_params)==core::ErrorCode::InvalidParameter);


    vfx::CombustionGrid fire_a(8U,8U,8U),fire_b(8U,8U,8U);
    vfx::SmokeGrid fire_smoke_a(8U,8U,8U,0.0F),fire_smoke_b(8U,8U,8U,0.0F);
    vfx::VelocityGrid fire_flow_a(8U,8U,8U),fire_flow_b(8U,8U,8U);
    const auto fire_cell=fire_a.index(4U,3U,4U);
    fire_a.fuel[fire_cell]=0.9F; fire_b.fuel[fire_cell]=0.9F;
    fire_a.temperature[fire_cell]=0.9F; fire_b.temperature[fire_cell]=0.9F;
    const vfx::CombustionParams fire_params{0.55F,0.8F,0.7F,0.5F,0.0F,0.0F,0.35F};
    for(int i=0;i<4;++i) {
        assert(vfx::advance_combustion(fire_a,fire_smoke_a,fire_flow_a,1.0F/30.0F,fire_params)==core::ErrorCode::Ok);
        assert(vfx::advance_combustion(fire_b,fire_smoke_b,fire_flow_b,1.0F/30.0F,fire_params)==core::ErrorCode::Ok);
    }
    assert(core::Sha256::hash_floats(fire_a.fuel)==core::Sha256::hash_floats(fire_b.fuel));
    assert(core::Sha256::hash_floats(fire_a.temperature)==core::Sha256::hash_floats(fire_b.temperature));
    assert(core::Sha256::hash_floats(fire_smoke_a.density)==core::Sha256::hash_floats(fire_smoke_b.density));
    assert(fire_a.fuel[fire_cell]<0.9F);
    assert(fire_a.temperature[fire_cell]>0.9F);
    assert(fire_smoke_a.density[fire_cell]>0.0F);
    assert(fire_flow_a.v[fire_cell]>0.0F);

    vfx::CombustionGrid cold_fire(8U,8U,8U);
    vfx::SmokeGrid cold_smoke(8U,8U,8U,0.0F);
    vfx::VelocityGrid cold_flow(8U,8U,8U);
    cold_fire.fuel[fire_cell]=0.8F; cold_fire.temperature[fire_cell]=0.2F;
    const auto cold_fuel_hash=core::Sha256::hash_floats(cold_fire.fuel);
    const vfx::CombustionParams no_cooling{0.55F,0.8F,0.7F,0.5F,0.0F,0.0F,0.0F};
    assert(vfx::advance_combustion(cold_fire,cold_smoke,cold_flow,1.0F/30.0F,no_cooling)==core::ErrorCode::Ok);
    assert(core::Sha256::hash_floats(cold_fire.fuel)==cold_fuel_hash);
    assert(cold_smoke.density[fire_cell]==0.0F);
    auto invalid_fire_params=fire_params; invalid_fire_params.ignition_temperature=1.0F;
    assert(vfx::advance_combustion(cold_fire,cold_smoke,cold_flow,1.0F/30.0F,invalid_fire_params)==core::ErrorCode::InvalidParameter);
    vfx::CombustionGrid mismatched_fire(4U,4U,4U);
    assert(vfx::advance_combustion(mismatched_fire,cold_smoke,cold_flow,1.0F/30.0F,no_cooling)==core::ErrorCode::DimensionMismatch);
    for(float value:fire_a.temperature) assert(std::isfinite(value)&&value>=0.0F&&value<=1.0F);
    for(float value:fire_a.fuel) assert(std::isfinite(value)&&value>=0.0F&&value<=1.0F);
    for(float value:fire_smoke_a.density) assert(std::isfinite(value)&&value>=0.0F&&value<=1.0F);


    auto fire_aov=vfx::render(scene,fire_smoke_a,fire_a);
    auto fire_aov_repeat=vfx::render(scene,fire_smoke_b,fire_b);
    assert(fire_aov.ok()&&fire_aov_repeat.ok());
    assert(fire_aov.value.fire_emission.size()==static_cast<std::size_t>(scene.width)*scene.height);
    assert(fire_aov.value.heat_distortion.size()==static_cast<std::size_t>(scene.width)*scene.height);
    assert(core::Sha256::hash_floats(fire_aov.value.beauty.empty()?std::vector<float>{}:std::vector<float>{fire_aov.value.beauty[0].x,fire_aov.value.beauty[0].y,fire_aov.value.beauty[0].z})==
           core::Sha256::hash_floats(fire_aov_repeat.value.beauty.empty()?std::vector<float>{}:std::vector<float>{fire_aov_repeat.value.beauty[0].x,fire_aov_repeat.value.beauty[0].y,fire_aov_repeat.value.beauty[0].z}));
    bool fire_visible=false, heat_visible=false;
    for(std::size_t i=0;i<fire_aov.value.fire_emission.size();++i) {
        const auto& emission=fire_aov.value.fire_emission[i];
        assert(std::isfinite(emission.x)&&std::isfinite(emission.y)&&std::isfinite(emission.z));
        assert(std::isfinite(fire_aov.value.heat_distortion[i]));
        fire_visible=fire_visible||emission.x>0.0F;
        heat_visible=heat_visible||fire_aov.value.heat_distortion[i]>0.0F;
    }
    assert(fire_visible&&heat_visible);
    auto fire_frame=vfx::composite(fire_aov.value,{1.0F,0.18F,0.0F,99U,2.0F});
    auto fire_frame_repeat=vfx::composite(fire_aov_repeat.value,{1.0F,0.18F,0.0F,99U,2.0F});
    assert(fire_frame.ok()&&fire_frame_repeat.ok());
    assert(core::Sha256::hash_floats(fire_frame.value.data)==core::Sha256::hash_floats(fire_frame_repeat.value.data));
    assert(!vfx::composite(fire_aov.value,{1.0F,0.18F,0.0F,99U,11.0F}).ok());
    vfx::CombustionGrid wrong_fire_grid(4U,4U,4U);
    assert(vfx::render(scene,fire_smoke_a,wrong_fire_grid).error==core::ErrorCode::DimensionMismatch);

    std::cout<<"deterministic vfx preview tests passed: "<<h1<<'\n';
    return 0;
}
