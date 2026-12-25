"""Track the real K90 Freedreno BO lifetime at the 13T Metal boundary.

Based on the accounting model in EriDeLee/hackios-oneplus-13 at 77f1026c.
Scope graphics-only changes to a single local build. Restore the staged AIR
files before the parent build's own cleanup, including on a failed compile.
"""
import hashlib
import subprocess
import sys
from pathlib import Path


HASHES={
    "freedreno_bo.c":"2f1092144e1069c44da9ee540c7e41b52b04523f81be7ad6547fd43b1d36cdbd",
    "freedreno_priv.h":"492c9175bddc71f0e433a46899975850c9ba5b447f63cf6da3689cb566fbfe4e",
    "freedreno_drmif.h":"20b3d383bd6320bf4137bd196fd7e2811a24fb5bddaa398fd1b706bb1be3ac03",
    "freedreno_bo_cache.c":"1b4a1a4c4fec4f713c870c92f1b931ac0f4200abea724c0e1ee45108df3fa85d",
    "air_metal_allocation.inc":"a5055a00b4424f6c73a5cd21d64ab8f1df1a3110f3523b0a04484e2d49f5916f",
    "air_metal_purgeable.inc":"485b2bd83f66038405633690c7831d7d09cd81259c83a8f769abf7e7262767b6",
    "freedreno_resource.c":"2a5f1a6fa103f85277e6fe7a9f94a2d0b0817da869d74623e927e215081888aa",
    "air_metal.c":"eb68e0ed7c8093a30dfce2fbe365a75e1e739448c0b6fb34b82c0910011324f4",
}


def patch(src,edit,limited):
    drm=src/"freedreno/drm"
    air=src/"compiler/air"
    bo=drm/"freedreno_bo.c"
    cache=drm/"freedreno_bo_cache.c"
    public=drm/"freedreno_drmif.h"
    private=drm/"freedreno_priv.h"
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    edit(public,"struct fd_bo {\n",header+"\nstruct fd_bo {\n")
    edit(public,"   bool prefaulted;","   struct pkx_charge pkx;\n   bool prefaulted;")
    edit(public,"void fd_device_del(struct fd_device *dev);",'''void fd_device_del(struct fd_device *dev);
uint64_t fd_pkx_active(struct fd_device *);''')
    edit(private,"struct fd_device {\n   int fd;","struct fd_device {\n   int fd;\n   struct pkx_backing pkx;")
    edit(bo,"   bo->dev = dev;\n   bo->iova","   bo->dev = dev;\n   bo->pkx = (struct pkx_charge){0};\n   bo->iova")
    a="static bool\ntry_recycle(struct fd_bo *bo)"
    edit(bo,a,"""uint64_t
fd_pkx_active(struct fd_device *dev)
{
   return pkx_used(&dev->pkx);
}

"""+a)
    edit(bo,'#include "freedreno_priv.h"',r'''#include "freedreno_priv.h"
#include <fcntl.h>
static inline void
pkx_take_bo(struct fd_bo *bo)
{
   struct pkx_backing *state = &bo->dev->pkx;
   bool image = bo->alloc_flags == (FD_BO_NOMAP | FD_BO_HINT_IMAGE);
   if (!pkx_acquire(state, &bo->pkx, bo->size, image)) return;
   /* Sparse allocation milestones, never per-frame logging. */
   char row[96];
   int size=snprintf(row,sizeof(row),"PKX-FX work bo %d,%llu,%llu,%llu\n",
       getpid(),(unsigned long long)(pkx_used(state)>>20),
       (unsigned long long)(__atomic_load_n(&state->images,__ATOMIC_RELAXED)>>20),
       (unsigned long long)(__atomic_load_n(&state->spares,__ATOMIC_RELAXED)>>20));
   if (size>0 && size<(int)sizeof(row)) {
      int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
      if (fd>=0) { (void)write(fd,row,size); close(fd); }
   }
}''')
    edit(bo,"   bo = fd_bo_cache_alloc(cache, &size, flags);\n   if (bo)\n      return bo;",
         """   bo = fd_bo_cache_alloc(cache, &size, flags);
   if (bo) {
      pkx_take_bo(bo);
      return bo;
   }""")
    a="   fd_bo_stats_note(FD_BO_STAT_MADE, flags);"
    edit(bo,a,"   pkx_take_bo(bo);\n"+a)
    a="   /* No point in BO cache for suballocated buffers: */"
    edit(bo,a,"   pkx_release(&dev->pkx,&bo->pkx,bo->size);\n"+a)
    # Do not alter ring or exported BOs. If an image exceeds the spare
    # budget, fall through to Mesa's ordinary synchronized finalization.
    edit(cache,"   list_delinit(&bo->node);",
         "   pkx_unpark(&bo->dev->pkx,&bo->pkx,bo->size);\n   list_delinit(&bo->node);")
    limit="(192ull<<20)" if limited else "UINT64_MAX"
    a="      simple_mtx_lock(&cache->lock);\n      list_addtail(&bo->node, &bucket->list);"
    edit(cache,a,"""      simple_mtx_lock(&cache->lock);
      if (bo->pkx.image && cache==&bo->dev->bo_cache &&
          !pkx_park(&bo->dev->pkx,&bo->pkx,bo->size,"""+limit+""")) {
         simple_mtx_unlock(&cache->lock);
         VG_BO_OBTAIN(bo);
         fd_bo_stats_note(FD_BO_STAT_EVICTED,1);
         fd_bo_cache_cleanup(cache,time.tv_sec);
         return -1;
      }
      list_addtail(&bo->node, &bucket->list);""")
    a="/* special case to resize query buf after allocated.. */"
    edit(src/"gallium/drivers/freedreno/freedreno_resource.c",a,'''uint64_t fd_pkx_bytes(struct pipe_screen *,struct pipe_resource *);
uint64_t
fd_pkx_bytes(struct pipe_screen *screen,struct pipe_resource *resource)
{
   if (!screen || screen->resource_get_param!=fd_resource_get_param) return 0;
   if (!resource) return fd_pkx_active(fd_screen(screen)->dev);
   if (resource->screen!=screen) return 0;
   struct fd_bo *bo=fd_resource(resource)->bo;
   return bo ? fd_bo_size(bo) : 0;
}

'''+a)
    edit(air/"air_metal_resource_private.h","struct rwa_texture {\n",
         "struct rwa_texture {\n   uint64_t pkx_size;\n")
    a='#include "air_metal_allocation.inc"'
    edit(air/"air_metal.c",a,'''extern uint64_t fd_pkx_bytes(struct pipe_screen *,struct pipe_resource *);
static inline void
pkx_record_storage(struct rwa_texture *t)
{
   uint64_t n=t->res && !t->imported && !t->storage_owner ?
      fd_pkx_bytes(t->device->screen,t->res) : 0;
   __atomic_store_n(&t->pkx_size,n,__ATOMIC_RELEASE);
}
__attribute__((visibility("default")))
uint64_t rwa_pkx_bytes(struct rwa_device *,const struct rwa_texture *);
uint64_t
rwa_pkx_bytes(struct rwa_device *device,const struct rwa_texture *texture)
{
   /* The UI query must never take the AIR lock or walk a mutable BO list. */
   if (texture) return __atomic_load_n(&texture->pkx_size,__ATOMIC_ACQUIRE);
   return device && !device->software ? fd_pkx_bytes(device->screen,NULL) : 0;
}
'''+a)
    a="   return texture_start_zeroed(device, texture);"
    edit(air/"air_metal_allocation.inc",a,"   pkx_record_storage(texture);\n"+a)
    purge=air/"air_metal_purgeable.inc"
    a="         texture_start_zeroed(texture->device, texture);"
    edit(purge,a,a+"\n         pkx_record_storage(texture);")
    a="   texture->purgeable_state = RWA_PURGEABLE_EMPTY;"
    edit(purge,a,"   pkx_record_storage(texture);\n"+a)


