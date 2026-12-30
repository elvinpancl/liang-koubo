// 从最前面的活动牌反推接触角。前牌右上角贴住后牌左侧，未轮到的牌保持直立。
static float pitchFor(int n){
 if(!shot[@"fitChain"]||n<=3)return 2.30f;
 bool longSide=[shot[@"wide"] isEqual:@"16:9"];
 return n==4?(longSide?2.05f:1.60f):(longSide?1.62f:1.33f);
}
void domino(float t){
 NSArray* labels=shot[@"slots"];
 int n=(int)labels.count,stop=[shot[@"stop"] intValue];
 constexpr float h=2.94f,w=.43f;
 float gap=pitchFor(n);
 NSArray* lower=shot[@"lowerSlots"];
 float extra=lower?.68f:0;
 float span=(n-1)*gap+h+w+.39f,x0=-span/2+w+.2f;
 float q=phase(0); q=stop*(.28f*q+.72f*smooth(0,1,q));
 int lead=std::min(stop-1,int(q));
 float touch=asinf((gap-w)/h),angle=(q-lead)*(lead==n-1?float(M_PI_2):touch);
 shade(.105,.002,.16,span,2.137,.278,.59);
 box(0,.174,0,span+.074,.314,2.276,PCB,.089);
 box(0,.332,0,span+.022,.05,2.22,GOLD,.018);
 box(0,.687+extra/2,0,span,.678+extra,2.16,OAK,.086);
 box(0,1.026+extra,0,span-.21,.077,1.784,GUN,.032);
 // 牌距决定接触角。铭牌另按墨迹宽度排，给长短不同的环节分配同一行。
 bool adaptive=lower||(shot[@"fitChain"]&&n>=4);
 float total=0,edge=(span-.14f)*.5f;
 auto units=[&](int i){
  float ratio=fonts.at([labels[i] intValue]).ratio;
  if(lower&&[lower[i] intValue]>=0)ratio=fmaxf(ratio,fonts.at([lower[i] intValue]).ratio);
  return fmaxf(2.12f,ratio);
 };
 if(adaptive)for(int i=0;i<n;i++)total+=units(i);
 for(int i=n-1;i>=0;i--){
  float x=x0+i*gap,c=(i-(n-1)*.5f)*gap;
  if(i<lead)angle+=asinf((gap*cosf(angle)-w)/h);
  float a=i>lead?0:angle;
  shade(x+.5*h*sinf(a),1.068+extra,0,w+h*sinf(a),1.267,.168,.54);
  Pose tile;tile.pos=V{x,1.069f+extra,0};tile.roll=-a*180/M_PI;
  place(tile,[&]{
   int body=i==n-1?STAMP:i%2?TAN:TEAL;
   box(-w/2,h/2,0,w,h,1.287,body,.069);
   for(float y:{.28f,h-.28f})box(-w/2,y,0,w+.008,.062,1.291,GOLD,.017);
   box(-w/2,h*.68,.649,.121,.723,.038,IVORY,.018);
   box(-w/2,h*.156,.652,.109,.111,.043,a>.01?MINT:GOLD,.021);
   for(int j:{-1,1})box(-w-.003,h/2,.473*j,.018,2.198,.033,BRASS);
  });
  if(adaptive){
   float pad=lower?.152f:.184f;
   float available=(span-.14f-pad*n)*units(i)/total;
   float cell=available+pad;
   c=edge-cell*.5f;edge-=cell;
   float center=.648f+extra/2;
   box(c,center,1.112,cell-.027f,.783+extra,.098,BRASS,.04);
   box(c,center,1.17,cell-.089f,.701+extra,.046,PCB,.021);
   bool pair=lower&&[lower[i] intValue]>=0;
   // 同一铭牌的两行共用较宽一行能放下的字高，墨迹中心对齐牌心。
   float height=.584f;
   if(pair){
    float ratio=fmaxf(fonts.at([labels[i] intValue]).ratio,fonts.at([lower[i] intValue]).ratio);
    height=fminf(height,available/ratio);
   }
   mark([labels[i] intValue],c,center+(pair?.33f:0),1.205,available,height,PAPER);
   if(pair)mark([lower[i] intValue],c,center-.33f,1.205,available,height,PAPER);
  }else{
   box(c,.648,1.112,2.261,.783,.098,BRASS,.044);
   box(c,.648,1.17,2.19,.695,.046,PCB,.022);
   mark([labels[i] intValue],c,.652,1.205,shot[@"wide"]?1.93:2.098,shot[@"wide"]?.57:.546,PAPER);
  }
 }
}
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 if(!shot[@"wide"]){domino(t);return;}
 // 沿倒牌方向保持接触角和间距，给横屏换成深台座，收尾从斜上方看倒下的牌。
 int n=(int)[shot[@"slots"] count];
 float span=(n-1)*pitchFor(n)+3.76f;
 float base=[shot[@"wide"] isEqual:@"4:3"]?.87f:.43f;
 if(shot[@"fitChain"]&&n==5)base+=.12f;
 if(shot[@"lowerSlots"])base=fmaxf(.12f,base-.68f);
 shade(.07,.004,.11,span,3.352,.25,.59);
 box(0,base*.49,0,span+.15,base*.96,3.31,PCB,.069);
 box(0,base*.73,0,span+.17,.055,3.34,BRASS,.021);
 box(0,base*.94,0,span+.12,.057,3.30,TAN,.018);
 Pose plinth;plinth.pos.y=base;plinth.scale.z=1.394f;
 place(plinth,[&]{domino(t);});
}
