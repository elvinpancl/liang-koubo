#pragma once
static const char* shader=R"msl(
#include <metal_stdlib>
using namespace metal;
struct Vtx {packed_float3 p,n;packed_float2 uv;float mat,a;};
struct Cam { float4 eye,fwd,rt,up,param; };
struct IO{float4 pos [[position]];float3 p,n;float2 uv;float mat,a;};
vertex IO vert(uint id[[vertex_id]],device const Vtx *vs[[buffer(0)]],constant Cam &cam[[buffer(1)]]) {
 Vtx v=vs[id];float3 p=v.p,d=p-cam.eye.xyz;float w=dot(cam.fwd.xyz,d);
 IO o;
 o.pos=float4(dot(cam.rt.xyz,d)*cam.param.x,dot(cam.up.xyz,d)*cam.param.x*cam.param.y,w-.35,w);
 o.pos.y+=cam.up.w*2*w;
 if(v.mat==19.0||v.mat==20.0)o.pos=float4(p.xz/160.,.99999,1.);
 if(v.a>=100)o.pos=float4(p.xy,0,1);
 o.uv=v.uv;o.n=v.n;o.p=p;o.mat=v.mat;o.a=v.a;return o;
}
float hash(float2 p){float3 a=fract(float3(p.xyx)*.1031);a+=dot(a,a.yzx+33.33);return fract((a.x+a.y)*a.z);}
float3 rgb(uint c){return float3((c>>16)&255,(c>>8)&255,c&255)/255.;}
float shine(float d,float w){return exp(-d*d/w);}
fragment float4 pixel(IO o[[stage_in]],constant Cam& c[[buffer(1)]],constant uint *colors[[buffer(2)]],texture2d<float> letters[[texture(0)]]){
 constexpr sampler sm(filter::linear, mip_filter::linear, address::clamp_to_edge, max_anisotropy(4));
 float2 uv=o.uv,screen=o.pos.xy/float2(c.param.w,c.param.w/c.param.y);
 float grain=(hash(floor(o.pos.xy))-.5);
 if(o.a<-.5){
   float2 dist=max(float2(0),abs(uv)-o.n.xy)/max(float2(.001),1.-o.n.xy);
   float sh=exp(-4.0*dot(dist,dist));
   return float4(.053,.041,.038,sh*o.n.z);
 }
 int m=int(round(o.mat));float3 wp=o.p;
 if(m==19||m==20){
  float2 q=screen-.5;
  float3 col;
  float v=dot(q*float2(.95,1.4),q);
  if(m==19){
   col=mix(rgb(0xe3d4bc),rgb(0xfaf4e9),.68-.33*q.x-.4*q.y)-float3(.088,.103,.119)*v;
   col+=.031*cos(4.*(q.x+q.y))-.052*v-.028*smoothstep(-.04,.28,q.x-1.2*q.y);
  }else{
   col=mix(rgb(0x4e6262),rgb(0x273534),smoothstep(.0,.94,screen.y+.12*q.x));
   col+=float3(.16,.105,.05)*exp(-6.*dot(q+float2(.47,.2),q+float2(.47,.2)))-v*.15;
  }
  col+=grain*.022;
  return float4(col,1);
 }
 float3 base=rgb(colors[clamp(m,0,26)]);
 float alpha=1;
 if(o.a>.5){
  bool screenText=o.a>=100;
  int idx=int(round(o.a))-(screenText?100:1);
  float ac=letters.sample(sm,float2(uv.x,(uv.y+float(idx))/32.),bias(-.52f)).x;
  if(ac<=.005)discard_fragment();
  alpha=ac;
  if(screenText)return float4(base,alpha*o.p.z);
 }
 float3 n=normalize(o.n),view=normalize(c.eye.xyz-wp);
 float3 key=normalize(float3(-.56,.81,.42)),fill=normalize(float3(.63,.4,-.56));
 float3 r=reflect(-view,n);
 float ndv=saturate(dot(n,view)),fr=pow(1.-ndv,4.);
 float primary=saturate(dot(n,key)),secondary=saturate(dot(n,fill));
 float3 col=base*(float3(.53,.54,.56)+float3(.45,.43,.39)*primary+float3(.14,.16,.18)*secondary+.086*n.y);
 float strip=shine(r.x+.56-.057*wp.x,.031)*smoothstep(-.45,.75,r.y);
 float strip2=shine(r.x-.72+.04*wp.z,.014)*smoothstep(-.45,.7,r.y);
 float shineTop=pow(saturate(dot(r,key)),23.);
 if(m==2||m==3||m==4||m==5||m==1){
   float a=dot(r,float3(.36,.94,-.07));
   float soft=shine(a-.85,.045)+.45*shine(a-.22,.007);
   col=base*(.59+.17*primary+.21*n.y+.38*soft+.47*strip+.44*strip2+.12*cos(wp.x*2.8+wp.z));
   col+=float3(1,.95,.84)*(.23*shineTop+.45*fr+.33*strip+.28*strip2+.19*shine(a-.48,.006));
   col+=.015*sin(650.*wp.y+19.*wp.x);
 }else if(m==7){
   col=base*(.58+.5*ndv)+float3(.035,.06,.073)*(.5+.5*cos(2.2*wp.x+3.*wp.y))+.05*strip+.085*fr;
 }else{
   col+=.035*shineTop+.095*fr+.035*strip+.035*strip2;
   if(m==13){
    float t=122.*wp.z+1.34*sin(3.1*wp.x+4.*wp.z)+1.25*sin(wp.x*.9+wp.z*11.);
    col*=.985+.017*sin(t)+.011*sin(t*1.8)+.012*cos(wp.z*20.);
   }
   if(m==15)col+=.022*sin(.9*wp.x+wp.z)*primary;
 }
 if(m==9||m==10||m==11||m==18)col=base;
 if(o.a>.5)col=mix(col,base,.78);
 return float4(saturate(col+grain*.015),alpha);
}
)msl";

