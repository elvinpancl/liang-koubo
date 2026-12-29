#pragma once
void loadGlyphs(){
 NSArray* names=settings[@"labels"];
 int w=1600,h=224;
 auto cs=CGColorSpaceCreateDeviceGray();
 for(int i=0;i<names.count;i++){
  std::vector<unsigned char> alpha(w*h,0);
  auto ctx=CGBitmapContextCreate(alpha.data(),w,h,8,w,cs,kCGImageAlphaNone);
  NSDictionary* label=names[i];
  if([label[@"sourceBox"] boolValue]){
   fonts.push_back({1,1,1,true,true});
   CGContextRelease(ctx);
   continue;
  }
  NSString* name=label[@"font"]?:settings[@"font"];
  auto font=CTFontCreateWithName((__bridge CFStringRef)name,150,NULL);
  NSString* resolved=CFBridgingRelease(CTFontCopyPostScriptName(font));
  require([resolved isEqual:name],"字体不可用，请传本机字体的 PostScript 名称");
  auto white=CGColorCreateGenericGray(1,1);
  NSDictionary *attrs=@{(__bridge NSString*)kCTFontAttributeName:(__bridge id)font,(__bridge NSString*)kCTForegroundColorAttributeName:(__bridge id)white};
  auto str=[[NSAttributedString alloc] initWithString:label[@"text"] attributes:attrs];
  auto line=CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)str);
  CGRect b=CTLineGetBoundsWithOptions(line,kCTLineBoundsUseGlyphPathBounds);
  CGContextSetShouldSmoothFonts(ctx,false);
  require(b.size.width>0&&b.size.height>0,"没有可见字形");
  double sx=(w-18)/b.size.width,sy=(h-12)/b.size.height;
  if(!classic)sx=sy=std::min(sx,sy);
  fonts.push_back({float(b.size.width/b.size.height),float(sx*b.size.width/w),
                 float(sy*b.size.height/h),[label[@"required"] boolValue]!=NO});
  CGContextScaleCTM(ctx,sx,sy);
  if(classic)CGContextSetTextPosition(ctx,-b.origin.x+9*b.size.width/(w-18),-b.origin.y+6*b.size.height/(h-12));
  else CGContextSetTextPosition(ctx,w/(2*sx)-CGRectGetMidX(b),h/(2*sy)-CGRectGetMidY(b));
  CTLineDraw(line,ctx);
  storeGlyph(i,w,h,alpha.data());
  CFRelease(line); CGColorRelease(white); CFRelease(font);CGContextRelease(ctx);
 }
 CGColorSpaceRelease(cs);
}
