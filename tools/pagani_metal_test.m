/* Exercise a real iOS 27 Metal library on PKX110. No CPU drawing path. */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOKit/IOKitLib.h>
#import <IOSurface/IOSurfaceRef.h>
#import <objc/message.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#ifdef PKX_PACE
#include <math.h>
#include <mach/mach_time.h>
#endif

static void report(const char *format, ...) __attribute__((format(printf,1,2)));
static void report(const char *format, ...)
{
    char message[262], line[320];
    va_list ap;
    va_start(ap,format);
    vsnprintf(message,sizeof(message),format,ap);
    va_end(ap);
    int n=snprintf(line,sizeof(line),"pagani: A830 draw pid=%d %s\n",getpid(),message);
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (n>0 && (size_t)n<sizeof(line))
        (void)write(fd>=0 ? fd : STDERR_FILENO,line,(size_t)n);
    if (fd>=0) close(fd);
}

/* Import a private, kernel-allocated IOSurface at native panel pitch.  Only
 * Metal writes its pixels. The CPU locks the same storage read-only, with no
 * Metal texture readback or helper blit in the observation path. */
static int surface_test(id<MTLDevice> dev, id<MTLLibrary> library, id<MTLCommandQueue> queue,
                        id<MTLBuffer> quad, id<MTLBuffer> uniform)
{
    enum { W=1216,H=2640 };
    NSDictionary *props=@{(NSString *)kIOSurfaceWidth:@(W), (NSString *)kIOSurfaceHeight:@(H),
        (NSString *)kIOSurfaceBytesPerElement:@4, (NSString *)kIOSurfacePixelFormat:@(0x42475241)};
    IOSurfaceRef surface=IOSurfaceCreate((CFDictionaryRef)props);
    if (!surface) { report("bgra create failed"); return 20; }
    @try {
        size_t row=IOSurfaceGetBytesPerRow(surface);
        unsigned sid=IOSurfaceGetID(surface);
        if (!sid || row!=W*4 || IOSurfaceGetWidth(surface)!=W || IOSurfaceGetHeight(surface)!=H ||
            IOSurfaceGetAllocSize(surface)<row*H) {
            report("bgra bad shape sid=%u row=%zu",sid,row); return 21;
        }
        MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
            width:W height:H mipmapped:NO];
        td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
        id<MTLTexture> tex=[dev newTextureWithDescriptor:td iosurface:surface plane:0];
        if (!tex || tex.iosurface!=surface) { report("bgra import failed"); return 22; }
        MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
        pd.vertexFunction=[library newFunctionWithName:@"clearVertex"];
        pd.fragmentFunction=[library newFunctionWithName:@"clearFragment01"];
        pd.colorAttachments[0].pixelFormat=td.pixelFormat;
        NSError *err=nil;
        id<MTLRenderPipelineState> pipe=[dev newRenderPipelineStateWithDescriptor:pd error:&err];
        if (!pipe) { report("bgra pipeline %.95s",err.description.UTF8String ?: "-"); return 23; }
        MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
        rp.colorAttachments[0].texture=tex;
        rp.colorAttachments[0].loadAction=MTLLoadActionClear;
        rp.colorAttachments[0].clearColor=MTLClearColorMake(0,0,0,1);
        rp.colorAttachments[0].storeAction=MTLStoreActionStore;
        report("bgra sid=%u row=%zu size=%ux%u",sid,row,W,H);
        for (unsigned p=0;p<2;++p) {
            /* The iOS 27.2 AIR module uses float4 at buffer 14, byte 0.
             * Use exactly representable channel endpoints and asymmetric edges. */
            float rgba[4]={p?0.f:1.f, p?1.f:0.f, p?1.f:0.f, 1.f};
            memcpy(uniform.contents,rgba,sizeof(rgba));
            uint32_t color=p?0xff00ffffu:0xffff0000u;
            MTLScissorRect r=p?(MTLScissorRect){47,679,1169,1961}:(MTLScissorRect){0,0,941,1337};
            id<MTLCommandBuffer> cmd=[queue commandBuffer];
            id<MTLRenderCommandEncoder> enc=[cmd renderCommandEncoderWithDescriptor:rp];
            if (!enc || !cmd) { report("bgra encoder failed"); return 24; }
            [enc setRenderPipelineState:pipe];
            [enc setVertexBuffer:quad offset:0 atIndex:14];
            [enc setFragmentBuffer:uniform offset:0 atIndex:14];
            [enc setScissorRect:r];
            [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
            [enc endEncoding];
            report("bgra commit=%u",p+1);
            [cmd commit];
            [cmd waitUntilCompleted];
            if (cmd.status!=MTLCommandBufferStatusCompleted || cmd.error) {
                report("bgra status=%lu",(unsigned long)cmd.status); return 25;
            }
            if (IOSurfaceLock(surface,kIOSurfaceLockReadOnly,NULL)) {
                report("bgra lock failed"); return 26;
            }
            const uint8_t *base=IOSurfaceGetBaseAddress(surface);
            unsigned bad=0;
            uint32_t first=0,last=0;
            if (base) {
                for (unsigned y=0;y<H;y++) {
                    const uint32_t *line=(const uint32_t *)(base+y*row);
                    for (unsigned x=0;x<W;x++) {
                        BOOL inside=x>=r.x && x<r.x+r.width && y>=r.y && y<r.y+r.height;
                        if (line[x]!=(inside?color:0xff000000u)) bad++;
                    }
                }
                first=*(const uint32_t *)base;
                last=((const uint32_t *)(base+(H-1)*row))[W-1];
            }
            if (IOSurfaceUnlock(surface,kIOSurfaceLockReadOnly,NULL) || !base) {
                report("bgra storage failed"); return 27;
            }
            report("bgra pass=%u sid=%u pixels=%u wrong=%u first=%#x last=%#x",p+1,sid,W*H,bad,first,last);
            if (bad) return 28;
        }
    } @finally {
        CFRelease(surface);
    }
    return 0;
}