static id<MTLDevice> gpu;
static id<MTLTexture> atlas(void){
 int w=1600,h=224;
 auto f=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR8Unorm width:w height:h*32 mipmapped:YES];
 id<MTLTexture> tex=[gpu newTextureWithDescriptor:f];
 for(int i=0;i<ink.size();i++){
  if(ink[i].bytes.empty())continue;
  [tex replaceRegion:MTLRegionMake2D(0,i*h,w,h) mipmapLevel:0 withBytes:ink[i].bytes.data() bytesPerRow:w];
 }
 auto gen=[[gpu newCommandQueue] commandBuffer];
 auto bl=[gen blitCommandEncoder];
 [bl generateMipmapsForTexture:tex]; [bl endEncoding]; [gen commit]; [gen waitUntilCompleted];
 return tex;
}
int renderMetal(int W,int H,int end){
 @autoreleasepool {
 gpu=MTLCreateSystemDefaultDevice();require(gpu,"没有可用 Metal 设备，请使用默认的 CPU 后端");
 id<MTLCommandQueue> queue=[gpu newCommandQueue];
 NSError* err=nil;
 NSString* code=[NSString stringWithUTF8String:shader];
 auto lib=[gpu newLibraryWithSource:code options:nil error:&err];
 if(!lib){fprintf(stderr,"%s\n",err.localizedDescription.UTF8String);return 3;}
 auto state=[MTLRenderPipelineDescriptor new];
 state.vertexFunction=[lib newFunctionWithName:@"vert"];
 state.fragmentFunction=[lib newFunctionWithName:@"pixel"];
 auto color=state.colorAttachments[0];
 color.pixelFormat=MTLPixelFormatRGBA8Unorm;
 color.blendingEnabled=YES;
 color.sourceRGBBlendFactor=MTLBlendFactorSourceAlpha;
 color.destinationRGBBlendFactor=MTLBlendFactorOneMinusSourceAlpha;
 state.depthAttachmentPixelFormat=MTLPixelFormatDepth32Float;
 state.rasterSampleCount=4;
 auto pipe=[gpu newRenderPipelineStateWithDescriptor:state error:&err];
 if(!pipe){fprintf(stderr,"%s\n",err.localizedDescription.UTF8String);return 4;}
 auto depthDesc=[MTLDepthStencilDescriptor new];
 depthDesc.depthCompareFunction=MTLCompareFunctionLessEqual; depthDesc.depthWriteEnabled=YES;
 auto depth=[gpu newDepthStencilStateWithDescriptor:depthDesc];
 depthDesc.depthWriteEnabled=NO;auto see=[gpu newDepthStencilStateWithDescriptor:depthDesc];
 auto createBuf=[&](MTLPixelFormat format,int count){
  auto desc=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:W height:H mipmapped:NO];
  desc.usage=MTLTextureUsageRenderTarget;
  if(count>1){desc.storageMode=MTLStorageModePrivate;desc.sampleCount=count;desc.textureType=MTLTextureType2DMultisample;}
  return [gpu newTextureWithDescriptor:desc];
 };
 auto img=createBuf(MTLPixelFormatRGBA8Unorm,1);
 auto ms=createBuf(MTLPixelFormatRGBA8Unorm,4);
 auto z=createBuf(MTLPixelFormatDepth32Float,4);
 auto text=atlas();
 std::vector<unsigned char> bytes(W*H*4);
 auto upload=[gpu newBufferWithLength:32*1024*1024 options:MTLResourceStorageModeShared];
 verts.reserve(440000);shades.reserve(12000);marks.reserve(6000);
 for(int frame=0;frame<end;frame++){@autoreleasepool{
  drawFrame(frame); uni.up.w=lift;
  uni.params.w=W;
  auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
  auto co=pass.colorAttachments[0];co.texture=ms;co.resolveTexture=img;
  co.loadAction=MTLLoadActionClear;co.storeAction=MTLStoreActionMultisampleResolve;co.clearColor=MTLClearColorMake(.91,.88,.86,1);
  pass.depthAttachment.texture=z;pass.depthAttachment.loadAction=MTLLoadActionClear;pass.depthAttachment.clearDepth=1.;
  pass.depthAttachment.storeAction=MTLStoreActionDontCare;
  auto buf=[queue commandBuffer];auto cmd=[buf renderCommandEncoderWithDescriptor:pass];
  [cmd setRenderPipelineState:pipe];[cmd setDepthStencilState:depth];
  [cmd setVertexBytes:&uni length:sizeof(uni) atIndex:1];
  [cmd setFragmentBytes:&uni length:sizeof(uni) atIndex:1];
  [cmd setFragmentBytes:Light::swatch length:sizeof(Light::swatch) atIndex:2];
  [cmd setFragmentTexture:text atIndex:0];
  long off=0;
  auto draw=[&](const std::vector<Vert>& v){
   if(v.empty())return;
   size_t size=v.size()*sizeof(Vert);
   if(off+size>upload.length){fprintf(stderr,"mesh too big\n");exit(6);}
   memcpy((char*)upload.contents+off,v.data(),size);
   [cmd setVertexBuffer:upload offset:off atIndex:0];
   [cmd drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:v.size()];
   off=(off+size+255)&~255L;
  };
  draw(verts);[cmd setDepthStencilState:see];draw(shades);draw(marks);
  [cmd endEncoding];[buf commit];[buf waitUntilCompleted];
  if(buf.error){fprintf(stderr,"%s\n",buf.error.localizedDescription.UTF8String);return 7;}
  [img getBytes:bytes.data() bytesPerRow:W*4 fromRegion:MTLRegionMake2D(0,0,W,H) mipmapLevel:0];
  if(fwrite(bytes.data(),1,bytes.size(),stdout)!=bytes.size())return 8;
 }}
 }
 return 0;
}
