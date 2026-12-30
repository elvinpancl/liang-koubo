// 把一笔项目拆成两摞实物比高低。stack.books 是成本册数，stack.level 是现金平齐到第几册，高度只作示意。
using Archive::disc;
constexpr float deck=.62f, tray=.10f, baseUnit=.60f, foot=deck+tray;
constexpr float gapX=1.36f, gate=1.20f, post=2.66f, parked=foot+5*baseUnit+.86f;
int books=5, level=3, layers=10;
float unit=baseUnit, pitch=.18f, cash=0;

float drop(int i,float height){            // 先加速落下，触地后压一下
 float p=phase(i);
 if(p<=0)return 99;
 float u=sat(p/.72f), rest=sat((p-.72f)/.28f);
 return height*(1-u*u)+.035f*sinf(float(M_PI)*rest);
}
void plaque(float x,float y,float z,float w,float h,int slot,float text){
 box(x,y,z,w,h,.07,BRASS,.03);
 box(x,y,z+.034,w-.05,h-.05,.02,GOLD,.008);
 box(x,y,z+.047,w-.10,h-.10,.018,TEAL,.008);
 for(int s:{-1,1})disc(x+s*(w*.5f-.115f),y,z+.058f,.001,.001,GOLD);
 mark(slot,x,y,z+.062f,w-.30f,text,PAPER);
}
void bench(){
 shade(.06,.002,.10,5.98,3.0,.40,.62);
 shade(.18,.002,.20,5.9,2.9,.85,.24);
 box(0,.07,0,6.02,.14,3.0,PCB,.05);
 box(0,.155,0,6.06,.04,3.04,BRASS,.015);
 box(0,.385,0,6.0,.43,2.98,OAK,.06);
 box(0,deck-.012f,0,6.04,.045,3.02,OAK,.02);
 for(int s:{-1,1}){
  shade(s*gapX+.03f,deck,.03,2.42,2.18,.10,.5);
  box(s*gapX,deck+.04f,0,2.40,.08,2.12,PCB,.03);
  box(s*gapX,deck+.085f,0,2.32,.03,2.04,TEAL,.01);
  for(int k:{-1,1}){
   box(s*gapX+k*1.17f,deck+.09f,0,.035,.05,2.12,BRASS,.012);
   box(s*gapX,deck+.09f,k*1.03f,2.36,.05,.035,BRASS,.012);
  }
 }
 plaque(-gapX,.385,1.505,2.0,.50,books,.40);
 plaque( gapX,.385,1.505,1.62,.50,books+1,.40);
}
// 一册成本。封皮、纸页、书脊标签都朝观众。
void ledger(int i,float lift){
 int m=i%2?TAN:TEAL;
 float x=gapX+(i%2?.035f:-.025f), z=(i%3-1)*.022f, y=foot+unit*i+lift, w=2.22f,d=1.86f,h=unit-.012f;
 float under=foot+unit*i;
 float near=1/(1+lift*lift*2);
 shade(x+.04f,under+.002f,z+.05f,w-.05f,d-.05f,.10f+.18f*lift,.62f*near);
 turn((i%2?1.f:-1.f)*(.9f+.35f*i),x,z);
 box(x,y+.035f,z,w,.07,d,m,.03);
 box(x,y+h*.5f,z-.02f,w-.11f,h-.12f,d-.10f,IVORY,.02);
 for(int k=0;k<11;k++)box(x,y+.095f+(h-.19f)*k/10,z-.02f,w-.10f+.006f*(k%3),.007,d-.09f,k%3?PAPER:THIN);
 box(x,y+h-.035f,z,w,.07,d,m,.03);
 float f=z+d*.5f-.03f, c=y+h*.5f;
 box(x,c,f,w,h,.12,m,.045);
 for(int s:{-1,1}){
  box(x+s*1.02f,c,f+.062f,.022,h-.09f,.012,GOLD,.004);
  box(x+s*.965f,c,f+.062f,.012,h-.09f,.012,GOLD,.004);
 }
 box(x,c,f+.07f,1.66,h-.10f,.045,BRASS,.02);
 box(x,c,f+.09f,1.60,h-.145f,.02,PAPER,.008);
 mark(i,x,c,f+.103f,1.44,std::min(.56f,.385f+(unit-baseUnit)),INK);
 turn(0);
}
// 一沓钞票，中间一道封签。只做通用票面，不仿真币图案。
void wad(float x,float y,float z,float a,bool front,bool top){
 constexpr float w=1.05f,d=.60f,h=.172f;
 turn(a,x,z);
 box(x,y+h*.5f,z,w,h,d,PAPER,.012);
 if(front)for(int k=0;k<6;k++)box(x,y+.022f+k*.0256f,z+d*.5f,w-.02f,.006,.006,k%2?GLAZE:THIN);
 box(x,y+h*.5f,z,.235,h+.008f,d+.012f,TOPAZ,.012);
 if(front)box(x,y+h*.5f,z+d*.5f+.006f,.05,h*.55f,.006,STAMP);
 if(top){
  for(int s:{-1,1}){
   box(x+s*.322f,y+h,z,.385,.006,d-.05f,GLAZE,.002);
   box(x+s*.322f,y+h+.004f,z,.335,.005,d-.12f,PAPER,.002);
   box(x+s*.322f,y+h+.007f,z,.30,.005,d-.155f,GLAZE,.002);
   box(x+s*.322f,y+h+.011f,z+.10f,.20,.004,.035,PAPER);
   box(x+s*.322f,y+h+.011f,z+.02f,.24,.004,.018,PAPER);
   box(x+s*.405f,y+h+.011f,z-.12f,.075,.004,.10,PAPER);
  }
 }
 turn(0);
}
void money(int lot,float lift){
 int first=lot?(layers+1)/2:0, count=lot?layers-first:(layers+1)/2;
 float base=foot+first*pitch;
 float near=1/(1+lift*lift*2);
 shade(-gapX+.04f,base+.002f,.05,2.12,1.80,.10f+.2f*lift,(lot?.6f*sat(lift*5):.6f)*near);
 for(int l=0;l<count;l++){
  int n=first+l;
  float air=lift*(1+.018f*l);               // 上层稍晚压实
  for(int r=0;r<3;r++)for(int c=0;c<2;c++){
   float j=float((n*7+r*5+c*3)%9-4);
   wad(-gapX+(c?.535f:-.535f)+j*.004f,base+l*pitch+air,(r-1)*.612f+j*.003f,j*.33f,r==2,l==count-1);
  }
 }
}
// 龙门尺。两根刻度立柱，横梁压到现金顶面后停住。
void gauge(float y,float loss){
 for(int s:{-1,1}){
  float x=s*post;
  shade(x+.03f,deck,gate+.03f,.30,.30,.09,.6);
  box(x,deck+.05f,gate,.34,.10,.34,GUN,.03);
  box(x,deck+.115f,gate,.27,.04,.27,GOLD,.012);
  box(x,deck+1.98f,gate,.135,3.86,.135,BRASS,.025);
  for(int k=0;k<=27;k++){
   float ty=foot+k*unit*.2f;
   if(ty<deck+3.86f)box(x-s*.02f,ty,gate+.070f,k%5?.055f:.10f,.014,.008,INK);
  }
  disc(x,deck+3.95f,gate,.10,.09,GOLD,.055);
  box(x,y,gate,.27,.25,.26,GUN,.035);
  box(x,y,gate+.128f,.17,.055,.03,GOLD,.012);
 }
 if(loss>0){                                // 红牌从横梁后面升起，正好补满高出的几册
  float full=(books-level)*unit, h=full*loss, top=y+h;
  box(gapX,y+h*.5f,gate-.055f,2.30,h,.06,STAMP,.018);
  for(int s:{-1,1})box(gapX+s*1.09f,y+h*.5f,gate-.022f,.018,h-.06f,.008,TOPAZ);
  box(gapX,top-.045f,gate-.022f,2.19,.018,.008,TOPAZ);
  if(loss>.93f)mark(books+2,gapX,top-full*.5f+.01f,gate-.018f,1.5,std::min(.86f,full-.20f),PAPER);
 }
 box(0,y,gate,5.3,.085,.10,GOLD,.02);
 box(0,y,gate+.052f,5.1,.02,.008,DARK);
}
void balance(float t){
 books=[shot[@"stack"][@"books"] intValue];
 level=[shot[@"stack"][@"level"] intValue];
 // 尺上给横梁留一册的行程。册数少时同步放大书脊、现金和刻度，落下的起点不变。
 unit=shot[@"fitBill"]&&books<5?6*baseUnit/(books+1):baseUnit;
 layers=int(lroundf(level*unit/.18f));
 pitch=level*unit/layers;
 cash=foot+level*unit;
 bench();
 for(int i=0;i<books;i++)if(phase(i)>0)ledger(i,drop(i,2.6f-(unit-baseUnit)*i));
 for(int k=0;k<2;k++)if(phase(books+k)>0)money(k,drop(books+k,2.4f));
 float p=phase(books+2), u=p*p*(3-2*p);
 float y=blend(parked,cash+.045f,u);
 float r=phase(books+3);
 gauge(y,r<=0?0:1-powf(1-r,3));
}
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 if(!shot[@"wide"]){balance(t);return;}
 // 只加宽比较台和实物，册厚、现金高度、铜尺刻度都沿用同一标尺。
 Pose bench;bench.scale.x=[shot[@"wide"] isEqual:@"16:9"]?1.49f:1.18f;
 place(bench,[&]{balance(t);});
}
