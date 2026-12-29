#pragma once
#include "geometry.hpp"
#include "objects.hpp"
#include "raster.hpp"
#include <map>

static NSDictionary *settings,*shot;
static int tick,W,H;
static double fps;
static float lift,bandTop,bandBottom,minimum;
static V follow{};
static float zoom=1;
static FILE* metricsFile;
static int state=0, views=1;
static std::vector<std::pair<int,int>> events;
static std::vector<std::pair<int,float>> knots;
struct View {float t; V target; float pan,tilt,dist,wide;};
static std::vector<View> path;
#include "type.hpp"

inline float cue(int index){
 auto [a,b]=events.at(index);
 return a==b?float(tick>=b):smooth(a,b,tick);
}
inline float phase(int index){
 auto [a,b]=events.at(index);
 return a==b?float(tick>=b):sat(float(tick-a)/(b-a));
}
inline float seconds(){
 if(classic)return tick/60.f;
 if(knots.empty())return float(tick/fps);
 auto a=knots.front();
 for(auto b:knots){
  if(tick<b.first)return blend(a.second,b.second,float(tick-a.first)/(b.first-a.first));
  a=b;
 }
 return a.second;
}
V vec(NSArray* a){return V{[a[0] floatValue],[a[1] floatValue],[a[2] floatValue]};}
void setShot(NSDictionary* item){
 shot=item;lift=[shot[@"lift"] floatValue];
 path.clear();events.clear();knots.clear();
 for(NSDictionary* c in shot[@"cues"])events.emplace_back([c[@"show"] intValue],[c[@"done"] intValue]);
 for(NSArray* a in shot[@"knots"])knots.emplace_back([a[0] intValue],[a[1] floatValue]);
 for(NSArray* k in shot[@"camera"]){
  path.push_back({[k[0] floatValue],vec(k[1]),[k[2] floatValue],[k[3] floatValue],[k[4] floatValue],[k[5] floatValue]});
 }
}
void aim(float t){
 if(classic)return;
 require(!path.empty(),"需指定机位");
 View a=path.front(),b=path.back();
 for(auto c:path){if(c.t>t){b=c;break;}a=c;}
 float u=b.t==a.t?0:smooth(a.t,b.t,t);
 camera(a.target+(b.target-a.target)*u+(views==1?follow:V{}),blend(a.pan,b.pan,u),blend(a.tilt,b.tilt,u),
        blend(a.dist,b.dist,u),blend(a.wide,b.wide,u)/(views==2?1.f:zoom),t);
 uni.params.y=float(W)/H;
}

// 将原物件搬到指定的底面中心。角度按俯仰、绕竖轴、横滚排列。
struct Prop {
 std::string name;
 Pose pose;
 int count=6;
 float trigger=0;
};
void prop(const Prop& p,float t){
 Pose x=p.pose;
 auto draw=[&](V origin,auto f){x.origin=origin;place(x,f);};
 const auto& n=p.name;
 using namespace LedgerOffice;
 if(n=="folder")draw(V{},[]{Archive::folio(0,0,0,0,.971f);});
 else if(n=="ticket")draw(V{},[&]{Archive::ticket(0,.025,0,0,1,t);});
 else if(n=="stamp")draw(V{},[]{Archive::seal(0,0,0,0);});
 else if(n=="laptop")draw(V{0,surface,2.98f},[&]{notebook(0,t,p.trigger,SILVER);});
 else if(n=="monitor")draw(V{0,.38f,-2.72f},[&]{monitor(t,p.trigger);});
 else if(n=="keyboard")draw(V{-.152f,.38f,-1.77f},[]{keyboard();});
 else if(n=="printer")draw(V{2.12f,surface,-3.14f},[&]{printer(t);});
 else if(n=="desk")draw(V{},[]{desk(0,OAK);});
 else if(n=="papers")draw(V{0,surface,0},[&]{stack(0,0,1.15,1.29,p.count,false);});
 else if(n=="mouse")draw(V{},[]{mouse(0,0,0,IVORY);});
 else if(n=="calculator")draw(V{0,surface,0},[]{calculator(0,0);});
 else if(n=="binders")draw(V{-2.18f,surface,-3.31f},[]{folders();});
 else throw std::runtime_error("物件库无此物件 "+n);
}
void furnish(float t,NSArray* items=nil){
 if(!items){
  items=shot[@"props"]?:@[];
  if(views==2)items=[items arrayByAddingObjectsFromArray:shot[@"compare"][state?@"after":@"before"]];
 }
 for(NSDictionary* item in items){
  Prop p; p.name=[item[@"object"] UTF8String];p.pose.pos=vec(item[@"at"]);
  if(item[@"scale"])p.pose.scale=vec(item[@"scale"]);
  if(item[@"angles"]){
   V a=vec(item[@"angles"]);p.pose.pitch=a.x;p.pose.yaw=a.y;p.pose.roll=a.z;
  }
  V origin=p.pose.pos;
  for(NSDictionary* step in item[@"moves"]){
   float u=cue([step[@"cue"] intValue]);
   p.pose.pos+=(vec(step[@"to"])-p.pose.pos)*u;
  }
  if([item[@"track"] boolValue])follow=p.pose.pos-origin;
  p.pose.labels.fill(-1);
  for(NSString* key in item[@"colors"])p.pose.materials.at(key.intValue)=[item[@"colors"][key] intValue];
  for(NSString* key in item[@"labels"])p.pose.labels.at(key.intValue)=[item[@"labels"][key] intValue];
  if(item[@"count"])p.count=[item[@"count"] intValue];
  p.trigger=[item[@"trigger"] floatValue];
  prop(p,t);
 }
}