def metal(src,edit):
    bridge=src/"annibalemetal_mesa.inc"
    a="const char *(*device_name)(struct rwa_device *);"
    edit(bridge,a,a+"\n\tuint64_t (*pkx_bytes)(struct rwa_device *,const struct rwa_texture *);")
    a='*(void **)&mesa.device_name = dlsym(mesa.handle, "rwa_device_name");'
    edit(bridge,a,a+'\n\t*(void **)&mesa.pkx_bytes = dlsym(mesa.handle, "rwa_pkx_bytes");')
    caps=src/"annibalemetal_device_caps.inc"
    edit(caps,'''/* Nothing here tracks allocation yet, and two of these are read by applications deciding how
 * much to allocate, so they answer a figure that is plausible for this phone rather than 0,
 * which would read as "allocate nothing". That they are not measured is the point of this
 * comment. */''','''/* Keep the existing working-set recommendation separate from active BO sizes. */''')
    edit(caps,"- (uint64_t)currentAllocatedSize         { return 0; }",
         '''- (uint64_t)currentAllocatedSize
{
    return _mesa && mesa.pkx_bytes ? mesa.pkx_bytes(_mesa,NULL) : 0;
}''')
    edit(src/"annibalemetal_texture.inc",
         "- (NSUInteger)allocatedSize        { return 0; }   /* not accounted for yet, and says so */",
         '''- (NSUInteger)allocatedSize
{
    return _texture && mesa.pkx_bytes ? mesa.pkx_bytes(NULL,_texture) : 0;
}''')


def main(mode,path,*args):
    original={}
    def edit(file,old,new):
        if file not in original:
            original[file]=file.read_bytes()
            if file.name in HASHES and hashlib.sha256(original[file]).hexdigest()!=HASHES[file.name]:
                raise ValueError(f"Unexpected upstream file {file.name}")
        s=file.read_text()
        if s.count(old)!=1: raise ValueError((file.name,old))
        file.write_text(s.replace(old,new))
    if mode=="metal":
        metal(Path(path),edit)
        return
    if mode not in ("meter","budget","glide") or not args or args[0]!="ninja":
        raise ValueError("Missing build strategy or compiler")
    try:
        patch(Path(path),edit,mode in ("budget","glide"))
        if mode=="glide":
            from pagani_glide import air
            air(Path(path),edit)
        subprocess.run(args,check=True)
    finally:
        for file,data in original.items():
            if file.read_bytes()!=data: file.write_bytes(data)


if __name__=="__main__": main(*sys.argv[1:])
