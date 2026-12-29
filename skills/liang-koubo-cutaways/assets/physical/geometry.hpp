#pragma once
// clang++ on macOS, offscreen Metal. Coordinates in desk units, y up, z toward viewer.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <CoreText/CoreText.h>
#import <CoreGraphics/CoreGraphics.h>
#import <simd/simd.h>
#include <cmath>
#include <cstdio>
#include <vector>
#include <algorithm>
#include <array>
#include <stdexcept>
#include <string>
using V=simd_float3;
using Q=simd_float4;
float sat(float a){return std::max(0.f,std::min(1.f,a));}
float smooth(float a,float b,float x){float f=sat((x-a)/(b-a));return f*f*(3-2*f);}
float blend(float a,float b,float f){return a+(b-a)*f;}
enum {DARK,GUN,STEEL,SILVER,GOLD,BRASS,PCB,GLASS,WHITE,LED,AMBER,ICE,DIM,OAK,IVORY,TEAL,PAPER,CORAL,MINT,GROUND,GROUND2,INK,STAMP,TOPAZ,GLAZE,TAN,THIN};
struct Vert {float x,y,z,nx,ny,nz,u,v,mat,attr;};
std::vector<Vert> verts,marks,shades;
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
struct Pose {
 const Pose* parent=nullptr;
 V origin{}, pos{}, scale={1,1,1};
 float yaw=0, pitch=0, roll=0;
 std::array<int,27> materials;
 std::array<int,96> labels;
 Pose(){
  for(int i=0;i<27;i++)materials[i]=i;
  for(int i=0;i<96;i++)labels[i]=i;
 }
 V spin(V v)const{
  auto rotate=[](float deg,float& x,float& y){
   float a=deg*float(M_PI)/180,s=sinf(a),c=cosf(a),z=x;
   x=x*c-y*s; y=z*s+y*c;
  };
  float x=v.x,y=v.y,z=v.z;
  if(pitch)rotate(pitch,y,z);
  if(yaw)rotate(yaw,z,x);
  if(roll)rotate(roll,x,y);
  return V{x,y,z};
 }
};
static const Pose* pose=nullptr;
template<class F> void place(const Pose& transform,F draw){
 Pose child=transform;
 child.parent=pose;pose=&child;
 try{draw();}catch(...){pose=child.parent;throw;}
 pose=child.parent;
}
struct Glyph {
 float ratio=1,u=.5f,v=.5f;
 bool required=false, measureOnly=false;
};
static std::vector<Glyph> fonts;
static bool classic=false;
struct Uniform { Q eye,forward,right,up,params; } uni;
void camera(V target,float ang,float elev,float dist,float wide,float t){
 float a=ang*M_PI/180.,b=elev*M_PI/180.;
 V dir={sinf(a)*cosf(b),sinf(b),cosf(a)*cosf(b)},rt={cosf(a),0,-sinf(a)};
 V eye=target+dist*dir,u=simd_cross(dir,rt);
 uni={Q{eye.x,eye.y,eye.z,0},Q{-dir.x,-dir.y,-dir.z,0},Q{rt.x,rt.y,rt.z,0},Q{u.x,u.y,u.z,0},Q{dist*2/wide,9.f/16,t,0}};
}
float rot=0,px0=0,pz0=0;
void turn(float deg,float x=0,float z=0){ rot=deg*M_PI/180.f; px0=x; pz0=z;}
Vert vertex(V p,V n,float u,float v,int mat,float attr=0){
 if(rot){
  float s=sin(rot),c=cos(rot),x=p.x-px0,z=p.z-pz0;
  p.x=px0+c*x+s*z;p.z=pz0-s*x+c*z;
  n=V{c*n.x+s*n.z,n.y,-s*n.x+c*n.z};
 }
 for(auto tr=pose;tr;tr=tr->parent){
  p=tr->pos+tr->spin((p-tr->origin)*tr->scale);
  if(mat>=0){
   n=tr->spin(n/tr->scale);
   mat=tr->materials.at(mat);
  }
 }
 return {p.x,p.y,p.z,n.x,n.y,n.z,u,v,float(mat),attr};
}
void quad(std::vector<Vert>& out,Vert a,Vert b,Vert c,Vert d){out.insert(out.end(),{a,b,c,c,b,d});}
void box(float x,float y,float z,float w,float h,float d,int m,float bevel=0){
 if(w<=0||d<=0||h<=0)return;
 V center={x,y,z}, e={w*.5f,h*.5f,d*.5f};
 float r=std::min({bevel,w*.499f,h*.499f,d*.499f});
 V inner=e-r;
 int last=r>0?3:1;
 for(int k=0;k<3;k++)for(int sign:{-1,1}){
  int a=(k+1)%3,b=(k+2)%3;
  Vert g[4][4];
  for(int j=0;j<=last;j++)for(int i=0;i<=last;i++){
   V p{},n{};p[k]=e[k]*sign;
   p[a]=(i==0?-e[a]:i==last?e[a]:i==1?-inner[a]:inner[a]);
   p[b]=(j==0?-e[b]:j==last?e[b]:j==1?-inner[b]:inner[b]);
   if(r>0){
    V core=simd_clamp(p,-inner,inner);
    n=simd_normalize(p-core);p=core+r*n;
   }else n[k]=sign;
   g[j][i]=vertex(p+center,n,p.x,p.z,m);
   if(i&&j)quad(verts,g[j-1][i-1],g[j-1][i],g[j][i-1],g[j][i]);
  }
 }
}
void line(float ax,float az,float bx,float bz,float y,float w,float h,int m){
 float dx=bx-ax,dz=bz-az,len=hypotf(dx,dz);if(len<.0001f)return;
 float a=rot,x=px0,z=pz0;
 float cx=(ax+bx)*.5,cz=(az+bz)*.5;
 float wx=x+(cx-x)*cos(a)+(cz-z)*sin(a),wz=z-(cx-x)*sin(a)+(cz-z)*cos(a);
 rot=a-atan2f(dz,dx);px0=wx;pz0=wz;
 box(wx,y,wz,len+w*.1,h,w,m);
 rot=a;px0=x;pz0=z;
}
void flat(std::vector<Vert>& out,V c,V right,V up,int m,float attr){
 V n=simd_normalize(simd_cross(right,up));
 quad(out,vertex(c-right+up,n,0,0,m,attr),vertex(c+right+up,n,1,0,m,attr),vertex(c-right-up,n,0,1,m,attr),vertex(c+right-up,n,1,1,m,attr));
}
void lettering(int index,V c,float w,float h,int m,bool top=false){
 for(auto tr=pose;tr&&index>=0;tr=tr->parent)index=tr->labels.at(index);
 if(index<0||w<.001f||h<.001f)return;
 const auto& font=fonts.at(index);
 if(!classic){
  V dx={cosf(rot),0,-sinf(rot)},dy=top?V{-sinf(rot),0,-cosf(rot)}:V{0,1,0};
  for(auto tr=pose;tr;tr=tr->parent){
   dx=tr->spin(dx*tr->scale);dy=tr->spin(dy*tr->scale);
  }
  float ratio=font.ratio*simd_length(dy)/simd_length(dx);
  w=std::min(w,h*ratio);
  h=w/ratio;
 }
 size_t begin=marks.size();
 flat(marks,c,V{w/2,0,0},top?V{0,0,-h/2}:V{0,h/2,0},m,float(index+1));
 if(!classic)for(size_t i=begin;i<marks.size();i++){
  auto& p=marks[i];
  p.u=.5f+(p.u-.5f)*font.u;
  p.v=.5f+(p.v-.5f)*font.v;
 }
}
void mark(int index,float x,float y,float z,float w,float h,int m,bool top=false){
 if(w<.001f||h<.001f)return;
 lettering(index,V{x,y,z},w,h,m,top);
}
void shade(float x,float y,float z,float w,float d,float blur,float opacity){
 if(opacity<.001||w<=0||d<=0)return;
 float ew=w+2*blur,ed=d+2*blur;
 auto f=[&](float a,float b){return vertex(V{x+ew*a*.5f,y+.0008f,z+ed*b*.5f},V{w/ew,d/ed,opacity},a,b,-1,-1);};
 quad(shades,f(-1,-1),f(1,-1),f(-1,1),f(1,1));
}
void overlay(int index,float cy,float w,float h,int m,float alpha=1){
 if(alpha<=0)return;
 flat(marks,V{0,cy,alpha},V{w*.5f,0,0},V{0,h*.5f,0},m,100.f+index);
}
void plane(int m){
 flat(verts,V{0,0,0},V{160,0,0},V{0,0,-160},m,0);
}
