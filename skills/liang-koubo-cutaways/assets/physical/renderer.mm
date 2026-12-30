#include <memory>
#include "stage.hpp"
#include "play.hpp"
static bool inspectOnly;
static bool missed=false;
static float heightAt(V a,V b,V c){
 V d=b-a,e=c-a;
 return fabsf(d.x*e.y-d.y*e.x)/std::max(.0001f,hypotf(d.x,d.y));
}
struct Visibility {
 Lens cam;
 std::vector<float> depth;
 explicit Visibility(int w,int h,float dy):cam(w,h,dy){}
 // 在手机尺寸上按实际墨迹、同一视角和深度测试，空白边框不计入被挡字面。
 bool obscured(const Vert* v,int id){
  if(depth.empty()){
   depth.resize(cam.w*cam.h);
   for(size_t i=0;i<verts.size();i+=3){
    if(verts[i].mat==GROUND||verts[i].mat==GROUND2)continue;
    Triangle t;
    if(!t.build(cam,&verts[i]))continue;
    for(int j=t.y0;j<=t.y1;j++)for(int x=t.x0;x<=t.x1;x++){
     V q=t.bary(x,j);
     if(simd_reduce_min(q)<-1.e-6f)continue;
     float& z=depth[j*cam.w+x];
     z=fmaxf(z,simd_reduce_add(t.weights(q)));
    }
   }
  }
  int total=0,hidden=0;
  for(int i:{0,3}){
   Triangle t;
   if(!t.build(cam,v+i))continue;
   for(int j=t.y0;j<=t.y1;j++)for(int x=t.x0;x<=t.x1;x++){
    V q=t.bary(x,j);
    if(simd_reduce_min(q)<-1.e-6f)continue;
    V p=t.weights(q);
    float z=simd_reduce_add(p),u=0,y=0;
    for(int k=0;k<3;k++){u+=p[k]*t.v[k].u;y+=p[k]*t.v[k].v;}
    if(!fonts.at(id).measureOnly&&ink.at(id).get(u/z,y/z)<.25f)continue;
    total++;
    hidden+=depth[j*cam.w+x]>z*1.00001f;
   }
  }
  return !total||hidden>total*.03f;
 }
};
// 以可见字形框测量，去掉屏幕倾斜造成的虚高，取透视近远两端中较低者。
void measure(){
 // 横屏全屏看时短边是高度。双视图分别占总预览宽度的一半。
 int phone=lroundf(360.f*W/std::min(W*views,H));
 Visibility view(phone,lroundf(float(phone)*H/W),lift);
 Lens cam(W,H,lift);
 float bottom=0;
 // 只量实物三角形，含底座，不含地板和投影。并排镜头还要检查各自的分界线。
 static float left,top,right,edge;
 if(!state){left=top=edge=1.e6f;right=-1.e6f;}
 // 进场的长边和近景可能横跨整个画幅。只查顶点会漏掉边与左右边界的交点。
 for(size_t i=0;i<verts.size();i+=3){
  if(verts[i].mat==GROUND||verts[i].mat==GROUND2)continue;
  V p[3]={cam.project(verts[i]),cam.project(verts[i+1]),cam.project(verts[i+2])};
  if(std::min({p[0].z,p[1].z,p[2].z})<=0){edge=-1;continue;}
  for(auto a:p){
   float x=a.x/W;
   left=fminf(left,(state+x)/views);
   right=fmaxf(right,(state+x)/views);
   edge=fminf(edge,fminf(x,1-x));
   if(a.y>H)edge=fminf(edge,1-a.y/H);
   top=fminf(top,a.y/H);
  }
  if(std::min({p[0].y,p[1].y,p[2].y})>=H)continue;
  for(int j=0;j<3;j++){
   V a=p[j],b=p[(j+1)%3];
   if(0<=a.x&&a.x<=W)bottom=fmaxf(bottom,a.y);
   else{
    float x=a.x<0?0:W;
    if((a.x-x)*(b.x-x)<=0)bottom=fmaxf(bottom,blend(a.y,b.y,(x-a.x)/(b.x-a.x)));
   }
  }
 }
 bottom/=H;
 bool band=bottom>bandTop;
 static float lowest;
 static std::string row;
 if(!state){lowest=0;row.clear();}
 lowest=fmaxf(bottom,lowest);
 size_t written=0;
 for(size_t i=0;i<marks.size();i+=6){
  int id=(int)marks[i].attr-1;
  const auto& g=fonts.at(id);
  V a=cam.project(marks[i]),b=cam.project(marks[i+1]),c=cam.project(marks[i+2]),d=cam.project(marks[i+5]);
  float px=std::min({heightAt(a,b,c),heightAt(b,a,d),heightAt(c,d,a),heightAt(d,c,b)})*phone/W;
  if(classic)px*=212.f/224;
  float low=std::min({a.y,b.y,c.y,d.y})/H, high=std::max({a.y,b.y,c.y,d.y})/H;
  bool clip=std::min({a.x,b.x,c.x,d.x})<0||std::max({a.x,b.x,c.x,d.x})>W||low<0||high>1||
             std::min({a.z,b.z,c.z,d.z})<=0;
  const char* why=clip?"crop":(low<bandBottom&&high>bandTop)?"band":px<minimum?"small":"ok";
  if(!classic&&why[0]=='o'&&view.obscured(&marks[i],id))why="hidden";
  bool show=classic||why[0]=='o'||(!g.required&&why[0]=='h');
  char field[144];
  snprintf(field,sizeof field,"\t%d,%.4f,%.5f,%.5f,%s,%d,%d",id,px,low,high,why,show,state);
  row+=field;
  if(!show&&g.required)missed=true;
  if(show&&!g.measureOnly){if(i!=written)std::copy_n(&marks[i],6,&marks[written]);written+=6;}
 }
 if(state==views-1){
  fprintf(metricsFile,"%d\t%.6f\t%d",tick,lowest,lowest>bandTop);
  fprintf(metricsFile,"\tbox:%.6f,%.6f,%.6f,%.6f",left,top,right,edge);
  fprintf(metricsFile,"%s\n",row.c_str());
 }
 marks.resize(written);
 if(!classic&&band)missed=true;
}
void drawFrame(int frame){
 tick=frame; verts.clear();shades.clear();marks.clear();turn(0);follow=V{};zoom=1;
 float t=seconds();
 build(t);furnish(t);aim(t);
 require(!verts.empty()&&(verts.front().mat==GROUND||verts.front().mat==GROUND2),"第一件须为场景地面");
 uni.params.w=W;
 measure();
}
#include "metal.hpp"
int run(NSString* source,FILE* log){
 metricsFile=log;
 NSData* data=[NSData dataWithContentsOfFile:source];
 require(data,"读不到渲染参数");
 settings=[NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
 require(settings,"渲染参数格式无效");
 W=[settings[@"size"][0] intValue];H=[settings[@"size"][1] intValue];
 fps=[settings[@"fps"] doubleValue];
 minimum=[settings[@"minimum"] floatValue];
 bandTop=[settings[@"zone"][0] floatValue];bandBottom=[settings[@"zone"][1] floatValue];
 classic=[settings[@"original"] boolValue];
 inspectOnly=[settings[@"check"] boolValue];
 for(NSString* key in settings[@"palette"])Light::swatch[key.intValue]=[settings[@"palette"][key] unsignedIntValue];
 setShot(settings[@"shot"]);
 views=shot[@"compare"]?2:1;
 W/=views;
 int count=[shot[@"length"] intValue];
 loadGlyphs(); loadMedia();
 verts.reserve(440000);shades.reserve(12000);marks.reserve(6000);
 if(inspectOnly){
  for(int f=0;f<count;f++){@autoreleasepool{for(state=0;state<views;state++)drawFrame(f);}}
  return 0;
 }
 NSArray* pick=settings[@"pick"];
 if([settings[@"metal"] boolValue])return renderMetal(W,H,count);
 std::vector<std::unique_ptr<Raster>> renders;
 for(int i=0;i<views;i++)renders.emplace_back(std::make_unique<Raster>(W,H,[settings[@"samples"] intValue],i,views));
 for(int f=0;f<count;f++){@autoreleasepool{
  tick=f;
  updateMedia();
  if(pick.count&&![pick containsObject:@(f)])continue;
  for(state=0;state<views;state++){drawFrame(f);renders[state]->render(lift);}
  if(views==1){
   auto& pixels=renders[0]->pixels;
   require(fwrite(pixels.data(),1,pixels.size(),stdout)==pixels.size(),"写帧失败");
   continue;
  }
  // 两侧各有光心，同机位、同尺度，地面与光照仍贯穿整幅。
  for(int row=0;row<H;row++)for(auto& side:renders)
   require(fwrite(&side->pixels[row*4*W],4,W,stdout)==size_t(W),"写帧失败");
 }}
 for(auto& input:sources)if(input.stream)fclose(input.stream);
 return 0;
}
int main(int argc,char**argv){@autoreleasepool{
 if(argc!=3)return 2;
 FILE* log=fopen(argv[2],"wx");
 if(!log){perror("检查记录");return 2;}
 int code=0;
 try{
   code=run([NSString stringWithUTF8String:argv[1]],log);
 }catch(const std::exception& e){fprintf(stderr,"%s\n",e.what());code=2;}
 if(fclose(log))return 2;
 if(!code&&missed){fprintf(stderr,"主体进入字幕带或必读字不合格，按帧表调整后再出片\n");return 1;}
 return code;
}}