#ifdef PKX_SAMPLE_TEXTURE
/* Keep the CPU on the input side. The destination is a distinct, read-only
 * mapped IOSurface. UVs are mirrored horizontally. The source is enlarged
 * by a factor of two, then blended over a blue background inside a scissor. */
static int texture_test(id<MTLDevice> dev,id<MTLLibrary> library,id<MTLCommandQueue> queue,
                        id<MTLBuffer> quad)
{
    enum { W=64,H=32,SW=32,SH=16 };
    uint8_t src[SH][SW][4];
    for (unsigned y=0;y<SH;y++) for (unsigned x=0;x<SW;x++) {
        src[y][x][0]=x*7+11;
        src[y][x][1]=y*13+17;
        src[y][x][2]=(x^y)*5;
        src[y][x][3]=((x+2*y)&3)*85;
    }
    NSDictionary *props=@{(NSString *)kIOSurfaceWidth:@(W), (NSString *)kIOSurfaceHeight:@(H),
        (NSString *)kIOSurfaceBytesPerElement:@4, (NSString *)kIOSurfacePixelFormat:@(0x42475241)};
    IOSurfaceRef dst=IOSurfaceCreate((CFDictionaryRef)props);
    if (!dst) return 30;
    @try {
        size_t stride=IOSurfaceGetBytesPerRow(dst);
        unsigned sid=IOSurfaceGetID(dst);
        if (!sid || stride<W*4 || stride>4096 || IOSurfaceGetAllocSize(dst)<stride*H) return 31;
        MTLTextureDescriptor *sd=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
            width:SW height:SH mipmapped:NO];
        sd.usage=MTLTextureUsageShaderRead;
        id<MTLTexture> input=[dev newTextureWithDescriptor:sd];
        MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
            width:W height:H mipmapped:NO];
        td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
        id<MTLTexture> output=[dev newTextureWithDescriptor:td iosurface:dst plane:0];
        if (!input || !output || output.iosurface!=dst) return 32;
        [input replaceRegion:MTLRegionMake2D(0,0,SW,SH) mipmapLevel:0 withBytes:src bytesPerRow:SW*4];
        MTLSamplerDescriptor *samp=[MTLSamplerDescriptor new];
        samp.normalizedCoordinates=YES;
        samp.minFilter=MTLSamplerMinMagFilterNearest;
        samp.magFilter=MTLSamplerMinMagFilterNearest;
        samp.sAddressMode=MTLSamplerAddressModeClampToEdge;
        samp.tAddressMode=MTLSamplerAddressModeClampToEdge;
        id<MTLSamplerState> sampler=[dev newSamplerStateWithDescriptor:samp];
        static const float uv[4][2]={{1,1},{0,1},{1,0},{0,0}};
        id<MTLBuffer> coords=[dev newBufferWithLength:256 options:0];
        if (!sampler || !coords.contents) return 33;
        memcpy(coords.contents,uv,sizeof(uv));
        MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
        pd.vertexFunction=[library newFunctionWithName:@"texturedVertex2D"];
        pd.fragmentFunction=[library newFunctionWithName:@"texturedFragment2DFloat"];
        if (!pd.vertexFunction || !pd.fragmentFunction) return 34;
        MTLRenderPipelineColorAttachmentDescriptor *ca=pd.colorAttachments[0];
        ca.pixelFormat=td.pixelFormat;
        ca.blendingEnabled=YES;
        ca.sourceRGBBlendFactor=MTLBlendFactorSourceAlpha;
        ca.destinationRGBBlendFactor=MTLBlendFactorOneMinusSourceAlpha;
        ca.sourceAlphaBlendFactor=MTLBlendFactorOne;
        ca.destinationAlphaBlendFactor=MTLBlendFactorOneMinusSourceAlpha;
        NSError *err=nil;
        id<MTLRenderPipelineState> pipe=[dev newRenderPipelineStateWithDescriptor:pd error:&err];
        if (!pipe) { report("texture pipeline %.88s",err.description.UTF8String ?: "-"); return 35; }
        MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
        rp.colorAttachments[0].texture=output;
        rp.colorAttachments[0].loadAction=MTLLoadActionClear;
        rp.colorAttachments[0].clearColor=MTLClearColorMake(0,0,1,1);
        rp.colorAttachments[0].storeAction=MTLStoreActionStore;
        id<MTLCommandBuffer> cmd=[queue commandBuffer];
        id<MTLRenderCommandEncoder> enc=[cmd renderCommandEncoderWithDescriptor:rp];
        if (!enc || !cmd) return 36;
        [enc setRenderPipelineState:pipe];
        [enc setVertexBuffer:quad offset:0 atIndex:0];
        [enc setVertexBuffer:coords offset:0 atIndex:1];
        [enc setFragmentTexture:input atIndex:0];
        [enc setFragmentSamplerState:sampler atIndex:0];
        [enc setScissorRect:(MTLScissorRect){3,5,56,23}];
        [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
        [enc endEncoding];
        report("texture commit sid=%u",sid);
        [cmd commit];
        [cmd waitUntilCompleted];
        if (cmd.status!=MTLCommandBufferStatusCompleted || cmd.error) return 37;
        if (IOSurfaceLock(dst,kIOSurfaceLockReadOnly,NULL)) return 38;
        const uint8_t *pixels=IOSurfaceGetBaseAddress(dst);
        unsigned bad=0,maxdiff=0,mixed=0;
        uint32_t hash=2166136261u;
        if (pixels) for (unsigned y=0;y<H;y++) for (unsigned x=0;x<W;x++) {
            BOOL in=x>=3 && x<59 && y>=5 && y<28;
            const uint8_t *texel=src[y/2][SW-1-x/2];
            unsigned a=in ? texel[3] : 0, worst=0;
            if (a>0 && a<255) mixed++;
            for (unsigned c=0;c<4;++c) {
                unsigned channel=c==3 ? 255 : (texel[2-c]*a+(c==0 ? 255*(255-a) : 0)+127)/255;
                unsigned value=pixels[y*stride+x*4+c];
                hash=(hash^value)*16777619u;
                unsigned d=value>=channel ? value-channel : channel-value;
                if (d>worst) worst=d;
            }
            if (worst>maxdiff) maxdiff=worst;
            if (worst>((a && a!=255) ? 1u : 0u)) ++bad;
        }
        if (IOSurfaceUnlock(dst,kIOSurfaceLockReadOnly,NULL) || !pixels) return 39;
        report("texture sid=%u pixels=%u mixed=%u wrong=%u max=%u hash=%#x",sid,W*H,mixed,bad,maxdiff,hash);
        if (bad || !mixed) return 40;
#ifdef PKX_PACE
        /* Two opaque backdrops followed by a premultiplied white layer.
         * Only this test's 64x32 surface is read. The CPU reference uses
         * linear blending followed by IEC sRGB encoding. This exercises
         * destination reads, not the separate framebuffer-fetch shader ABI. */
        td.pixelFormat=MTLPixelFormatBGRA8Unorm_sRGB;
        id<MTLTexture> target=[dev newTextureWithDescriptor:td iosurface:dst plane:0];
        if (!target || target.iosurface!=dst) return 41;
        ca.pixelFormat=td.pixelFormat;
        ca.sourceRGBBlendFactor=MTLBlendFactorOne;
        id<MTLRenderPipelineState> premul=[dev newRenderPipelineStateWithDescriptor:pd error:&err];
        id<MTLTexture> backdrop=[dev newTextureWithDescriptor:sd];
        id<MTLTexture> tint=[dev newTextureWithDescriptor:sd];
        if (!premul || !backdrop || !tint) return 42;
        for (unsigned y=0;y<SH;y++) for (unsigned x=0;x<SW;x++) {
            src[y][x][0]=src[y][x][1]=src[y][x][2]=x<SW/2 ? 214 : 8;
            src[y][x][3]=255;
        }
        [backdrop replaceRegion:MTLRegionMake2D(0,0,SW,SH) mipmapLevel:0 withBytes:src bytesPerRow:SW*4];
        memset(src,153,sizeof(src));
        [tint replaceRegion:MTLRegionMake2D(0,0,SW,SH) mipmapLevel:0 withBytes:src bytesPerRow:SW*4];
        rp.colorAttachments[0].texture=target;
        rp.colorAttachments[0].clearColor=MTLClearColorMake(0,1,0,1);
        cmd=[queue commandBuffer];
        enc=[cmd renderCommandEncoderWithDescriptor:rp];
        if (!cmd || !enc) return 43;
        [enc setRenderPipelineState:premul];
        [enc setVertexBuffer:quad offset:0 atIndex:0];
        [enc setVertexBuffer:coords offset:0 atIndex:1];
        [enc setFragmentSamplerState:sampler atIndex:0];
        [enc setFragmentTexture:backdrop atIndex:0];
        [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
        [enc setFragmentTexture:tint atIndex:0];
        [enc setScissorRect:(MTLScissorRect){0,H/2,W,H/2}];
        [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
        [enc endEncoding];
        report("color commit sid=%u",sid);
        [cmd commit];
        [cmd waitUntilCompleted];
        if (cmd.status!=MTLCommandBufferStatusCompleted || cmd.error) return 44;
        if (IOSurfaceLock(dst,kIOSurfaceLockReadOnly,NULL)) return 45;
        pixels=IOSurfaceGetBaseAddress(dst);
        unsigned expected[4],seen[4]={0};
        for (unsigned i=0;i<4;i++) {
            double linear=(i&1 ? 214.0 : 8.0)/255.0;
            if (i&2) linear=0.6+linear*0.4;
            expected[i]=(unsigned)((1.055*pow(linear,1.0/2.4)-0.055)*255.0+0.5);
        }
        bad=maxdiff=0;
        if (pixels) for (unsigned y=0;y<H;y++) for (unsigned x=0;x<W;x++) {
            unsigned zone=(x>=W/2)+2*(y>=H/2), worst=0;
            const uint8_t *p=pixels+y*stride+4*x;
            if (x%32==16 && y%16==8) seen[zone]=p[1];
            for (unsigned c=0;c<4;++c) {
                unsigned ref=c==3 ? 255 : expected[zone];
                unsigned delta=p[c]>ref ? p[c]-ref : ref-p[c];
                if (delta>worst) worst=delta;
            }
            if (worst>maxdiff) maxdiff=worst;
            if (worst>2) ++bad;
        }
        if (IOSurfaceUnlock(dst,kIOSurfaceLockReadOnly,NULL) || !pixels) return 46;
        report("color sid=%u pixels=2048 wrong=%u max=%u dark=%u light=%u over=%u,%u",
               sid,bad,maxdiff,seen[0],seen[1],seen[2],seen[3]);
        if (bad) return 47;
#endif
    } @finally {
        CFRelease(dst);
    }
    return 0;
}
#endif

static int draw(id<MTLDevice> dev, BOOL surfaces)
{
    NSString *path=@"/System/Library/Extensions/AppleMetalGLRenderer.bundle/default.metallib";
    NSData *data=[NSData dataWithContentsOfFile:path];
    if (data.length!=1190548) { report("library size=%lu",(unsigned long)data.length); return 3; }
    dispatch_data_t bytes=dispatch_data_create(data.bytes,data.length,NULL,DISPATCH_DATA_DESTRUCTOR_DEFAULT);
    NSError *err=nil;
    id<MTLLibrary> library=[dev newLibraryWithData:bytes error:&err];
    dispatch_release(bytes);
    if (!library) { report("library error=%.172s",err.description.UTF8String ?: "-"); return 4; }
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=[library newFunctionWithName:@"clearVertex"];
    pd.fragmentFunction=[library newFunctionWithName:@"clearFragment20"];
    if (!pd.vertexFunction || !pd.fragmentFunction) { report("shader lookup failed"); return 5; }
    report("loaded clearVertex clearFragment20");
    for (int i=0;i<3;++i) pd.colorAttachments[i].pixelFormat=MTLPixelFormatRGBA32Uint;
    id<MTLRenderPipelineState> pipe=[dev newRenderPipelineStateWithDescriptor:pd error:&err];
    if (!pipe) { report("pipeline error=%.172s",err.description.UTF8String ?: "-"); return 6; }
    id<MTLCommandQueue> queue=[dev newCommandQueue];
    id<MTLBuffer> quad=[dev newBufferWithLength:256 options:0];
    id<MTLBuffer> uniform=[dev newBufferWithLength:256 options:0];
    if (!queue || !quad.contents || !uniform.contents) { report("buffer failure"); return 7; }
    static const float vertices[4][4]={{-1,-1,0,1},{1,-1,0,1},{-1,1,0,1},{1,1,0,1}};
    memcpy(quad.contents,vertices,sizeof(vertices));
    enum { W=32, H=16 };
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA32Uint
        width:W height:H mipmapped:NO];
    td.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;
    MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
    for (int i=0;i<3;++i) {
        MTLRenderPassColorAttachmentDescriptor *a=rp.colorAttachments[i];
        a.texture=[dev newTextureWithDescriptor:td];
        if (!a.texture) { report("texture %d failed",i); return 8; }
        a.loadAction=MTLLoadActionClear;
        a.clearColor=MTLClearColorMake(0,0,0,0);
        a.storeAction=MTLStoreActionStore;
    }
    report("pipeline ready");
    for (unsigned pass=1;pass<=2;++pass) {
        uint8_t *constant=uniform.contents;
        for (unsigned i=0;i<256;++i) constant[i]=(uint8_t)(i*7+13+(pass-1)*31);
        /* clearFragment20 reads uint4 at byte 16 and writes attachment 2. */
        uint32_t expected[4];
        memcpy(expected,constant+16,sizeof(expected));
        id<MTLCommandBuffer> cmd=[queue commandBuffer];
        id<MTLRenderCommandEncoder> enc=[cmd renderCommandEncoderWithDescriptor:rp];
        if (!enc || !cmd) { report("encoder failure"); return 9; }
        [enc setRenderPipelineState:pipe];
        [enc setVertexBuffer:quad offset:0 atIndex:14];
        [enc setFragmentBuffer:uniform offset:0 atIndex:14];
        if (pass==2) [enc setScissorRect:(MTLScissorRect){4,3,19,8}];
        [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
        [enc endEncoding];
        report("commit pass=%u",pass);
        [cmd commit];
        [cmd waitUntilCompleted];
        if (cmd.status!=MTLCommandBufferStatusCompleted || cmd.error) {
            report("completion status=%lu error=%.145s",(unsigned long)cmd.status,
                   cmd.error.description.UTF8String ?: "-");
            return 10;
        }
        uint32_t pixels[H][W][4];
        memset(pixels,0xa5,sizeof(pixels));
        [rp.colorAttachments[2].texture getBytes:pixels bytesPerRow:sizeof(pixels[0])
            fromRegion:MTLRegionMake2D(0,0,W,H) mipmapLevel:0];
        unsigned bad=0, filled=0;
        const uint32_t zero[4]={0};
        for (int y=0;y<H;++y) for (int x=0;x<W;++x) {
            BOOL inside=pass==1 || (x>=4 && x<23 && y>=3 && y<11);
            if (inside) ++filled;
            if (memcmp(pixels[y][x],inside ? expected : zero,16)) ++bad;
        }
        report("pass=%u pixels=%u covered=%u wrong=%u sample=%#x edge=%#x expected=%#x",
               pass,W*H,filled,bad,pixels[5][6][0],pixels[0][0][0],expected[0]);
        if (bad) return 11;
    }
    if (!surfaces) return 0;
    int result=surface_test(dev,library,queue,quad,uniform);
#ifdef PKX_SAMPLE_TEXTURE
    if (!result) result=texture_test(dev,library,queue,quad);
#endif
    return result;
}

int main(int argc, char **argv)
{
    @autoreleasepool {
        BOOL system=argc>=2 && !strcmp(argv[1],"system");
        BOOL surfaces=system && argc==3 && !strcmp(argv[2],"surface");
        report("start path=%s",system?"system":"plugin");
        io_service_t service=IOServiceGetMatchingService(0,IOServiceMatching("AnnibaleGPU"));
        if (service==IO_OBJECT_NULL) { report("no AnnibaleGPU service"); return 1; }
        IOObjectRelease(service);
#ifdef PKX_PACE
        /* Delay only the physical-device work, using the boot clock. A
         * repeated 200 ms shell sleep accumulates dispatch latency in TCG. */
        mach_timebase_info_data_t tb;
        if (mach_timebase_info(&tb)!=KERN_SUCCESS || !tb.numer || !tb.denom) return 48;
        const uint64_t deadline=132000000000ull*tb.denom/tb.numer;
        if (mach_absolute_time()<deadline && mach_wait_until(deadline)!=KERN_SUCCESS) return 49;
#endif
        @try {
            id<MTLDevice> device=nil;
            if (system) {
                device=MTLCreateSystemDefaultDevice();
            } else {
                void *bundle=dlopen("/hakios/lib/HakiosMetal.bundle/HakiosMetal",RTLD_NOW|RTLD_LOCAL);
                if (!bundle) { report("dlopen error=%.215s",dlerror() ?: "-"); return 1; }
                Class c=NSClassFromString(@"AnnibaleMetalDevice");
                SEL s=NSSelectorFromString(@"initWithAcceleratorPort:");
                if (![c instancesRespondToSelector:s]) { report("class missing"); return 1; }
                device=((id (*)(id,SEL,uint32_t))objc_msgSend)([c alloc],s,0);
            }
            if (!device || ![NSStringFromClass([device class]) isEqualToString:@"AnnibaleMetalDevice"]) {
                report("no hardware device class=%.80s",device?NSStringFromClass([device class]).UTF8String:"nil");
                return 2;
            }
            report("device class=AnnibaleMetalDevice");
            int result=draw(device,surfaces);
            report("exit=%d",result);
            return result;
        } @catch (NSException *e) {
            report("exception=%.60s reason=%.151s",e.name.UTF8String,e.reason.UTF8String);
            return 12;
        }
    }
}
