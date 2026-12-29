// 物件、尺寸、运动和两种状态在方案中给出。相机与灯光共用。
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
}
