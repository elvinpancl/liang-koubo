// 同一轴上的整张数字牌。只有两面，转到侧面时不拼出中间数。
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 NSArray* values=shot[@"states"];
 require(values.count==events.size()+1,"翻牌数据和动作数不符");
 int from=0;
 while(from<events.size()&&tick>=events[from].second)from++;
 int to=std::min(from+1,(int)values.count-1);
 float u=from==to?0:smooth(.09,.91,phase(from));
 NSDictionary* face=values[u<.5f?from:to];
 bool gauge=[shot[@"account"][@"mode"] isEqual:@"ratio"];
 shade(.13,.003,.19,5.32,2.17,.38,.47);
 shade(.026,.006,.04,5.25,2.03,.139,.75);
 box(0,.14,0,5.36,.267,2.067,PCB,.077);
 box(0,.279,0,5.313,.05,2.031,GOLD,.021);
 box(0,.499,0,5.24,.412,1.979,OAK,.093);
 constexpr float axle=1.876f;
 for(int sign:{-1,1}){
  box(sign*2.434,1.733,0,.324,2.178,.591,TEAL,.095);
  box(sign*2.437,1.742,.281,.169,1.997,.068,BRASS,.027);
  box(sign*2.292,axle,0,.358,.21,.221,GOLD,.066);
  box(sign*2.436,.726,0,.394,.125,.678,BRASS,.037);
  box(sign*2.438,2.823,0,.306,.056,.559,GOLD,.019);
  for(int i=0;i<3;i++)box(sign*2.440,1.741+i*.061,.321,.153,.021,.014,GOLD,.005);
  for(int j:{-1,1})box(sign*2.432,1.692+j*.821,.329,.093,.092,.034,DARK,.016);
 }
 Pose card;card.pos=V{0,axle,0};card.pitch=u<.5f?180*u:180*(u-1);
 place(card,[&]{
  box(0,0,0,4.387,1.941,.151,TEAL,.072);
  for(int k:{-1,1}){
   box(0,0,.067*k,4.283,1.846,.045,BRASS,.019);
   box(0,0,.093*k,4.20,1.766,.034,GLASS,.016);
  }
  if(face[@"continuation"]){
   // 长算式按运算符折行。旋转时整行收起，数值、精度和单位均不变。
   if(u>.12f&&u<.88f)return;
   mark([face[@"formula"] intValue],0,.580,.117,3.90,.436,GOLD);
   mark([face[@"continuation"] intValue],0,.078,.117,4.01,.436,GOLD);
   mark([face[@"slot"] intValue],0,-.517,.117,3.916,.554,PAPER);
   return;
  }
  if(u>.21f&&u<.79f)return;
  bool formula=face[@"formula"]!=nil;
  if(formula)mark([face[@"formula"] intValue],0,.532,.117,3.82,.417,GOLD);
  mark([face[@"slot"] intValue],0,formula?-.222:0,.117,3.916,formula?.774:1.098,PAPER);
 });
 if(gauge){
  float f=blend([values[from][@"ratio"] floatValue],[values[to][@"ratio"] floatValue],smooth(.21,.79,u));
  box(0,.515,1.004,4.594,.23,.066,BRASS,.027);
  box(0,.515,1.043,4.508,.17,.025,PCB,.011);
  box((f-1)*2.235,.515,1.066,4.47*f,.123,.028,MINT,.012);
  for(int i=-5;i<=5;i++)box(i*.447,.643,1.036,.017,i%5?.052:.102,.026,INK);
 }
}
