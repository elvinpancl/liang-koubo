// 抽开档案匣，物件以所在托盘的内底为原点，合上时一起沿导柱落回。
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 NSArray *layers=shot[@"layers"];
 int n=(int)layers.count;
 bool wide=shot[@"wide"]!=nil;
 float f=cue(0)-cue(1),step=.91f+(wide?.78f:1.294f)*f,cap=.22f+n*step;
 float slide=wide?([shot[@"wide"] isEqual:@"16:9"]?3.77f:2.79f)*f:0;
 if(shot[@"fitLayers"]&&n==4){
  // 四层共用三层的横向行程，减小每级升程，保留顶盖和两端托盘。
  slide*=.65f;
  step=.91f+(wide?.49f:1.04f)*f;
  cap=.22f+n*step;
 }
 // 横向展开时，托盘沿相邻伸缩轨错开。顶盖跟最上层走。
 float offset=-(n-1)*.5f*slide;
 auto carriage=[&](float x,auto draw){
  if(!wide){draw();return;}
  Pose p;p.pos=V{x,0,0};p.scale.x=([shot[@"wide"] isEqual:@"16:9"]?1.39f:1.14f)-.16f*f;
  place(p,draw);
 };
 carriage(offset,[&]{
 shade(.11,.002,.163,4.942,2.935,.329,.56);
 box(0,.118,0,4.893,.219,2.981,PCB,.071);
 box(0,.231,0,4.816,.041,2.928,BRASS,.019);
 if(!wide)for(int s:{-1,1}){
  Archive::disc(2.21*s,cap/2,-1.224,.068,cap,GOLD);
  Archive::disc(2.21*s,cap*.296,-1.224,.099,cap*.59,TEAL);
 }
 });
 for(int i=0;i<n;i++){
  int m=i%3==1?TAN:TEAL;
  float y=.26+i*step;
  float x=offset+i*slide;
  if(wide&&i>0)for(int side:{-1,1}){
   float z=side*1.12f;
   box(x-slide/2,y-.07,z,slide+1.7,.12,.14,BRASS,.023);
   box(x-slide/2,y-.12,z,slide+1.53,.08,.11,PCB,.026);
   for(int d:{-1,1}){
    float support=x-slide+.54f*d;
    Archive::disc(support,y-.39f*f,z,.082f,.80f*f+.05f,GOLD);
    Archive::disc(support,y-.595f*f,z,.111f,.40f*f+.054f,TEAL);
    box(support,y-.098,z,.23,.167,.199,BRASS,.021);
   }
  }
  carriage(x,[&]{
  box(0,y+.069,0,4.724,.138,2.786,m,.049);
  box(0,y+.136,0,4.448,.024,2.523,IVORY,.011);
  box(0,y+.448,1.329,4.72,.895,.177,m,.056);
  box(0,y+.431,-1.318,4.71,.85,.135,m,.049);
  for(int d:{-1,1}){
   box(2.282*d,y+.449,0,.131,.879,2.648,m,.056);
   box(2.242*d,y+.449,1.419,.159,.871,.04,BRASS,.017);
   box(1.856*d,y+.447,1.444,.332,.218,.101,GOLD,.043);
   box(1.856*d,y+.447,1.496,.192,.083,.028,PCB,.011);
  }
  box(0,y+.449,1.437,2.914,.692,.103,BRASS,.046);
  box(0,y+.449,1.494,2.766,.606,.032,PAPER,.016);
  mark([shot[@"slots"][i] intValue],0,y+.449,1.518,2.62,wide?.543:.498,INK);
  Pose tray;tray.pos=V{0,y+.154f,0};
  place(tray,[&]{furnish(t,layers[i][@"items"]?:@[]);});
  });
 }
 carriage(-offset,[&]{
 box(0,cap+.113,0,4.855,.158,2.954,OAK,.07);
 box(0,cap+.198,0,4.77,.033,2.844,TEAL,.015);
 for(int i:{-1,1})box(.779*i,cap+.314,0,.21,.242,.282,BRASS,.036);
 box(0,cap+.457,0,1.767,.151,.262,PCB,.054);
 });
}
