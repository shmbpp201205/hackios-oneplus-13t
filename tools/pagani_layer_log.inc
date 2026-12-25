        if (!__builtin_strncmp(s,"ca ",3)) {
            unsigned bit=!__builtin_strncmp(s,"ca t=2 ",7) ? 1u :
                         !__builtin_strncmp(s,"ca t=12 ",8) ? 2u :
                         !__builtin_strncmp(s,"ca t=59 ",8) ? 4u : 0u;
            if (!bit || pkx_layers>=2 || (pkx_seen_offsets&bit)) return false;
            pkx_seen_offsets|=bit;
            ++pkx_layers;
        }
