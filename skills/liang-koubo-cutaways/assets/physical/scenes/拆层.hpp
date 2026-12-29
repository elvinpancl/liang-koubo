// 抽开档案匣，物件以所在托盘的内底为原点，合上时一起沿导柱落回。
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 NSArray *layers=shot[@"layers"];
 int n=(int)layers.count;
 float f=cue(0)-cue(1),step=.91f+1.294f*f,cap=.22f+n*step;
 shade(.11,.002,.163,4.942,2.935,.329,.56);
 box(0,.118,0,4.893,.219,2.981,PCB,.071);
 box(0,.231,0,4.816,.041,2.928,BRASS,.019);
 for(int s:{-1,1}){
  Archive::disc(2.21*s,cap/2,-1.224,.068,cap,GOLD);
  Archive::disc(2.21*s,cap*.296,-1.224,.099,cap*.59,TEAL);
 }
 for(int i=0;i<n;i++){
  int m=i%3==1?TAN:TEAL;
  float y=.26+i*step;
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
  mark([shot[@"slots"][i] intValue],0,y+.449,1.518,2.62,.498,INK);
  Pose tray;tray.pos=V{0,y+.154f,0};
  place(tray,[&]{furnish(t,layers[i][@"items"]?:@[]);});
 }
 box(0,cap+.113,0,4.855,.158,2.954,OAK,.07);
 box(0,cap+.198,0,4.77,.033,2.844,TEAL,.015);
 for(int i:{-1,1})box(.779*i,cap+.314,0,.21,.242,.282,BRASS,.036);
 box(0,cap+.457,0,1.767,.151,.262,PCB,.054);
}
