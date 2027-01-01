#pragma once
#include "native/core/frame_buffer.hpp"
#include "native/vfx/math.hpp"
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

namespace filmtool::native::vfx {
struct ParticleSoA {
    std::vector<float> px,py,pz,vx,vy,vz,age,lifetime;
    [[nodiscard]] std::size_t size() const noexcept { return px.size(); }
    [[nodiscard]] bool consistent() const noexcept {
        const auto n=px.size();
        return py.size()==n&&pz.size()==n&&vx.size()==n&&vy.size()==n&&vz.size()==n&&age.size()==n&&lifetime.size()==n;
    }
    [[nodiscard]] bool initialize(std::size_t count,std::uint64_t seed) {
        if(count==0U||count>10000000U) return false;
        px.resize(count);py.resize(count);pz.resize(count);vx.resize(count);vy.resize(count);vz.resize(count);age.assign(count,0.0F);lifetime.resize(count);
        SplitMix64 rng(seed);
        constexpr float tau=6.28318530718F;
        for(std::size_t i=0;i<count;++i) {
            const float a=rng.unit()*tau, r=0.5F+rng.unit()*4.5F;
            px[i]=std::cos(a)*r; py[i]=1.0F+rng.unit()*6.0F; pz[i]=std::sin(a)*r;
            vx[i]=-std::sin(a)*2.5F+(rng.unit()-0.5F); vy[i]=0.5F+(rng.unit()-0.5F)*0.8F;
            vz[i]=std::cos(a)*2.5F+(rng.unit()-0.5F); lifetime[i]=2.0F+rng.unit()*4.0F;
        }
        return consistent();
    }
    [[nodiscard]] bool finite_state() const noexcept {
        if(!consistent()) return false;
        for(std::size_t i=0;i<size();++i) {
            if(!std::isfinite(px[i])||!std::isfinite(py[i])||!std::isfinite(pz[i])||
               !std::isfinite(vx[i])||!std::isfinite(vy[i])||!std::isfinite(vz[i])||
               !std::isfinite(age[i])||!std::isfinite(lifetime[i])||age[i]<0.0F||lifetime[i]<=0.0F) return false;
        }
        return true;
    }
};
struct SmokeGrid {
    std::uint32_t nx{0U},ny{0U},nz{0U};
    std::vector<float> density, scratch;
    SmokeGrid()=default;
    SmokeGrid(std::uint32_t x,std::uint32_t y,std::uint32_t z,float fill) : nx(x),ny(y),nz(z) {
        if(x==0U||y==0U||z==0U||!std::isfinite(fill)||fill<0.0F||fill>1.0F) { nx=ny=nz=0U; return; }
        const auto xy=static_cast<std::uint64_t>(x)*y;
        if(xy>16000000ULL||static_cast<std::uint64_t>(z)>16000000ULL/xy) { nx=ny=nz=0U; return; }
        const auto n=static_cast<std::size_t>(xy*z);
        density.assign(n,fill); scratch.resize(n);
    }
    [[nodiscard]] std::size_t index(std::uint32_t x,std::uint32_t y,std::uint32_t z) const noexcept {
        return (static_cast<std::size_t>(z)*ny+y)*nx+x;
    }
    [[nodiscard]] bool valid() const noexcept {
        if(nx==0U||ny==0U||nz==0U||density.empty()||scratch.size()!=density.size()) return false;
        const auto xy=static_cast<std::uint64_t>(nx)*ny;
        if(xy>16000000ULL||static_cast<std::uint64_t>(nz)>16000000ULL/xy||
           density.size()!=static_cast<std::size_t>(xy*nz)) return false;
        for(float value:density) if(!std::isfinite(value)||value<0.0F||value>1.0F) return false;
        return true;
    }
    [[nodiscard]] float sample(int x,int y,int z) const noexcept {
        if(density.empty()||nx==0U||ny==0U||nz==0U) return 0.0F;
        const auto cx=static_cast<std::uint32_t>(std::clamp(x,0,static_cast<int>(nx)-1));
        const auto cy=static_cast<std::uint32_t>(std::clamp(y,0,static_cast<int>(ny)-1));
        const auto cz=static_cast<std::uint32_t>(std::clamp(z,0,static_cast<int>(nz)-1));
        return density[index(cx,cy,cz)];
    }
};
[[nodiscard]] inline core::ErrorCode step(ParticleSoA& p,SmokeGrid& g,float dt,float gravity=-9.81F) noexcept {
    if(!p.finite_state()||!g.valid()) return core::ErrorCode::EmptyBuffer;
    if(!std::isfinite(dt)||dt<=0.0F||dt>0.1F||!std::isfinite(gravity)) return core::ErrorCode::InvalidParameter;
    for(std::size_t i=0;i<p.size();++i) {
        p.age[i]+=dt;
        if(p.age[i]>=p.lifetime[i]) { p.age[i]=0.0F; p.py[i]=4.0F; p.vy[i]=1.5F; }
        const float sx=-p.pz[i]*0.18F, sz=p.px[i]*0.18F;
        p.vx[i]=p.vx[i]*0.985F+sx*0.015F; p.vy[i]+=gravity*dt; p.vz[i]=p.vz[i]*0.985F+sz*0.015F;
        p.px[i]+=p.vx[i]*dt; p.py[i]+=p.vy[i]*dt; p.pz[i]+=p.vz[i]*dt;
        if(p.py[i]<0.0F) { p.py[i]=0.0F; p.vy[i]=std::fabs(p.vy[i])*0.32F; }
    }
    for(std::uint32_t z=0;z<g.nz;++z) for(std::uint32_t y=0;y<g.ny;++y) for(std::uint32_t x=0;x<g.nx;++x) {
        const float c=g.sample(static_cast<int>(x),static_cast<int>(y),static_cast<int>(z));
        const float n=g.sample(static_cast<int>(x)-1,static_cast<int>(y),static_cast<int>(z))+
          g.sample(static_cast<int>(x)+1,static_cast<int>(y),static_cast<int>(z))+
          g.sample(static_cast<int>(x),static_cast<int>(y)-1,static_cast<int>(z))+
          g.sample(static_cast<int>(x),static_cast<int>(y)+1,static_cast<int>(z));
        g.scratch[g.index(x,y,z)]=std::clamp((c*0.6F+n*0.1F)*0.99F,0.0F,1.0F);
    }
    g.density.swap(g.scratch);
    return core::ErrorCode::Ok;
}
} // namespace filmtool::native::vfx