// 贴图四角随物体参与透视、景深顺序与遮挡。局部坐标从画面左上算起。
struct Source {
 FILE* stream;
 Texture pixels;
 bool movie;
 int first,last;
};
static std::vector<Source> sources;
void loadMedia(){
 for(NSDictionary* m in shot[@"media"]){
  int w=[m[@"w"] intValue],h=[m[@"h"] intValue],fd=[m[@"fd"] intValue];
  FILE* stream=fd<0?nullptr:fdopen(fd,"rb"); require(fd<0||stream,"素材管道无效");
  sources.push_back({stream,{w,h,4,std::vector<uint8_t>(stream?size_t(w)*h*4:0)},[m[@"video"] boolValue]!=NO,
                     [m[@"in"] intValue],[m[@"out"] intValue]});
 }
 for(auto& s:sources)footage.push_back(&s.pixels);
}
void updateMedia(){
 for(auto& s:sources)if(tick>=s.first && tick<s.last && (tick==s.first||s.movie)){
  auto& d=s.pixels.bytes;
  require(fread(d.data(),1,d.size(),s.stream)==d.size(),"素材解码帧不足");
  // 遮掉透明像素下的隐藏颜色，再做双线性采样，透明部分垫黑。
  for(size_t i=0;i<d.size();i+=4)
   if(d[i+3]!=255)for(int j=0;j<3;j++)d[i+j]=(d[i+j]*d[i+3]+127)/255;
 }
}
void surfaceImage(int id,V center,V right,V up,bool track=false,void (*draw)(V,V,V)=nullptr){
 auto& s=sources.at(id);
 if(tick<s.first||tick>=s.last)return;
 float r=float(s.pixels.w)/s.pixels.h;
 float w=simd_length(right), h=simd_length(up);
 float k=std::min(h,w/r);
 right*=r*k/w; up*=k/h;
 flat(verts,center,right,up,WHITE,float(200+id));
 if(draw)draw(center,right,up);
 for(NSDictionary* area in shot[@"media"][id][@"read"]){
  if(tick<[area[@"in"] intValue]||tick>=[area[@"out"] intValue])continue;
  NSArray* r=area[@"box"];
  float x=[r[0] floatValue],y=[r[1] floatValue],w=[r[2] floatValue],h=[r[3] floatValue];
  V p=center+right*(2*x+w-1)+up*(1-2*y-h);
  flat(marks,p,right*w,up*h,WHITE,float(1+[area[@"slot"] intValue]));
 }
 if(!track)return;
 for(NSDictionary* stop in shot[@"targets"]){
  NSArray* uv=stop[@"at"];
  float amount=cue([stop[@"cue"] intValue]);
  V offset=right*(2*[uv[0] floatValue]-1)+up*(1-2*[uv[1] floatValue]);
  follow+=(offset-follow)*amount;
  zoom=blend(zoom,[stop[@"zoom"] floatValue],amount);
 }
}
