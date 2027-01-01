#include "native/core/provenance.hpp"
#include "native/core/sha256.hpp"
#include "native/vfx/composite.hpp"
#include "native/vfx/render.hpp"
#include "native/vfx/volumetrics.hpp"
#include "native/vfx/particle_volume.hpp"
#include "native/vfx/velocity_field.hpp"
#include "native/vfx/combustion.hpp"
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

int main(int argc,char** argv) {
    using namespace filmtool::native;
    if(argc>2) { std::cerr<<"usage: filmtool_vfx_cli [output.ppm]\n"; return 2; }
    vfx::Scene scene{};
    vfx::ParticleSoA particles;
    if(!particles.initialize(12000U,scene.seed)) { std::cerr<<"particle initialization failed\n"; return 1; }
    vfx::SmokeGrid smoke(32U,24U,24U,0.0F);
    if(smoke.density.empty()) { std::cerr<<"smoke grid allocation failed\n"; return 1; }
    for(std::uint32_t z=0;z<smoke.nz;++z) for(std::uint32_t y=0;y<smoke.ny;++y) for(std::uint32_t x=0;x<smoke.nx;++x) {
        const float dx=(static_cast<float>(x)-15.5F)/12.0F, dy=(static_cast<float>(y)-11.5F)/9.0F;
        smoke.density[smoke.index(x,y,z)]=std::max(0.0F,1.0F-(dx*dx+dy*dy))*0.55F;
    }
    vfx::CombustionGrid combustion(smoke.nx,smoke.ny,smoke.nz);
    if(!combustion.valid()) { std::cerr<<"combustion grid allocation failed\n"; return 1; }
    for(std::uint32_t z=0;z<combustion.nz;++z) for(std::uint32_t y=0;y<combustion.ny;++y) for(std::uint32_t x=0;x<combustion.nx;++x) {
        const auto index=combustion.index(x,y,z);
        const float dx=(static_cast<float>(x)-15.5F)/8.0F, dz=(static_cast<float>(z)-11.5F)/8.0F;
        combustion.fuel[index]=(y<7U && dx*dx+dz*dz<1.0F)?0.72F:0.0F;
        combustion.temperature[index]=(y<3U && dx*dx+dz*dz<0.12F)?0.92F:0.06F;
    }
    vfx::VelocityGrid flow(smoke.nx,smoke.ny,smoke.nz);
    if(!flow.valid()) { std::cerr<<"velocity grid allocation failed\n"; return 1; }
    for(std::uint32_t z=0;z<flow.nz;++z) for(std::uint32_t y=0;y<flow.ny;++y) for(std::uint32_t x=0;x<flow.nx;++x) {
        const auto index=flow.index(x,y,z);
        const float px=static_cast<float>(x)/static_cast<float>(flow.nx);
        const float py=static_cast<float>(y)/static_cast<float>(flow.ny);
        const float pz=static_cast<float>(z)/static_cast<float>(flow.nz);
        flow.u[index]=0.12F+0.18F*std::sin(6.28318530718F*py);
        flow.v[index]=0.16F*std::sin(6.28318530718F*pz);
        flow.w[index]=0.03F+0.12F*std::cos(6.28318530718F*px);
    }
    const vfx::ProjectionParams projection{1.0F,1.0F,1.0F,64U};
    constexpr int ticks=12;
    for(int i=0;i<ticks;++i) {
        if(vfx::step(particles,smoke,1.0F/24.0F)!=core::ErrorCode::Ok) {
            std::cerr<<"simulation failed at tick "<<i<<'\n'; return 1;
        }
        const vfx::ParticleVolumeParams injection{{-8.0F,0.0F,-8.0F},{8.0F,12.0F,8.0F},0.00008F,0.0F};
        if(vfx::inject_particles(particles,smoke,injection)!=core::ErrorCode::Ok) {
            std::cerr<<"particle-to-volume injection failed at tick "<<i<<'\n'; return 1;
        }
        if(vfx::project_velocity(flow,projection)!=core::ErrorCode::Ok) {
            std::cerr<<"velocity pressure projection failed at tick "<<i<<'\n'; return 1;
        }
        const vfx::CombustionParams combustion_params{0.55F,0.8F,0.7F,0.5F,0.18F,0.015F,0.35F};
        if(vfx::advance_combustion(combustion,smoke,flow,1.0F/24.0F,combustion_params)!=core::ErrorCode::Ok) {
            std::cerr<<"combustion transport failed at tick "<<i<<'\n'; return 1;
        }
        const vfx::SmokeTransportParams transport{
            {0.0F,0.0F,0.0F},0.0F,0.08F,0.10F};
        if(vfx::advance_smoke(smoke,flow,1.0F/24.0F,transport)!=core::ErrorCode::Ok) {
            std::cerr<<"volumetric transport failed at tick "<<i<<'\n'; return 1;
        }
    }
    auto aov=vfx::render(scene,smoke,combustion);
    if(!aov.ok()) { std::cerr<<aov.message<<'\n'; return 1; }
    auto frame=vfx::composite(aov.value,{1.0F,0.18F,0.008F,scene.seed});
    if(!frame.ok()) { std::cerr<<frame.message<<'\n'; return 1; }
    const std::string path=argc==2?argv[1]:"filmtool-vfx-preview.ppm";
    std::ofstream image(path,std::ios::binary);
    if(!image) { std::cerr<<"cannot open output image: "<<path<<'\n'; return 1; }
    image<<"P6\n"<<frame.value.width<<' '<<frame.value.height<<"\n255\n";
    std::vector<unsigned char> row(static_cast<std::size_t>(frame.value.width)*3U);
    for(std::uint32_t y=0;y<frame.value.height;++y) {
        for(std::uint32_t x=0;x<frame.value.width;++x) for(std::uint32_t c=0;c<3U;++c) {
            const float v=frame.value.at(x,y,c);
            row[static_cast<std::size_t>(x)*3U+c]=static_cast<unsigned char>(std::clamp(v,0.0F,1.0F)*255.0F+0.5F);
        }
        image.write(reinterpret_cast<const char*>(row.data()),static_cast<std::streamsize>(row.size()));
    }
    image.flush();
    if(!image.good()) { std::cerr<<"failed writing image output\n"; return 1; }
    const std::string digest=core::Sha256::hash_floats(frame.value.data);
    core::ProvenanceManifest manifest{"deterministic_vfx_preview",core::Sha256::hash_string("builtin_scene_v1"),core::Sha256::hash_string("procedural_vfx_preview_v1"),"{\"seed\":20270101,\"ticks\":12,\"dt\":0.0416666666667,\"smoke_transport\":true,\"combustion\":true,\"fire_emission_aov\":true,\"heat_distortion\":true}",digest};
    if(!core::append_audit_log("filmtool-vfx-audit.jsonl",manifest)) { std::cerr<<"failed to append provenance ledger\n"; return 1; }
    std::cout<<"image="<<path<<"\noutput_sha256="<<digest<<"\n";
    return 0;
}
