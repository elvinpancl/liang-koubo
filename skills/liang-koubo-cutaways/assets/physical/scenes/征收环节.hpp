// 演一个征收环节的变化。只在最后一次触地压印，不显示金额、税率和收款去向。
using Archive::disc;
constexpr float floorY=.343f, rear=-2.77f, front=2.77f, slot=1.565f;

void plaque(float x,float y,float z,float w,float h,int slot,int fill=TEAL,float font=.50){
 box(x,y,z,w,h,.077,BRASS,.035);
 box(x,y,z+.039,w-.041,h-.042,.018,GOLD,.008);
 box(x,y,z+.053,w-.091,h-.088,.02,fill,.009);
 for(int side:{-1,1}){
  box(x+side*(w*.5-.126),y,z+.073,.074,.075,.027,GOLD,.013);
  box(x+side*(w*.5-.126),y,z+.088,.042,.013,.004,BRASS);
 }
 if(slot>=0)mark(slot,x,y,z+.079,w-.442,font,PAPER);
}
void panelling(float z){
 shade(.045,.002,z+.114,5.84,3.42,.36,.67);
 shade(.156,.002,z+.181,5.78,3.34,.72,.25);
 box(0,.091,z,5.87,.167,3.41,PCB,.069);
 box(0,.173,z,5.92,.048,3.43,BRASS,.017);
 box(0,.256,z,5.98,.174,3.48,OAK,.072);
 for(float side:{-1.f,1.f}){
  box(side*2.896,.346,z,.03,.016,3.20,BRASS,.007);
  for(float r:{-1.f,1.f}){
   disc(side*2.79,.35,z+1.56*r,.061,.012,BRASS);
   box(side*2.79,.358,z+1.56*r,.075,.004,.012,DARK);
  }
 }
 box(0,.331,z+1.718,5.71,.023,.024,GOLD,.008);
}
void badge(float x,float y,float z,float w,int word,int when,float progress,bool visible=true){
 plaque(x,y,z,w,.853,-1);
 float adjust=.59f*progress;
 if(visible)mark(word,x+adjust,y,z+.08f,1.29f,shot[@"wide"]?.613f:.542f,PAPER);
 if(progress<=0)return;
 float face=1.23f*progress;
 box(x-1.248+face*.5f,y,z+.091,face,.691,.039,GOLD,.019);
 if(progress>.96f)mark(when,x-.646,y,z+.118,shot[@"wide"]?1.186:1.155,shot[@"wide"]?.594:.527,INK);
}
namespace Jade { void printBangle(); }
void plinth(float x,float z,bool retail,float paid=0){
 float y=floorY;
 shade(x+.051,y,z+.078,1.98,2.205,.155,.58);
 box(x,y+.061,z,2.076,.121,2.2,PCB,.041);
 box(x,y+.135,z,1.995,.036,2.111,GOLD,.018);
 box(x,y+.188,z,1.932,.076,2.035,TEAL,.034);
 for(int s:{-1,1})for(int i=0;i<3;i++)
  box(x+s*(.819+i*.038),y+.145,z+1.096,.016,.164,.025,BRASS);
 if(!retail){
  // 原来的印座只有绒布凹槽，取走以后不留红印。
  box(x,y+.245,z,1.873,.045,1.65,BRASS,.018);
  box(x,y+.268,z,1.743,.025,1.310,PCB,.011);
  box(x,y+.288,z,1.64,.018,1.217,GLASS,.009);
  for(int i:{-1,1}){
   box(x+i*.89,y+.314,z,.104,.119,1.604,TEAL,.036);
   box(x,y+.318,z+i*.741,1.757,.123,.085,TEAL,.038);
   box(x,y+.379,z+i*.741,1.588,.015,.041,GOLD,.007);
   for(int j:{-1,1})disc(x+.89*i,y+.38,z+.705*j,.068,.021,GOLD);
  }
  return;
 }
 // 收银台的销售单，抬章后纸先前送再略微翘起，印迹留在这一张上。
 box(x,y+.232,z,1.773,.026,1.87,IVORY,.013);
 Pose sheet;sheet.pos=V{x,y+.252f+paid*.424f,z+paid*.389f};sheet.pitch=paid*23;
 if(shot[@"wide"]){sheet.pos.y+=paid*.264f;sheet.pitch=paid*37;}
 place(sheet,[&]{
  box(0,0,0,1.687,.029,1.944,PAPER,.014);
  for(int i=0;i<14;i++)box(-.773+i*.118,.016,.873,.075,.004,.015,TAN);
  for(int i=0;i<27;i++)box(-.714+i*.032,.018,.672,i%3?.011:.024,.005,.172,INK);
  for(int k:{-1,1})box(.791*k,.017,0,.012,.004,1.86,TAN);
  box(0,.017,-.408,1.507,.004,.018,TAN);
  for(int j=0;j<4;j++)box(.181,.018,-.804+.088*j,.964-.15*(j%2),.006,.024,STEEL);
  Jade::printBangle();
  for(int a=0;a<3;a++){
   box(-.425,.017,-.21+.202*a,.501,.005,.039,THIN);
   box(.327,.017,-.21+.202*a,.635,.005,.032,THIN);
  }
  if(phase(7)>.389f){
   turn(-6,0,.096);
   for(int n=0;n<2;n++)for(int sign:{-1,1}){
    box(0,.028,.096+sign*(.411-n*.045),1.422-.09*n,.006,n?.012:.032,STAMP);
    box(sign*(.7-.045*n),.028,.096,n?.015:.034,.006,.844-n*.088,STAMP);
   }
   if(phase(7)>=(shot[@"wide"]?.86f:.717f))mark(5,0,.038,.096,shot[@"wide"]?1.30:1.22,shot[@"wide"]?.628:.573,STAMP,true);
   turn(0);
  }
 });
}
// 机械厂房。折线采光顶、独立玻璃格、滑门、烟囱法兰和出厂辊道。
void factory(float z,float open,float t){
 float x=-1.1f,y=floorY;
 shade(x+.06,y,z-.367,3.12,1.94,.198,.67);
 box(x,y+.64,z-1.225,3.08,1.265,.399,IVORY,.055);
 box(x,y+.621,z-1.02,1.77,1.108,.035,GLASS,.008);
 for(int k:{-1,1}){
  box(x+k*1.208,y+.638,z-.32,.666,1.261,1.502,IVORY,.039);
  box(x+k*1.222,y+.11,z-.30,.69,.215,1.49,STEEL,.036);
  box(x+k*.849,y+.626,z-.161,.07,1.106,1.186,GUN,.019);
 }
 box(x,y+1.143,z-.29,1.881,.152,1.437,TEAL,.021);
 box(x,y+1.254,z-.49,3.175,.079,1.945,TEAL,.023);
 for(int i=0;i<3;i++){
  float a=x+(i-1)*1.018;
  box(a-.354,y+1.415,z-.49,.295,.322,1.861,STEEL,.018);
  for(int j=0;j<18;j++){
   float sx=a-.411+j*.0525f,dh=.415f-j*.0224f;
   box(sx,y+1.27+.5f*dh,z-.49,.055,dh,1.845,IVORY);
  }
  Pose roof;roof.pos=V{a,y+1.515f,z-.49f};roof.roll=-23;
  place(roof,[]{
   box(0,0,0,1.095,.098,1.988,TEAL,.024);
   for(int i=0;i<9;i++)box(0,.051,-.91+i*.223,1.084,.024,.02,GLAZE,.007);
   box(0,-.016,.994,1.08,.027,.028,GOLD,.008);
  });
  for(int n=0;n<3;n++){
   box(a-.335+n*.199,y+1.386,z+.436,.163,.113,.021,GLASS,.008);
   box(a-.334+n*.199,y+1.41,z+.449,.145,.018,.008,GLAZE);
  }
 }
 for(int i=0;i<2;i++){
  float cx=x-1.13+i*.531,cz=z-1.05,h=1.32f-i*.365f;
  disc(cx,y+1.57+h*.5,cz,.202,h,GUN,.157);
  for(int j=0;j<4;j++){
   float py=y+1.57+h-j*.131f;
   disc(cx,py,cz,.165+.007*j,.132,j%2?IVORY:STAMP);
   disc(cx,py+.062,cz,.175+.006*j,.016,STEEL);
  }
  disc(cx,y+1.643+h,cz,.196,.041,STEEL);
  disc(cx,y+1.666+h,cz,.141,.011,DARK);
  disc(cx,y+1.788,cz,.222,.121,BRASS);
 }
 for(float side:{-1.f,1.f}){
  box(x+side*1.443,y+.537,z+.452,.082,1.128,.098,TAN,.018);
  box(x+side*.889,y+.53,z+.472,.081,1.04,.106,TEAL,.019);
  for(int a=0;a<2;a++)for(int b=0;b<3;b++){
   float cx=x+side*(1.052+a*.209),cy=y+.426+b*.236;
   box(cx,cy,z+.444,.176,.194,.025,GLASS,.01);
   box(cx,cy+.041,z+.463,.154,.029,.012,GLAZE);
  }
 }

 box(x,y+1.143,z+.472,3.115,.143,.119,GUN,.02);
 for(int k=0;k<9;k++){
  float b=.267f+open*.8f+k*.09f,h=std::min(.085f,1.071f-b);
  if(h>0)box(x,y+b+h*.5f,z+.50,1.68,h,.046,SILVER,.009);
 }
 box(x,y+.267+.8*open,z+.526,1.682,.045,.06,STEEL,.009);
 for(int i:{-1,1}){
  box(x+i*.708,y+1.082,z+.53,.135,.063,.04,AMBER,.018);
  box(x+i*.72,y+.15,z+.32,.112,.271,2.369,STEEL,.021);
 }
 for(int i=0;i<19;i++)
  box(x,y+.209,z-.77+i*.124,1.366,.123,.109,i%2?SILVER:STEEL,.043);
 badge(x,y+.417,z+1.768,3.035,0,3,smooth(.43,.95,cue(3)));
}
// 素面翡翠手镯固定在盒盖内衬。真实环面随铰链走，玉纹随镯身走，反射随机位变。
namespace Jade {
constexpr float R=.337f, tube=.073f, mid=.452f, depth=.144f;
constexpr int loops=256, sides=80;
constexpr float tau=float(2*M_PI);
using Light::rgb;
inline V mix(V a,V b,float k){return a+k*(b-a);}
inline float rnd(unsigned x,unsigned y,unsigned z){
 unsigned h=x*0x8da6b343U^y*0xd8163841U^z*0xcb1ab31fU;
 h^=h>>15; h*=0x2c1b3c6dU; h^=h>>12; h*=0x297a2d39U; h^=h>>15;
 return float(h>>8)/16777216.f;
}
inline float cloud(V p){
 int x=floorf(p.x),y=floorf(p.y),z=floorf(p.z);
 V f=p-V{float(x),float(y),float(z)}; f=f*f*(3.f-2.f*f);
 auto layer=[&](int k){
  return blend(blend(rnd(x,y,k),rnd(x+1,y,k),f.x),blend(rnd(x,y+1,k),rnd(x+1,y+1,k),f.x),f.y);
 };
 return blend(layer(z),layer(z+1),f.z);
}
struct Stone { V p,n; float pigment,haze; };
const auto& carved(){
 static const auto stone=[]{
  std::vector<Stone> out;
  for(int i=0;i<loops;i++){
   float a=tau*i/loops;
   V axis={cosf(a),0,sinf(a)};
   for(int j=0;j<sides;j++){
    float b=tau*j/sides;
    V n=axis*cosf(b)+V{0,-sinf(b),0};
    V q=R*axis+tube*n;
    V p=q+V{0,-depth,mid};
    // 三层飘花，弯曲的墨绿脉络与低对比的白棉分开采样。
    V m={q.x+.49f*q.z,1.4f*q.y,q.z-.25f*q.x};
    float warp=cloud(9.f*q+4.3f);
    float ink=.55f*cloud(m*V{5.f,7.f,9.f}+warp)+.28f*cloud(19.f*m+warp*1.8f)+
              .12f*cloud(m*47.f+3.f)+.05f*cloud(m*124.f);
    float density=.52f+.17f*sinf(3*a+.4f)+.095f*cosf(5*a-.6f)+1.01f*(ink-.5f);
    float haze=cloud(32.f*q+3.71f)*.70f+.3f*cloud(77.f*q);
    out.push_back({p,n,smooth(.16f,.85f,density),haze});
   }
  }
  return out;
 }();
 return stone;
}
// 在曲面坐标中计算穿过管壁的光程，厚处积色，薄处透出衬垫反光。
V polish(const Stone &s,const Vert &p,V axis){
 V n=simd_normalize(V{p.nx,p.ny,p.nz});
 V eye=simd_normalize(uni.eye.xyz-V{p.x,p.y,p.z});
 float v=sat(simd_dot(n,eye)),k=simd_dot(n,Light::key),f=simd_dot(n,Light::fill);
 float d=simd_dot(axis,eye),lightPath=v/std::max(.25f,1.f-d*d);
 float green=s.pigment,mist=s.haze;
 V base=mix(rgb(0xcdf0da),rgb(0x55bc83),smooth(0,.64f,green));
 base=mix(base,rgb(0x00643b),smooth(.54f,1,green));
 float bloom=.13f*smooth(.46f,.85f,mist);
 base=mix(base,rgb(0xe5fff0),bloom);
 float glow=.022f+.12f*sat(-k)+.053f*sat(f);
 V scattered=base*(.73f+.25f*sat(k)+.09f*sat(f)+.125f*n.y)+
     rgb(0x85ffc4)*glow*(.4f+.6f*(1-green))+(mist-.5f)*.05f;
 float transmission=expf(-(2.35f+1.25f*green)*lightPath);
 V rim=mix(rgb(0xf4ffdd),rgb(0x8efbd1),green)*(.85f+.1f*sat(k));
 V c=mix(scattered,rim,transmission*.88f);
 // 磨光表面反射棚顶的宽光和两侧窄窗，不用整圈描白边。
 V r=2.f*v*n-eye;
 float a=simd_dot(r,Light::key),b=simd_dot(r,Light::fill);
 float key=expf(30.f*(a-1))*.165f+expf(260.f*(a-1))*.69f;
 float strip=Light::shine(.88f*r.x-.46f*r.z+.41f,.0045f)*smooth(.35f,.73f,r.y)*.63f;
 float side=Light::shine(r.x+.81f,.0021f)*smooth(-.12f,.63f,r.z)*.41f;
 float shine=key+strip+side+.44f*Light::shine(.62f*r.x+.76f*r.z-.85f,.0023f)*smooth(-.30f,.35f,r.y)+.30f*expf(61.f*(b-1))+.096f*powf(1.f-v,4);
 return c+V{1,.965f,.895f}*shine;
}
// 与绒面相接的软影。玉镯的高光随镜头移动，绒槽和商品缩印固定不动。
void velvet(){
 constexpr int w=260,h=200;
 static Texture pad=[](){
  Texture tx{w,h,3,std::vector<unsigned char>(w*h*3)};
  for(int j=0;j<h;j++)for(int i=0;i<w;i++){
   float x=1.074f*(i/float(w-1)-.5f),y=.822f*(.5f-j/float(h-1));
   float r=hypotf(x,y),cast=hypotf(x-.034f,y+.038f);
   float pile=.93f+.24f*y-.16f*x+.15f*(cloud(V{18*x,17*y,2.6f})-.5f)
             +.077f*Light::noise(i,j)+.08f*Light::noise(i/2,j/2);
   V cloth=rgb(0x204242)*pile;
   cloth+=rgb(0x07221d)*Light::shine(r-.251f,.010f);
   cloth*=1.f-.69f*Light::shine(cast-R,.0056f);
   cloth*=1.f-.77f*Light::shine(r-R,.0033f);
   for(int k=0;k<3;k++)tx.bytes[(j*w+i)*3+k]=255.f*sat(cloth[k])+.5f;
  }
  return tx;
 }();
 static int skin=[](){footage.push_back(&pad);return int(footage.size()-1);}();
 flat(verts,V{0,-.067f,mid},V{.537f,0,0},V{0,0,.411f},PCB,200.f+skin);
}
void printBangle(){
 // 把同一件货正面的玉纹缩印到小票上，不随抬章动作改变反光。
 constexpr int n=128,m=16;
 static Texture swatch=[](){
  Texture tx{n+1,m+1,3,std::vector<unsigned char>((n+1)*(m+1)*3)};
  for(int i=0;i<=n;i++)for(int j=0;j<=m;j++){
   auto &sample=carved()[(i% n)*(loops/n)*sides+(m-j)*sides/(2*m)];
   float v=2.f*j/m-1.f;
   float tone=.85f-.56f*powf(fabsf(v),3);
   V c=mix(rgb(0x9ee1af),rgb(0x00544b),sample.pigment);
   c=c*tone+.24f*Light::shine(v-.54f,.043f)*sat(.34f+.86f*sinf(tau*i/n));
   for(int k=0;k<3;k++)tx.bytes[(j*(n+1)+i)*3+k]=255.f*sat(c[k])+.5f;
  }
  return tx;
 }();
 static int id=[](){footage.push_back(&swatch);return int(footage.size()-1);}();
 auto edge=[&](int i,float u){
  float phi=tau*(i%n)/n,r=blend(.101f,.180f,u);
  return vertex(V{-.516f+r*cosf(phi),.022f,-.649f-.905f*r*sinf(phi)},V{0,1,0},float(i)/n,u,TEAL,200.f+id);
 };
 for(int i=0;i<n;i++)quad(verts,edge(i,0),edge(i,1),edge(i+1,0),edge(i+1,1));
}
void bangle(){
 static Texture film={loops+1,sides+1,3,std::vector<unsigned char>((loops+1)*(sides+1)*3)};
 static const int id=[](){footage.push_back(&film);return int(footage.size()-1);}();
 const auto& src=carved();
 std::array<Vert,sides+1> prev,cur;
 const bool draw=![settings[@"check"] boolValue];
 for(int i=0;i<=loops;i++){
  float theta=tau*(i%loops)/loops;
  V tangent=pose->spin(V{-sinf(theta),0,cosf(theta)});
  for(int j=0;j<=sides;j++){
   const auto& s=src[(i%loops)*sides+(j%sides)];
   cur[j]=vertex(s.p,s.n,float(i)/loops,float(j)/sides,GLAZE,200.f+id);
   if(draw){
    V color=simd_clamp(polish(s,cur[j],tangent),V{},V{1,1,1});
    for(int k=0;k<3;k++)film.bytes[(j*film.w+i)*3+k]=static_cast<uint8_t>(color[k]*255.f+.5f);
   }
   if(i&&j)quad(verts,prev[j-1],cur[j-1],prev[j],cur[j]);
  }
  prev=cur;
 }
}
}
void jewel(float x,float y,float z,float s,float lid){
 Pose p;p.pos=V{x,y,z};p.scale=V{s,s,s};
 place(p,[&]{
  shade(.032,.008,.053,1.105,.91,.184,.58);
  box(0,.079,0,1.28,.14,.99,PCB,.062);
  box(0,.146,0,1.17,.047,.87,PCB,.022);
  for(int side:{-1,1})box(0,.168,.216*side,1.106,.061,.394,PCB,.031);
  for(int i:{-1,1}){
   box(.606*i,.209,0,.067,.237,.982,PCB,.032);
   box(0,.209,.471*i,1.254,.237,.049,PCB,.023);
   box(.606*i,.328,0,.048,.051,.97,GOLD,.018);
   box(0,.328,.465*i,1.23,.051,.041,GOLD,.016);
   box(.583*i,.354,0,.053,.067,.935,TEAL,.022);
   box(0,.354,.449*i,1.202,.067,.036,TEAL,.016);
  }
  box(0,.195,.502,.293,.114,.042,BRASS,.019);
  Pose cover;cover.pos=V{0,.36f,-.444f};cover.pitch=lid;
  place(cover,[&]{
   box(0,.174,.441,1.283,.359,.983,TEAL,.08);
   box(0,.019,.441,1.253,.039,.96,GOLD,.017);
   box(0,-.018,.441,1.16,.071,.88,IVORY,.032);
   box(0,-.040,.442,1.124,.053,.856,PCB,.026);
   Jade::velvet();
   Jade::bangle();
  });
 });
}
// 收银台。付款动作由卡片落入读卡器、屏幕确认和小票送出表现。
void counter(float z,float card,float paid,float paper,bool inView){
 float x=-1.126f,y=floorY;
 shade(x+.046,y,z+.117,3.035,2.871,.199,.574);
 box(x,y+.172,z+.009,3.105,.319,2.895,GUN,.059);
 box(x,y+.391,z+.021,3.127,.218,2.916,IVORY,.065);
 box(x,y+.457,z+.024,3.106,.054,2.91,BRASS,.014);
 badge(x,y+.419,z+1.536,3.164,1,4,smooth(.66,.965,cue(5)),inView);
 box(x,y+.584,z+.06,2.965,.196,2.645,IVORY,.08);
 // 热敏打印机
 box(x-.879,y+.80,z-.731,.964,.596,.846,TEAL,.092);
 box(x-.879,y+1.103,z-.734,.882,.039,.102,DARK,.014);
 box(x-.879,y+1.11+paper*.385,z-.733,.80,.012+.77*paper,.035,PAPER,.011);
 for(int i=0;i<6;i++){
  float h=paper*.77-i*.105-.069;
  if(h>.03)box(x-.95,y+1.11+h,z-.706,.526-(i%3)*.071,.024,.006,STEEL);
 }
 // 顾客显示屏
 box(x+.435,y+.807,z-.732,.24,.639,.209,STEEL,.045);
 box(x+.437,y+1.258,z-.744,1.858,1.113,.199,PCB,.093);
 box(x+.437,y+1.258,z-.634,1.721,.976,.063,GOLD,.032);
 box(x+.437,y+1.258,z-.596,1.662,.920,.054,GLASS,.024);
 for(int i=0;i<6;i++)box(x-.267+i*.106,y+1.595,z-.563,.065,.032,.012,paid>.9?MINT:GLAZE);
 if(paid>0)for(int j=0;j<46;j++){
  float u=j/45.f;if(u>paid)break;
  float d=u<.34?-.252*u/.34:-.252+.497*(u-.34)/.66;
  box(x+.168+u*.591,y+1.244+.73*d,z-.553,.018,.081,.019,GLAZE);
 }
 else for(int j=0;j<4;j++)box(x+.184+j*.186,y+1.197,z-.554,.128,.063,.018,j==0&&card>0?MINT:GLAZE);
 // 按键、托架与读卡器
 box(x-.53,y+.687,z+.509,1.694,.063,1.221,STEEL,.018);
 for(int j=0;j<4;j++)for(int i=0;i<5;i++){
  float a=x-1.16+i*.316,b=z+.083+j*.281;
  box(a,y+.778,b,.281,.118,.231,i==4?(j==3?GOLD:TEAL):PAPER,.034);
  box(a,y+.84,b,.107,.014,.023,STEEL);
 }
 box(x+.893,y+.812,z+.476,.913,.277,1.418,GUN,.072);
 box(x+.89,y+.978,z+.479,.87,.102,1.357,TEAL,.046);
 box(x+.89,y+1.033,z+.315,.768,.022,.766,GLASS,.012);
 box(x+.89,y+1.053,z+.754,.749,.021,.093,DARK,.009);
 for(int j=0;j<3;j++)box(x+.89,y+1.056,z+.245+j*.138,.471-.09*j,.012,.041,j==0&&paid>0?MINT:GLAZE);
 for(int i=0;i<6;i++)box(x+.64+i*.1,y+1.038,z+1.017,.044,.023,.037,SILVER);
 // 卡躺在托盘上，绕槽口立起后插到底。卡片尺寸不随动作变化。
 Pose bank;
 bank.pos=V{x+.89f,y+1.086f+.083f*sinf(float(M_PI)*card)-.28f*smooth(.67,1,card),z+.759f};
 bank.pitch=-90.f*(1.f-smooth(0,.66,card));
 place(bank,[&]{
  box(0,.451,0,.628,.902,.034,TAN,.016);
  box(0,.781,.019,.618,.106,.009,BRASS,.004);
  box(-.106,.436,.021,.172,.139,.013,GOLD,.006);
  for(int j=0;j<4;j++)box(-.186+j*.098,.602,.021,.065,.027,.008,IVORY);
 });
}
// 焦点始终是同一枚红章，起落时接触阴影跟着变。
void taxSeal(float x,float y,float z,float tilt,bool inView){
 Pose p;p.pos=V{x,y,z};p.yaw=tilt;
 place(p,[&]{
  box(0,.047,0,1.604,.091,1.153,INK,.031);
  box(0,.114,0,1.761,.092,1.263,BRASS,.033);
  box(0,.573,0,1.843,.858,1.338,STAMP,.084);
  box(0,1.001,0,1.729,.092,1.257,GOLD,.043);
  box(0,1.074,0,1.574,.088,1.112,STAMP,.04);
  plaque(0,.585,.669,1.733,.765,inView?2:-1,STAMP,.577);
  for(int i:{-1,1})for(int j=0;j<3;j++)box(.914*i,.319+j*.223,0,.021,.041,.826,BRASS,.009);
  disc(0,1.158,0,.492,.099,BRASS,.462);
  disc(0,1.249,0,.455,.114,GOLD,.322);
  disc(0,1.379,0,.321,.16,PCB,.244);
  disc(0,1.514,0,.244,.117,TEAL,.257);
  disc(0,1.582,0,.266,.042,GOLD,.263);
  disc(0,1.738,0,.254,.279,TEAL,.448);
  disc(0,1.951,0,.448,.152,TEAL,.495);
  disc(0,2.09,0,.496,.126,TEAL,.459);
  disc(0,2.196,0,.461,.092,TEAL,.324);
  disc(0,2.269,0,.324,.058,TEAL,.17);
  disc(0,2.301,0,.167,.015,BRASS);
 });
}
void build(float t){
 plane(GROUND);
 // 第一组先只看出厂辊道。拉远后保留两端的相对方位。
 float door=cue(0),supply=cue(1),slide=cue(2),arrival=cue(3),liftOff=cue(4),travel=cue(5);
 float tap=cue(6),p=phase(7),press=smooth(.07,.395,p),rise=smooth(.43,.96,p);
 if(shot[@"wide"]){
  // 出厂、收银分别在左、右台。收银台就位后才抬章，先过终端再落到销售单上。
  float gap=3.22f;
  float deck=[shot[@"wide"] isEqual:@"4:3"]?.81f:.17f;
  auto platform=[&]{
   shade(.095,.003,.14,5.98,3.47,.43,.66);
   box(0,deck*.48,0,5.94,deck,3.39,PCB,.058);
   box(0,deck*.49,0,5.963,.038,3.412,BRASS,.014);
   for(int side:{-1,1})for(int i=0;i<3;i++)
    box(side*(2.77-i*.11),deck*.5,1.711,.036,deck*.59,.024,GOLD,.01);
  };
  Pose a;a.pos.x=-gap;
  place(a,platform);a.pos.y=deck;
  aim(t);
  place(a,[&]{
   panelling(0);factory(0,door,t);
   jewel(-1.10f,floorY+.275f,-.147f+1.212f*smooth(0,.61,supply),.8f,-101*smooth(.66,1,supply));
   plinth(slot,.11f,false);
  });
  if(slide>0){
   Pose b;b.pos.x=gap+8.6f*(1-slide);
   place(b,platform);b.pos.y=deck;
   place(b,[&]{
    panelling(0);counter(0,tap,smooth(.11,.43,p),smooth(.31,.86,p),slide>.998f);
    plinth(slot,.11f,true,smooth(.50,.95,p));
   });
  }
  if(arrival<=0)return;
  float drop=smooth(.03,.93,arrival);
  float height=6.f*(1-drop)+.045f*sinf(float(M_PI)*smooth(.93,1,arrival))+.584f*(liftOff-press)
               +1.43f*sinf(float(M_PI)*travel)+1.24f*rise+.035f*(1-travel);
  float x=slot+gap*(2*travel-1),z=.136f+.38f*sinf(float(M_PI)*travel)-.80f*rise;
  shade(x+.072,deck+floorY+.268,.158,1.661,1.057,.24+height*.21,.61/(1+height*height));
  taxSeal(x,deck+floorY+.269f+height,z,6*sin(M_PI*travel),arrival>=.54f);
  return;
 }
 panelling(rear);factory(rear,door,t);
 aim(t); // 先取本帧机位计算弧面反射，机位和动作帧表不变。
 jewel(-1.10f,floorY+.275f,rear-.147f+1.212f*smooth(0,.61,supply),.8f,-101*smooth(.66,1,supply));
 plinth(slot,rear+.11f,false);
 float frontOffset=8.6f*(slide-1);
 Pose retail;retail.pos=V{frontOffset,0,0};
 place(retail,[&]{
  panelling(front);
  counter(front,tap,smooth(.11,.43,p),smooth(.31,.86,p),slide>.998f);
  plinth(slot,front+.11f,true,smooth(.601,1,p));
 });
 if(arrival<=0)return;
 float drop=smooth(.03,.93,arrival);
 float rebound=.045f*sinf(float(M_PI)*smooth(.93,1,arrival));
 float h=9.1f*(1-drop)+.584f*liftOff+1.04f*sinf(float(M_PI)*travel)-.584f*press+rebound+.912f*rise+.035f*(1-travel);
 for(int k=0;k<2;k++){
  float contact=(k?travel:1-travel)/(1+h*h);
  shade(slot+.072,floorY+.268,(k?front:rear)+.158,1.661,1.057,.24+h*.21,.61*contact);
 }
 float dz=blend(rear,front,travel)+.136f-.799f*rise;
 taxSeal(slot+.245f*sin(M_PI*travel),floorY+.269f+h,dz,9*sin(M_PI*travel),arrival>=.54f);
}
