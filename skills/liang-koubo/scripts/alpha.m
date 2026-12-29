#import <AVFoundation/AVFoundation.h>
#include <unistd.h>
// Stream straight ARGB frames into the native compressor. Never replace an existing path.
static int writeMovie(NSURL *url, int w, int h, int num, int den) {
    NSError *err = nil;
    AVAssetWriter *writer = [AVAssetWriter assetWriterWithURL:url fileType:AVFileTypeQuickTimeMovie error:&err];
    if (!writer) { NSLog(@"%@",err); return 2; }
    NSDictionary *settings = @{AVVideoCodecKey:AVVideoCodecTypeAppleProRes4444,
                               AVVideoWidthKey:@(w), AVVideoHeightKey:@(h)};
    AVAssetWriterInput *in = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo outputSettings:settings];
    in.mediaTimeScale = num;
    NSDictionary *attrs = @{(id)kCVPixelBufferPixelFormatTypeKey:@(kCVPixelFormatType_32ARGB),
                            (id)kCVPixelBufferWidthKey:@(w), (id)kCVPixelBufferHeightKey:@(h)};
    AVAssetWriterInputPixelBufferAdaptor *adaptor =
        [AVAssetWriterInputPixelBufferAdaptor assetWriterInputPixelBufferAdaptorWithAssetWriterInput:in
                                                                       sourcePixelBufferAttributes:attrs];
    [writer addInput:in];
    if (![writer startWriting]) { NSLog(@"%@",writer.error); return 3; }
    [writer startSessionAtSourceTime:kCMTimeZero];
    int64_t frames = 0;
    NSMutableData *frame = [NSMutableData dataWithLength:(size_t)w*h*4];
    while (fread(frame.mutableBytes, 1, frame.length, stdin) == frame.length) {
        @autoreleasepool {
            int wait = 0;
            while (!in.readyForMoreMediaData) {
                if (writer.status != AVAssetWriterStatusWriting || ++wait > 30000) {
                    NSLog(@"%@",writer.error); return 4;
                }
                usleep(1000);
            }
            CVPixelBufferRef px;
            if (CVPixelBufferPoolCreatePixelBuffer(NULL,adaptor.pixelBufferPool,&px) != kCVReturnSuccess) return 5;
            CVPixelBufferLockBaseAddress(px,0);
            for (int y=0; y<h; y++)
                memcpy((char *)CVPixelBufferGetBaseAddress(px)+y*CVPixelBufferGetBytesPerRow(px),
                       (char *)frame.bytes+(size_t)y*w*4, (size_t)w*4);
            CVPixelBufferUnlockBaseAddress(px,0);
            BOOL ok = [adaptor appendPixelBuffer:px withPresentationTime:CMTimeMake(frames*den,num)];
            CVPixelBufferRelease(px);
            if (!ok) { NSLog(@"%@",writer.error); return 6; }
            frames++;
        }
    }
    [writer endSessionAtSourceTime:CMTimeMake(frames*den,num)];
    [in markAsFinished];
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    [writer finishWritingWithCompletionHandler:^{ dispatch_semaphore_signal(done); }];
    if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 120*NSEC_PER_SEC))) return 8;
    if (writer.status != AVAssetWriterStatusCompleted) { NSLog(@"%@", writer.error); return 7; }
    return 0;
}

// Read every alpha byte with the same OS media framework used for the write.
static int readAlpha(NSURL *url) {
    AVAsset *asset = [AVAsset assetWithURL:url];
    AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
    if (!track) return 2;
    AVAssetReader *reader = [AVAssetReader assetReaderWithAsset:asset error:NULL];
    NSDictionary *attrs = @{(id)kCVPixelBufferPixelFormatTypeKey:@(kCVPixelFormatType_32BGRA)};
    AVAssetReaderTrackOutput *out = [AVAssetReaderTrackOutput assetReaderTrackOutputWithTrack:track
                                                                                outputSettings:attrs];
    [reader addOutput:out];
    if (![reader startReading]) return 3;
    CMSampleBufferRef sample;
    while ((sample = [out copyNextSampleBuffer])) {
        @autoreleasepool {
            CVPixelBufferRef pix = CMSampleBufferGetImageBuffer(sample);
            if (!pix) return 4;
            CVPixelBufferLockBaseAddress(pix,kCVPixelBufferLock_ReadOnly);
            unsigned char *data = CVPixelBufferGetBaseAddress(pix);
            size_t w = CVPixelBufferGetWidth(pix), stride = CVPixelBufferGetBytesPerRow(pix);
            unsigned char row[w];
            for (size_t y=0; y<CVPixelBufferGetHeight(pix); y++) {
                for (size_t x=0; x<w; x++) row[x] = data[y*stride+x*4+3];
                if (fwrite(row,1,w,stdout) != w) return 5;
            }
            CVPixelBufferUnlockBaseAddress(pix,kCVPixelBufferLock_ReadOnly);
            CFRelease(sample);
        }
    }
    if (reader.status != AVAssetReaderStatusCompleted) { NSLog(@"%@",reader.error); return 6; }
    return 0;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 2 && argc != 6) return 1;
        NSURL *url = [NSURL fileURLWithPath:@(argv[1])];
        if (argc == 2) return readAlpha(url);
        int w=atoi(argv[2]), h=atoi(argv[3]), num=atoi(argv[4]), den=atoi(argv[5]);
        if (w<=0 || h<=0 || num<=0 || den<=0 || w>16384 || h>16384) return 1;
        return writeMovie(url,w,h,num,den);
    }
}
