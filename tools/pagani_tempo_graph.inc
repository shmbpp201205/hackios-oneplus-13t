/* Build keys only from validated, transient GraphSPI inputs. No pointer,
 * structure padding or descriptor identity participates in a cache hit. */
static bool pkx_graph_key(unsigned char key[CC_SHA256_DIGEST_LENGTH],
                          const struct rwa_stitched_kernel *kernel)
{
    const struct rwa_linked_function *g=&kernel->graph;
    if (!g->nodes || !g->num_nodes || g->num_nodes>128 || !g->name ||
        kernel->num_inputs>256 || (kernel->num_inputs && !kernel->inputs)) return false;
    const char tag[]="PKX110 stitched compute v1";
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    rw_pipe_add_bytes(&ctx,tag,sizeof(tag));
    rw_pipe_add_bytes(&ctx,g->name,strlen(g->name));
#define PKX_GRAPH_FIELD(v) rw_pipe_add_bytes(&ctx,&(v),sizeof(v))
    PKX_GRAPH_FIELD(g->output);
    PKX_GRAPH_FIELD(g->num_nodes);
    size_t budget=8u<<20;
    for (unsigned i=0;i<g->num_nodes;i++) {
        const struct rwa_stitch_node *n=g->nodes+i;
        if (n->size>budget || (n->size && !n->bitcode) ||
            n->num_args>256 || (n->num_args && !n->args) ||
            n->num_after>128 || (n->num_after && !n->after)) return false;
        budget-=n->size;
        unsigned present=(n->bitcode!=NULL) | ((unsigned)(n->function!=NULL)<<1);
        PKX_GRAPH_FIELD(present);
        rw_pipe_add_bytes(&ctx,n->bitcode,n->size);
        rw_pipe_add_bytes(&ctx,n->function,n->function ? strlen(n->function) : 0);
        rw_pipe_add_bytes(&ctx,n->args,n->num_args*sizeof(*n->args));
        rw_pipe_add_bytes(&ctx,n->after,n->num_after*sizeof(*n->after));
    }
    PKX_GRAPH_FIELD(kernel->num_inputs);
    for (unsigned i=0;i<kernel->num_inputs;i++) {
        const struct rwa_stitch_input *in=kernel->inputs+i;
        PKX_GRAPH_FIELD(in->kind);
        PKX_GRAPH_FIELD(in->binding);
        PKX_GRAPH_FIELD(in->byte_offset);
        PKX_GRAPH_FIELD(in->dereference);
    }
#undef PKX_GRAPH_FIELD
    CC_SHA256_Final(key,&ctx);
    return true;
}

/* Count insert attempts so concurrent builders, evictions or malloc failure
 * can only reduce the budget. Never wait for another compile or cache errors. */
static bool pkx_graph_reserve(unsigned *used)
{
    unsigned n=__atomic_load_n(used,__ATOMIC_RELAXED);
    while (n<32)
        if (__atomic_compare_exchange_n(used,&n,n+1,false,__ATOMIC_RELAXED,__ATOMIC_RELAXED))
            return true;
    return false;
}
