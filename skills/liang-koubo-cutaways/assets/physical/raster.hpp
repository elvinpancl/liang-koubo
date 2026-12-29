#pragma once
#include <dispatch/dispatch.h>
#include <cstdint>
#include "lighting.hpp"

// 有序的透视三角形栅格化。各条带独立，先解深度再着色，透明阴影和墨层最后绘制。
struct Texture {
 int w=0,h=0,channels=1;
 std::vector<uint8_t> bytes;
 float get(float u,float v,int k=0)const{
   float x=sat(u)*(w-1),y=sat(v)*(h-1);
   int i=std::min(w-2,(int)x),j=std::min(h-2,(int)y);
   auto p=&bytes[(j*w+i)*channels+k];const int a=channels,b=w*channels;
   return blend(blend(p[0],p[a],x-i),blend(p[b],p[b+a],x-i),y-j)/255.f;
 }
};
static std::vector<Texture> ink;
static std::vector<const Texture*> footage;
inline void storeGlyph(int i,int w,int h,const unsigned char *data){
 if(i>=int(ink.size()))ink.resize(i+1);
 ink[i]={w,h,1,std::vector<uint8_t>(data,data+w*h)};
}
struct Lens {
 int w,h;
 float lift;
 V eye,front,right,up;
 float focal;
 Lens(int width,int height,float dy):w(width),h(height),lift(dy),
   eye(uni.eye.xyz),front(uni.forward.xyz),right(uni.right.xyz),up(uni.up.xyz),
   focal(.5f*w*uni.params.x){}
 V project(const Vert& p)const{
   if(p.attr>=100 && p.attr<200)return V{w*(.5f+.5f*p.x),h*(.5f-lift-.5f*p.y),5};
   V d=V{p.x,p.y,p.z}-eye;
   float z=simd_dot(front,d);
   if(z<=.35f)return V{0,0,-1};
   return V{.5f*w+simd_dot(right,d)*focal/z,(.5f-lift)*h-simd_dot(up,d)*focal/z,1.f/z};
 }
};
struct Triangle {
 const Vert* v;
 int x0,y0,x1,y1;
 float x,y,ux,uy,vx,vy,z0,z1,z2;
 bool build(const Lens &cam,const Vert* src){
  v=src;
  V a=cam.project(v[0]),b=cam.project(v[1]),c=cam.project(v[2]);
  if(a.z<0||b.z<0||c.z<0)return false;
  x0=std::max(0,(int)ceilf(std::min({a.x,b.x,c.x})-.5f));
  x1=std::min(cam.w-1,(int)floorf(std::max({a.x,b.x,c.x})-.5f));
  y0=std::max(0,(int)ceilf(std::min({a.y,b.y,c.y})-.5f));
  y1=std::min(cam.h-1,(int)floorf(std::max({a.y,b.y,c.y})-.5f));
  if(x1<x0||y1<y0)return false;
  const float det=(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
  if(fabsf(det)<.00001f)return false;
  ux=(c.y-a.y)/det;uy=(a.x-c.x)/det;
  vx=(a.y-b.y)/det;vy=(b.x-a.x)/det;
  x=a.x-.5f;y=a.y-.5f;
  z0=a.z;z1=b.z;z2=c.z;
  return true;
 }
 inline V bary(int i,int j)const{
   float u=(i-x)*ux+(j-y)*uy, v=(i-x)*vx+(j-y)*vy;
   return V{1.f-u-v,u,v};
 }
 inline V weights(V b)const{return b*V{z0,z1,z2};}
 V face(V b,V eye,float noise)const{
   if(v->attr>=200){
    float u=0,t=0;
    for(int i=0;i<3;i++){u+=v[i].u*b[i];t+=v[i].v*b[i];}
    const Texture& tx=*footage.at(int(v->attr)-200);
    return V{tx.get(u,t),tx.get(u,t,1),tx.get(u,t,2)};
   }
   V p{},n{};
   for(int i=0;i<3;i++){
    p+=V{v[i].x,v[i].y,v[i].z}*b[i];
    n+=V{v[i].nx,v[i].ny,v[i].nz}*b[i];
   }
   return Light::surface(v[0].mat,p,n,eye,noise);
 }
 void film(V b,V &base)const{
   float u=0,t=0;
   for(int i=0;i<3;i++){u+=v[i].u*b[i];t+=v[i].v*b[i];}
   if(v->attr<0){
    float x=fmaxf(0.f,fabsf(u)-v->nx)/fmaxf(.001f,1.f-v->nx);
    float y=fmaxf(0.f,fabsf(t)-v->ny)/fmaxf(.001f,1.f-v->ny);
    base+=(V{.053f,.041f,.038f}-base)*(v->nz*expf(-4*(x*x+y*y)));
    return;
   }
   int id=(int)v->attr;
   float alpha=ink[id-(id>=100?100:1)].get(u,t)*(id>=100?v->z:1.f);
   base+=(Light::paint[(int)v->mat]-base)*alpha;
 }
};
struct Raster {
 static constexpr int strip=32;
 int width,height,ss,W,H,page,pages,material=-1;
 std::vector<V> paper;
 std::vector<float> grain;
 std::vector<unsigned char> pixels;
 std::vector<Triangle> triangles;
 std::vector<std::vector<int>> bins;
 Raster(int w,int h,int samples,int side=0,int total=1):width(w),height(h),ss(samples),W(w*ss),H(h*ss),page(side),pages(total),
    paper(w*h),grain(w*h),pixels(4*w*h),bins((H+strip-1)/strip){
   Light::prepare();
   for(int j=0;j<h;j++)for(int i=0;i<w;i++)grain[j*w+i]=Light::noise(i,j);
 }
 void background(int m){
  if(material==m)return;
  material=m;
  for(int j=0;j<height;j++)for(int i=0;i<width;i++){
   int idx=j*width+i;
   paper[idx]=Light::ground(m,(page*width+i+.5f)/(width*pages),(j+.5f)/height)+grain[idx]*.022f;
  }
 }
 void add(const Lens& cam,const std::vector<Vert>& src){
  for(size_t n=0;n<src.size();n+=3){
   if(src[n].mat==GROUND||src[n].mat==GROUND2)continue;
   Triangle t;
   if(!t.build(cam,src.data()+n))continue;
   int k=int(triangles.size());triangles.push_back(t);
   for(int b=t.y0/strip;b<=t.y1/strip;b++)bins[b].push_back(k);
  }
 }
 void paint(int b,const Lens& cam,int solid){
  int first=b*strip,end=std::min(H,first+strip),size=(end-first)*W;
  thread_local std::vector<int> ix;
  thread_local std::vector<float> depth;
  thread_local std::vector<V> shade;
  ix.assign(size,-1);depth.assign(size,0);shade.resize(size);
  auto& list=bins[b];
  auto cut=std::lower_bound(list.begin(),list.end(),solid);
  auto draw=[&](auto start,auto stop,bool transparent){
   for(auto it=start;it!=stop;++it){
    const Triangle& t=triangles[*it];
    int hi=std::min(end-1,t.y1);
    for(int j=std::max(first,t.y0);j<=hi;j++){
     int row=(j-first)*W;
     for(int i=t.x0;i<=t.x1;i++){
      V w=t.bary(i,j);
      if(simd_reduce_min(w)<-0.0000005f)continue;
      w=t.weights(w);
      float z=simd_reduce_add(w);
      int idx=row+i;
      if(z<depth[idx])continue;
      if(transparent)t.film(w/z,shade[idx]);
      else{depth[idx]=z;ix[idx]=*it;}
     }
    }
   }
  };
  draw(list.begin(),cut,false);
  for(int j=first;j<end;j++)for(int i=0;i<W;i++){
   int idx=(j-first)*W+i,d=j/ss*width+i/ss;
   if(ix[idx]<0){shade[idx]=paper[d];continue;}
   const Triangle &t=triangles[ix[idx]];
   shade[idx]=t.face(t.weights(t.bary(i,j))/depth[idx],cam.eye,grain[d]);
  }
  draw(cut,list.end(),true);
  for(int j=first;j<end;j+=ss)for(int i=0;i<W;i+=ss){
   V col{};
   for(int y=0;y<ss;y++)for(int x=0;x<ss;x++)col+=simd_clamp(shade[(j+y-first)*W+i+x],V{},V{1,1,1});
   col=col*(255.f/(ss*ss))+.5f;
   unsigned char* out=&pixels[4*(j/ss*width+i/ss)];
   out[0]=col.x;out[1]=col.y;out[2]=col.z;out[3]=255;
  }
 }
 void render(float lift=0){
   Lens cam(W,H,lift);
   background(verts.empty()?GROUND:int(verts.front().mat));
   triangles.clear();for(auto& v:bins)v.clear();
   add(cam,verts); int solid=triangles.size();add(cam,shades);add(cam,marks);
   const Lens* lens=&cam;
   dispatch_apply(bins.size(),DISPATCH_APPLY_AUTO,^(size_t b){paint((int)b,*lens,solid);});
 }
};
