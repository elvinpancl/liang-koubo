// 物件、尺寸、运动和两种状态在方案中给出。相机与灯光共用。
// 对照两侧共用一个取景框。取实物在动作端点与落定时的顶点，不用物件数猜总宽。
void fitPair(){
 int savedTick=tick,savedSide=state,settle=[shot[@"settle"] intValue];
 std::vector<int> ticks={0,settle,[shot[@"length"] intValue]-1};
 for(auto [a,b]:events){ticks.push_back(a);ticks.push_back(b);}
 std::sort(ticks.begin(),ticks.end());
 ticks.erase(std::unique(ticks.begin(),ticks.end()),ticks.end());
 std::vector<V> points;
 size_t first=0,last=0;
 for(int f:ticks){
  tick=f;
  if(f==settle)first=points.size();
  for(state=0;state<2;state++){
   furnish(seconds());
   for(auto& v:verts)points.push_back(V{v.x,v.y,v.z});
   verts.clear();shades.clear();marks.clear();turn(0);
  }
  if(f==settle)last=points.size();
 }
 tick=savedTick;state=savedSide;follow=V{};
 require(last>first,"对照落定时没有物件");
 View preset=path.front();
 // 两边保持等比例。先对准共同中心，再调整俯角让较矮的实物占住画高。
 bool wide=W*views>H;
 float best=-1,ratio=float(W)/H;
 for(float angle=preset.tilt;angle<=56;angle+=3){
  View v=preset;v.tilt=angle;
  float l,r,b,t,low,high;
  for(int pass=0;pass<3;pass++){
   camera(v.target,v.pan,v.tilt,v.dist,v.wide,0);
   l=b=low=1.e8f;r=t=high=-1.e8f;
   for(size_t j=0;j<points.size();j++){
    V d=points[j]-uni.eye.xyz;
    float depth=simd_dot(d,uni.forward.xyz);
    require(depth>.35f,"对照物件过于靠近相机，请后移或分镜");
    float x=simd_dot(d,uni.right.xyz)*v.dist/depth;
    float y=simd_dot(d,uni.up.xyz)*v.dist/depth;
    l=fminf(l,x);r=fmaxf(r,x);b=fminf(b,y);t=fmaxf(t,y);
    if(j>=first&&j<last){low=fminf(low,y);high=fmaxf(high,y);}
   }
   if(pass!=2)v.target+=(l+r)*.5f*uni.right.xyz+(low+high)*.5f*uni.up.xyz;
  }
  v.wide=std::max({fmaxf(-l,r)/.409f,(t-b)*ratio/(.94f*bandTop),
                    (high-low)*ratio/(.72f*bandTop)});
  float fill=(high-low)*ratio/(v.wide*bandTop);
  if(fill>best){
   best=fill;path[0]=v;
   float center=wide?.94f*bandTop+b*ratio/v.wide:.55f*bandTop;
   center=std::clamp(center,.02f*bandTop+t*ratio/v.wide,.98f*bandTop+b*ratio/v.wide);
   lift=.5f-center;
  }
  if(!wide||fill>=.645f)break;
 }
}
void build(float t){
 if(shot[@"fitCompare"]){
  static bool fitted=false;
  if(!fitted){fitPair();fitted=true;}
 }
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
}
